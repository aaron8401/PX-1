"""PX-1 后端入口
FastAPI + WebSocket + PX-1 混沌引擎
"""

import asyncio
import json
import logging
import os
import time as time_module
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("px1")

from chaos_engine.pangu_engine import PanguEngine, get_engine
from chaos_engine import config as px_config

engine: PanguEngine = None

def _ensure_engine():
    global engine
    if engine is None:
        engine = get_engine()
        engine.wait_ready(timeout=15.0)
    return engine


# ─── WebSocket 连接管理 ─────────────────────────────

class ConnectionManager:
    def __init__(self):
        self.chat_connections: set[WebSocket] = set()
        self.status_connections: set[WebSocket] = set()
        self._stop_flags: dict[int, bool] = {}

    async def connect_chat(self, ws: WebSocket):
        await ws.accept()
        self.chat_connections.add(ws)
        self._stop_flags[id(ws)] = False
        logger.info(f"对话 WS 已连接: {id(ws)}")

    async def connect_status(self, ws: WebSocket):
        await ws.accept()
        self.status_connections.add(ws)
        logger.info(f"状态 WS 已连接: {id(ws)}")

    def disconnect(self, ws: WebSocket):
        self.chat_connections.discard(ws)
        self.status_connections.discard(ws)
        self._stop_flags.pop(id(ws), None)
        logger.info(f"WebSocket 已断开: {id(ws)}")

    def should_stop(self, ws: WebSocket) -> bool:
        return self._stop_flags.get(id(ws), False)

    def set_stop(self, ws_id: int):
        self._stop_flags[ws_id] = True

    async def broadcast_chat(self, data: dict):
        dead = set()
        for ws in self.chat_connections:
            try:
                await ws.send_json(data)
            except Exception:
                dead.add(ws)
        for ws in dead:
            self.chat_connections.discard(ws)

    async def broadcast_status(self, data: dict):
        dead = set()
        for ws in self.status_connections:
            try:
                await ws.send_json(data)
            except Exception:
                dead.add(ws)
        for ws in dead:
            self.status_connections.discard(ws)

manager = ConnectionManager()


# ─── Agent 状态广播 ────────────────────────────────

async def _status_broadcaster():
    while True:
        await asyncio.sleep(3)
        try:
            eng = _ensure_engine()
            agents = eng.get_agents_status()
            await manager.broadcast_status({
                "type": "agents_status",
                "agents": agents,
                "timestamp": time_module.time(),
            })
        except Exception:
            pass


# ─── Lifespan ──────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    broadcaster_task = asyncio.create_task(_status_broadcaster())
    yield
    broadcaster_task.cancel()
    try:
        await broadcaster_task
    except asyncio.CancelledError:
        pass


app = FastAPI(title="PX-1", version="0.3.0", lifespan=lifespan)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── WebSocket 聊天 ──────────────────────────────────

@app.websocket("/ws/chat")
async def chat_websocket(ws: WebSocket):
    await manager.connect_chat(ws)
    eng = _ensure_engine()

    await ws.send_json({"type": "system", "content": "PX-1 混沌引擎就绪"})

    try:
        while True:
            data = await ws.receive_json()
            msg_type = data.get("type", "text")

            if msg_type == "stop":
                manager.set_stop(id(ws))
                await ws.send_json({"type": "stopped"})
                continue

            if msg_type == "text":
                message = data.get("message", "").strip()
                if not message:
                    continue

                logger.info(f"用户消息: {message[:60]}")

                await ws.send_json({"type": "thinking", "agent": "boss"})

                # 先清掉之前的 stop 标记
                manager._stop_flags[id(ws)] = False

                result = eng.process_message(message)

                # 如果被 stop 了，不发送 reply
                if manager.should_stop(ws):
                    manager._stop_flags[id(ws)] = False
                    continue

                answer = result.get("answer", "无回复")
                cycle = result.get("cycle", 0)

                await ws.send_json({
                    "type": "reply",
                    "content": answer,
                    "agent": "boss",
                    "cycle": cycle,
                })

                try:
                    agents = eng.get_agents_status()
                    await manager.broadcast_status({
                        "type": "agents_status",
                        "agents": agents,
                        "timestamp": time_module.time(),
                    })
                except Exception:
                    pass

            elif msg_type == "image":
                await ws.send_json({
                    "type": "reply",
                    "content": "图片理解功能待接入",
                    "agent": "boss",
                })

            elif msg_type == "file":
                await ws.send_json({
                    "type": "reply",
                    "content": "文件分析功能待接入",
                    "agent": "boss",
                })

    except WebSocketDisconnect:
        manager.disconnect(ws)
    except Exception as e:
        logger.error(f"WS 错误: {e}")
        manager.disconnect(ws)


