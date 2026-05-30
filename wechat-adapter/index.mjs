#!/usr/bin/env node
/**
 * HOUTU-Z 微信适配器 - HTTP API 模式
 *
 * 基于 cc-weixin (iLink Bot API)，以 HTTP 服务方式暴露接口。
 * 由 Tauri 桌面端启动/停止。
 *
 * API:
 *   GET  /status     — 连接状态
 *   POST /login      — 开始扫码登录（返回二维码文本）
 *   POST /logout     — 断开连接
 *   POST /send       — 手动发送消息
 *   POST /whitelist  — 设置白名单
 */

import { createRequire } from "node:module";
import http from "node:http";
import { URL } from "node:url";

const require = createRequire(import.meta.url);

const PORT = parseInt(process.env.WECHAT_PORT || "18081", 10);
// PX-1 FastAPI 后端地址
const PX1_API = process.env.PX1_API || "http://127.0.0.1:8765";

const auth = require("cc-weixin/lib/auth.mjs");
const { login } = auth;
const { getUpdates, sendMessage, extractText } = require("cc-weixin/lib/messaging.mjs");

// ─── 覆写 cc-weixin session 存储路径到用户目录 ───
import { join } from "node:path";
import { mkdirSync, existsSync, readFileSync, writeFileSync, chmodSync, unlinkSync } from "node:fs";
const WECHAT_USER_DIR = process.env.WECHAT_USER_DIR || "";
if (WECHAT_USER_DIR) {
  const ccDir = join(WECHAT_USER_DIR, ".cc-weixin");
  mkdirSync(ccDir, { recursive: true });
  const tokenFile = join(ccDir, "token.json");

  // 覆写 auth 模块的 loadSession 和 clearSession
  auth.loadSession = function() {
    if (!existsSync(tokenFile)) return null;
    return JSON.parse(readFileSync(tokenFile, "utf-8"));
  };
  auth.clearSession = function() {
    try { unlinkSync(tokenFile); } catch {}
  };

  // 覆写内部的 saveSession（login 成功后调用）
  const fs = require("node:fs");
  const path = require("node:path");
  const _origSave = auth.saveSession;
  auth.saveSession = function(tokenData) {
    mkdirSync(path.dirname(tokenFile), { recursive: true });
    writeFileSync(tokenFile, JSON.stringify(tokenData, null, 2), "utf-8");
    try { chmodSync(tokenFile, 0o600); } catch {}
  };
}

const loadSession = () => auth.loadSession();
const clearSession = () => auth.clearSession();

// ─── 状态 ───
let session = null;
let running = false;
let pollingTimer = null;
let whitelist = [];
const RATE_LIMIT_MS = 2000;
const lastMsgTime = {};
let qrCode = null;
let qrCodeTimestamp = 0;
let loginInProgress = false;
let loginError = null;
let msgCount = 0;
const processedMsgIds = new Set();
const MSG_ID_CACHE_MAX = 2000;

// ─── 工具 ───
function json(res, code, data) {
  const body = JSON.stringify(data);
  res.writeHead(code, {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
  });
  res.end(body);
}

function isAllowed(userId) {
  if (whitelist.length === 0) return true;
  return whitelist.includes(userId);
}

function checkRateLimit(userId) {
  const now = Date.now();
  const last = lastMsgTime[userId] || 0;
  if (now - last < RATE_LIMIT_MS) return false;
  lastMsgTime[userId] = now;
  return true;
}