# ─── WebSocket 状态推送 ──────────────────────────────

@app.websocket("/ws/status")
async def status_websocket(ws: WebSocket):
    await manager.connect_status(ws)
    eng = _ensure_engine()
    try:
        agents = eng.get_agents_status()
        await ws.send_json({
            "type": "agents_status",
            "agents": agents,
            "timestamp": time_module.time(),
        })
    except Exception:
        pass
    try:
        while True:
            data = await ws.receive_json()
            if data.get("type") == "ping":
                await ws.send_json({"type": "pong"})
    except WebSocketDisconnect:
        manager.disconnect(ws)
    except Exception as e:
        logger.error(f"状态 WS 错误: {e}")
        manager.disconnect(ws)


# ─── REST API ────────────────────────────────────────

@app.get("/api/agents")
async def get_agents():
    eng = _ensure_engine()
    return {"agents": eng.get_agents_status()}


@app.get("/api/status")
async def get_status():
    eng = _ensure_engine()
    s = eng.get_status()
    s["today_done"] = eng.cycle_count
    s["today_total"] = max(eng.cycle_count, 1)
    s["uptime_display"] = _fmt_uptime(s.get("uptime", 0))
    s["conversation_turns"] = eng.cycle_count
    s["experiences_count"] = len(eng.neocortex.exp_manager.list_all()) if eng.neocortex else 0
    data_dir = s.get("data_dir", "")
    s["storage"] = {
        "memory": _dir_size(os.path.join(data_dir, "..", "..", "chaos_engine", "long_term_memory")),
        "experiences": _dir_size(os.path.join(data_dir, "experiences")),
        "logs": _dir_size(os.path.join(data_dir, "..", "logs")),
        "config": _file_size(os.path.join(data_dir, "cloud_models.json")),
    }
    return s


# ─── 微信对接 API ───────────────────────────────────

@app.post("/api/wechat/chat")
async def wechat_chat(data: dict):
    """微信消息接入点，由 wechat-adapter 调用"""
    eng = _ensure_engine()
    message = data.get("message", "").strip()
    # user_id = data.get("user_id", "wechat")
    if not message:
        return {"answer": "消息不能为空"}
    result = eng.process_message(message)
    return {"answer": result.get("answer", "无回复")}


@app.get("/api/projects")
async def get_projects():
    """扫描 workspace 目录获取项目列表"""
    workspace = Path(__file__).parent.parent / "workspace"
    projects = []
    if workspace.exists():
        for d in sorted(workspace.iterdir()):
            if d.is_dir() and not d.name.startswith(".") and d.name not in ("projects", "temp"):
                readme = d / "README.md"
                desc = ""
                if readme.exists():
                    try:
                        desc = readme.read_text("utf-8").strip()[:100]
                    except Exception:
                        pass
                projects.append({
                    "name": d.name,
                    "progress": 0,
                    "lead": "-",
                    "last_update": "-",
                    "docs": [],
                    "team": [],
                    "review": desc or "暂无说明",
                })
    return {"projects": projects}


@app.get("/api/finance")
async def get_finance(year: int = None, month: int = None):
    eng = _ensure_engine()
    status = eng.get_status()
    now = time_module.localtime()
    if year is None:
        year = now.tm_year
    if month is None:
        month = now.tm_mon

    # 真实计费数据
    billing = eng.get_billing_summary(year, month)

    import calendar
    _, days_in_month = calendar.monthrange(year, month)
    weekdays = ["一","二","三","四","五","六","日"]
    daily_data = []
    for d in range(1, days_in_month + 1):
        dt = time_module.strptime(f"{year}-{month:02d}-{d:02d}", "%Y-%m-%d")
        day_key = f"{year}-{month:02d}-{d:02d}"
        usage = billing.get("daily", {}).get(day_key, {})
        daily_data.append({"date": d, "weekday": weekdays[dt.tm_wday], "usage": usage})

    model_names = list(billing.get("model_usage", {}).keys())
    if not model_names:
        model_names = ["DeepSeek Chat"]

    # 部门成本从 model_usage 派生
    dept_costs = []
    for mn, mu in billing.get("model_usage", {}).items():
        dept_costs.append({"name": mn, "amount": f"{mu['cost']:.2f}", "pct": min(100, max(1, int(mu['cost'] * 10)))})
    if not dept_costs:
        dept_costs = [{"name": "对话", "amount": "0.00", "pct": 100}]

    total_cost = billing.get("total_cost", 0)
    total_calls = billing.get("total_calls", 0)
    # 平均 token 数
    all_records = []
    for day_key, usage in billing.get("daily", {}).items():
        for mn, tokens in usage.get("tokens", {}).items():
            all_records.append(tokens)
    avg_tokens = round(sum(all_records) / max(len(all_records), 1))
    # 从系统设置读取预算
    settings = _load_settings()
    budget_total = settings.get("monthly_budget", 200)
    return {
        "budget": {
            "total": budget_total,
            "used": total_cost,
            "remaining": round(max(0, budget_total - total_cost), 4),
        },
        "dept_costs": dept_costs,
        "efficiency": {
            "tasks_completed": f"{eng.cycle_count}",
            "avg_response": avg_tokens if avg_tokens > 0 else 0,
            "cache_hit": f"{min(100, total_calls * 5)}%",
        },
        "daily_api_calls": daily_data,
        "model_names": model_names,
        "month": month,
        "year": year,
        "total_calls": total_calls,
        "total_tokens": billing.get("total_tokens", 0),
        "model_used": status.get("selected_model_name", "未设置"),
    }


@app.get("/api/models")
async def list_models():
    eng = _ensure_engine()
    return {"models": eng.list_models()}


# ─── 经验包 API ──────────────────────────────────

@app.get("/api/experiences")
async def list_experiences():
    eng = _ensure_engine()
    if not eng.neocortex:
        return {"experiences": []}
    all_exp = eng.neocortex.exp_manager.list_all()
    return {"experiences": all_exp}


# ─── 对话历史 API ──────────────────────────────────

@app.get("/api/conversations")
async def get_conversations(agent_id: str = "boss", limit: int = 100, offset: int = 0):
    eng = _ensure_engine()
    msgs = eng.get_conversations(agent_id, limit=limit, offset=offset)
    total = eng.get_conversation_count(agent_id)

    # 按日期分组
    from collections import defaultdict
    by_date = defaultdict(list)
    for m in msgs:
        ts = m.get("timestamp")
        if ts:
            dt = time_module.strftime("%Y-%m-%d", time_module.localtime(ts))
        else:
            dt = "未知日期"
        by_date[dt].append(m)

    # 按日期排序（倒序）
    dates = sorted(by_date.keys(), reverse=True)
    date_groups = []
    for d in dates:
        msgs_in_day = by_date[d]
        # 提取日期显示格式
        dt_obj = time_module.strptime(d, "%Y-%m-%d") if d != "未知日期" else None
        display = f"{dt_obj.tm_mon}月{dt_obj.tm_mday}日" if dt_obj else d
        weekdays = ["一","二","三","四","五","六","日"]
        wd = weekdays[dt_obj.tm_wday] if dt_obj else ""
        date_groups.append({
            "date": d,
            "display": display,
            "weekday": wd,
            "count": len(msgs_in_day),
            "messages": msgs_in_day,
            "agents": list(set(m.get("agent_id", "boss") for m in msgs_in_day)),
        })

    return {"date_groups": date_groups, "total": total, "agent_id": agent_id}


@app.get("/api/conversations/cross")
async def get_cross_conversations(agent_id: str = None, limit: int = 50):
    """获取跨 Agent 对话日志"""
    eng = _ensure_engine()
    router = getattr(eng, '_agent_router', None)
    if not router:
        return {"logs": []}
    from chaos_engine.pangu_engine import _agent_router as ar
    if ar:
        return {"logs": ar.get_cross_log(agent_id=agent_id, limit=limit)}
    return {"logs": []}


@app.get("/api/conversations/agents")
async def list_conversation_agents():
    eng = _ensure_engine()
    agents = eng.list_conversation_agents()
    return {"agents": agents}