// ─── 调用 PX-1 引擎 ───
async function askPX1(text, userId) {
  try {
    const res = await fetch(`${PX1_API}/api/wechat/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, user_id: userId }),
      signal: AbortSignal.timeout(30000),
    });
    if (!res.ok) return `❌ 引擎错误 (HTTP ${res.status})`;
    const data = await res.json();
    return data?.answer || "（无回复）";
  } catch (e) {
    return `❌ 引擎连接失败: ${e.message}`;
  }
}

// ─── 消息处理 ───
async function handleMessage(msg) {
  if (msg.message_type !== 1) return;
  const from = msg.from_user_id;
  const text = extractText(msg);
  const ctx = msg.context_token;

  // 消息去重：优先用 client_id，其次 msg_id，最后内容+发送者组合
  const msgId = msg.client_id || msg.msg_id || `${from}:${text}`;
  if (processedMsgIds.has(msgId)) return;
  processedMsgIds.add(msgId);
  // 控制缓存大小
  if (processedMsgIds.size > MSG_ID_CACHE_MAX) {
    const first = processedMsgIds.values().next().value;
    processedMsgIds.delete(first);
  }

  if (!isAllowed(from)) return;
  if (!checkRateLimit(from)) return;

  msgCount++;
  const reply = await askPX1(text, from);

  try {
    await sendMessage(session.baseUrl, session.token, from, reply, ctx);
  } catch (_) {}
}

// ─── 轮询 ───
async function startPolling() {
  let buf = "";
  running = true;

  while (running) {
    try {
      const resp = await getUpdates(session.baseUrl, session.token, buf);
      if (resp.get_updates_buf) buf = resp.get_updates_buf;
      for (const msg of resp.msgs ?? []) {
        await handleMessage(msg);
      }
    } catch (err) {
      if (err.message?.includes("session timeout") || err.message?.includes("-14")) {
        session = null;
        running = false;
        break;
      }
      await new Promise((r) => setTimeout(r, 3000));
    }
  }
}

// ─── HTTP 路由 ───
const server = http.createServer(async (req, res) => {
  // CORS
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  if (req.method === "OPTIONS") {
    res.writeHead(204);
    res.end();
    return;
  }

  const url = new URL(req.url, `http://localhost:${PORT}`);
  const path = url.pathname;

  try {
    // GET /status
    if (req.method === "GET" && path === "/status") {
      json(res, 200, {
        connected: !!session,
        bot_id: session?.accountId || null,
        user_id: session?.userId || null,
        running,
        msg_count: msgCount,
        login_in_progress: loginInProgress,
        has_qr: !!qrCode,
      });
      return;
    }

    // GET /qr
    if (req.method === "GET" && path === "/qr") {
      if (qrCode) {
        json(res, 200, { qr: qrCode });
      } else {
        json(res, 404, { error: "no_qr" });
      }
      return;
    }

    // POST /login
    if (req.method === "POST" && path === "/login") {
      if (session) {
        json(res, 200, { connected: true, bot_id: session.accountId });
        return;
      }
      if (loginInProgress) {
        json(res, 200, { status: "already_in_progress" });
        return;
      }

      loginInProgress = true;
      qrCode = null;
      loginError = null;

      login({
        onQR: (qrString) => {
          qrCode = qrString;
          qrCodeTimestamp = Date.now();
        },
        onStatus: () => {},
      })
        .then((s) => {
          session = s;
          loginInProgress = false;
          qrCode = null;
          // 避免重复启动轮询
          if (!running) {
            startPolling();
          }
        })
        .catch((e) => {
          loginError = e.message;
          loginInProgress = false;
        });

      json(res, 202, { status: "login_started" });
      return;
    }

    // POST /logout
    if (req.method === "POST" && path === "/logout") {
      running = false;
      clearSession();
      session = null;
      qrCode = null;
      loginInProgress = false;
      json(res, 200, { status: "disconnected" });
      return;
    }

    // POST /send
    if (req.method === "POST" && path === "/send") {
      if (!session) {
        json(res, 400, { error: "not_connected" });
        return;
      }
      let body = "";
      for await (const chunk of req) body += chunk;
      const data = JSON.parse(body);
      if (!data.to || !data.text) {
        json(res, 400, { error: "missing to/text" });
        return;
      }
      await sendMessage(session.baseUrl, session.token, data.to, data.text);
      json(res, 200, { status: "sent" });
      return;
    }

    // POST /whitelist
    if (req.method === "POST" && path === "/whitelist") {
      let body = "";
      for await (const chunk of req) body += chunk;
      const data = JSON.parse(body);
      whitelist = data.users || [];
      json(res, 200, { count: whitelist.length });
      return;
    }

    json(res, 404, { error: "not_found" });
  } catch (e) {
    json(res, 500, { error: e.message });
  }
});

server.listen(PORT, "127.0.0.1", () => {
  // 启动时输出状态给 stderr（stdout 被 Tauri 重定向到 null）
  process.stderr.write(`[wechat-adapter] started on port ${PORT}\n`);

  // 尝试加载已有 Session
  const saved = loadSession();
  if (saved) {
    session = saved;
    startPolling();
  }
});

// 优雅退出
process.on("SIGTERM", () => {
  running = false;
  server.close();
  process.exit(0);
});