@app.delete("/api/conversations")
async def clear_conversations(agent_id: str = "boss"):
    eng = _ensure_engine()
    eng.clear_conversations(agent_id)
    return {"status": "ok"}


# ─── 记忆 API ──────────────────────────────────

@app.get("/api/memory/long-term")
async def get_long_term_memory():
    """列出长期记忆"""
    eng = _ensure_engine()
    if not eng.limbic or not eng.limbic.long_term_memory:
        return {"memories": [], "count": 0}
    items = eng.limbic.long_term_memory.list_all()
    return {"memories": items, "count": len(items)}


@app.get("/api/memory/search")
async def search_memory(q: str = "", top_k: int = 10):
    """搜索所有记忆层（长期记忆 + 经验记忆 + 对话记忆）"""
    eng = _ensure_engine()
    results = {"long_term": [], "experiences": [], "conversations": []}

    # 长期记忆
    if eng.limbic and eng.limbic.long_term_memory and q:
        lt = eng.limbic.long_term_memory.search(q, top_k=top_k)
        results["long_term"] = lt

    # 经验记忆
    if eng.neocortex and q:
        all_exp = eng.neocortex.exp_manager.list_all()
        ql = q.lower()
        matched = [e for e in all_exp if ql in (e.get("trigger", "") + e.get("action", "")).lower()]
        results["experiences"] = matched[:top_k]

    # 对话记忆
    if q:
        msgs = eng.get_conversations("boss", limit=100)
        ql = q.lower()
        matched = [m for m in msgs if ql in m.get("content", "").lower()]
        results["conversations"] = matched[:top_k]

    return results


@app.get("/api/experiences")
async def list_experiences():
    """列出经验记忆"""
    eng = _ensure_engine()
    if not eng.neocortex:
        return {"experiences": []}
    all_exp = eng.neocortex.exp_manager.list_all()
    return {"experiences": all_exp}


@app.delete("/api/experiences")
async def delete_experience(exp_id: str = ""):
    """删除经验记忆"""
    eng = _ensure_engine()
    if not eng.neocortex:
        return {"status": "error", "message": "引擎未就绪"}
    ok = eng.neocortex.exp_manager.delete(exp_id)
    return {"status": "ok" if ok else "error"}

@app.get("/api/soul")
async def get_soul():
    eng = _ensure_engine()
    return eng.read_soul_file()


@app.post("/api/soul")
async def save_soul(data: dict):
    eng = _ensure_engine()
    # SOUL 由系统管理，前端只允许修改 USER.md
    eng.save_soul_file(soul="", user=data.get("user", ""))
    return {"status": "ok"}


@app.post("/api/models/set")
async def set_model(model_id: str):
    eng = _ensure_engine()
    eng.set_model(model_id)
    return {"status": "ok", "model_id": model_id}


@app.post("/api/models/save")
async def save_models(data: dict):
    eng = _ensure_engine()
    ok = eng.save_models(data.get("models", []))
    return {"status": "ok" if ok else "error"}


@app.post("/api/models/add")
async def add_model(data: dict):
    eng = _ensure_engine()
    ok, msg = eng.add_model(data.get("model", {}))
    return {"status": "ok" if ok else "error", "message": msg}


@app.post("/api/models/delete")
async def delete_model(data: dict):
    eng = _ensure_engine()
    model_id = data.get("model_id", "")
    if not model_id:
        return {"status": "error", "message": "model_id 不能为空"}
    models = eng.list_models_raw()
    new_models = [m for m in models if m["id"] != model_id]
    if len(new_models) == len(models):
        return {"status": "error", "message": f"模型不存在: {model_id}"}
    eng.save_models(new_models)
    return {"status": "ok", "model_id": model_id}


# ─── 用户画像 API ──────────────────────────────────

@app.get("/api/profile")
async def get_profile():
    return px_config.load_user_profile()


@app.post("/api/profile")
async def save_profile(data: dict):
    profile = px_config.load_user_profile()
    changed = False
    if "identity" in data:
        profile["identity"] = data["identity"]
        changed = True
    if "name" in data:
        profile["name"] = data["name"]
        changed = True
    if "onboarded" in data:
        profile["onboarded"] = data["onboarded"]
    px_config.save_user_profile(profile)

    # 身份变更时自动更新 USER.md（不碰 SOUL.md，SOUL 由系统管理员固化）
    if changed and profile.get("identity"):
        identity = profile["identity"]
        identity_labels = {
            "coder": "编程开发", "writer": "写作创作", "learner": "学习探索",
            "designer": "设计创意", "analyst": "数据分析", "explorer": "试用体验",
        }
        label = identity_labels.get(identity, identity)
        name = profile.get("name", "")
        user_content = f"""# {name if name else '用户'} 的用户信息

- 身份: {label}
- 偏好: 由 PX-1 在日常使用中自动学习
- 更新时间: {__import__("time").strftime("%Y-%m-%d %H:%M")}
"""
        eng = _ensure_engine()
        eng.save_soul_file(soul="", user=user_content)

    return {"status": "ok", "profile": profile}


# ─── 文件上传 ──────────────────────────────────────

UPLOAD_DIR = Path(__file__).parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    ext = Path(file.filename).suffix.lower() if file.filename else ".bin"
    safe_ext = ext if ext in [".jpg",".jpeg",".png",".gif",".webp",".bmp",
                               ".pdf",".doc",".docx",".xls",".xlsx",
                               ".txt",".md",".json",".py",".js",".ts",
                               ".csv",".yaml",".yml"] else ".bin"
    file_id = f"{uuid.uuid4().hex[:12]}{safe_ext}"
    dest = UPLOAD_DIR / file_id
    content = await file.read()
    if len(content) > 20 * 1024 * 1024:
        return JSONResponse(status_code=413, content={"error": "文件超过 20MB 限制"})
    dest.write_bytes(content)
    return {"url": f"/uploads/{file_id}", "filename": file.filename or file_id, "size": len(content), "mime": file.content_type or "application/octet-stream"}


@app.get("/api/health")
async def health():
    return {"status": "ok", "version": "0.3.0"}


# ─── 安全检测 API ──────────────────────────────────

from chaos_engine.security_scanner import init as sec_init, get_full_report

# 在引擎初始化时同时初始化安全模块
_sec_inited = False

@app.on_event("startup")
async def _init_security():
    global _sec_inited
    if not _sec_inited:
        sec_init(px_config.CONFIG_DIR)
        _sec_inited = True


@app.get("/api/security")
async def get_security_report():
    eng = _ensure_engine()
    ws_count = len(manager.chat_connections) + len(manager.status_connections)
    project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    report = get_full_report(project_dir=project_dir, ws_count=ws_count)
    return report


# ─── 系统设置 API ──────────────────────────────────

SETTINGS_PATH = os.path.join(px_config.CONFIG_DIR, "settings.json")


def _load_settings() -> dict:
    if not os.path.exists(SETTINGS_PATH):
        return {"monthly_budget": 200, "idle_sleep_minutes": 15}
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {"monthly_budget": 200, "idle_sleep_minutes": 15}


def _save_settings(s: dict):
    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)


@app.get("/api/settings")
async def get_settings():
    return _load_settings()


@app.post("/api/settings")
async def save_settings(data: dict):
    s = _load_settings()
    if "monthly_budget" in data:
        s["monthly_budget"] = data["monthly_budget"]
    if "idle_sleep_minutes" in data:
        s["idle_sleep_minutes"] = data["idle_sleep_minutes"]
    _save_settings(s)
    return {"status": "ok"}


# ─── 工具函数 ──────────────────────────────────────

def _fmt_uptime(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    if h > 0: return f"{h}h{m}m"
    if m > 0: return f"{m}m{s}s"
    return f"{s}s"

def _dir_size(path: str) -> str:
    p = Path(path)
    if not p.exists(): return "0 B"
    total = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    return _fmt_size(total)

def _file_size(path: str) -> str:
    p = Path(path)
    if not p.exists(): return "0 B"
    return _fmt_size(p.stat().st_size)

def _fmt_size(b: int) -> str:
    if b < 1024: return f"{b} B"
    elif b < 1024 * 1024: return f"{b/1024:.1f} KB"
    else: return f"{b/1024/1024:.1f} MB"


# ─── Vue 前端托管 ──────────────────────────────────

FRONTEND_DIST = Path(__file__).parent.parent / "frontend" / "dist"

@app.get("/")
async def serve_index():
    index_file = FRONTEND_DIST / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"error": "frontend not built"}

if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=8765, reload=True)
