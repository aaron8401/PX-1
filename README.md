<p align="center">
  <img src="frontend/public/logo.png" width="120" height="120" alt="PX-1 Logo">
</p>

<h1 align="center">PX-1 · 女娲造人计划</h1>

<p align="center">
  <strong>多 Agent 群体智能 AI 助手</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11%2B-blue">
  <img src="https://img.shields.io/badge/Vue-3-green">
  <img src="https://img.shields.io/badge/Node-18%2B-brightgreen">
  <img src="https://img.shields.io/badge/License-MIT-yellow">
  <img src="https://img.shields.io/badge/status-alpha-orange">
</p>

---

## 简介

PX-1（代号"盘古"）是一个基于 **多 Agent 群体智能架构**的 AI 助手系统。你作为 CEO 坐镇中央，盘古担任总经理，手下五员大将各司其职，协同为你服务。

### 组织架构

```
你（CEO / Boss）
   │
   └── 盘古（总经理 / 终审人）
       │
       ├── 秘书（初审专员）
       ├── 程序员（高级工程师）
       ├── 美工（设计师）
       ├── 会计（财务总监）
       └── 安保（安全总监）
```

## 核心特性

- 🧠 **三层大脑架构** — 脑干（安全启动）+ 边缘系统（记忆/情感）+ 新皮质（推理/工具）
- 🤖 **多 Agent 路由** — 根据任务类型自动分派给对应子 Agent
- 💬 **微信集成** — 扫码绑定后，微信上也能与 PX-1 对话
- 🧾 **对话持久化** — JSONL 按 Agent 分文件存储，重启不丢
- 💰 **Token 计费** — 按模型定价 × 真实消耗统计，一目了然
- 🧪 **经验自动抽取** — 每次对话自动学习，越用越聪明
- 🔌 **多模型自适应** — 同时配置 DeepSeek / 千问 / MiniMax，引擎自动选择
- 🔒 **安全检测** — 端口监控、文件完整性、入侵检测

## 快速开始

### 环境要求

| 组件 | 版本 |
|------|------|
| Python | ≥ 3.11 |
| Node.js | ≥ 18（微信绑定需要） |
| pip | ≥ 23 |

### 1. 克隆

```bash
git clone https://github.com/你的用户名/PX-1.git
cd PX-1
```

### 2. 安装后端依赖

```bash
cd backend
pip install -r requirements.txt
```

### 3. 安装前端依赖 & 构建

```bash
cd frontend
npm install
npm run build
```

### 4. 启动服务

```bash
cd backend
python3 app.py
```

浏览器打开 `http://127.0.0.1:8765` 即可使用。

### 5. （可选）启动微信适配器

```bash
cd wechat-adapter
npm install
node index.mjs
```

然后在总务科 → 微信绑定 → 扫码登录。

## 首次使用

首次打开 PX-1，新手引导会带你完成：

1. **选择身份** — 告诉 PX-1 你主要用它做什么
2. **配置模型** — 填入 API Key，至少启用一个模型
3. **绑定微信（可选）** — 扫码后微信也能用
4. **开始使用** — 点击右上角「▼ 对话」开始聊天

## 模型配置

总务科支持以下 AI 模型提供商：

| 提供商 | 推荐模型 | API 地址 |
|--------|---------|---------|
| DeepSeek | deepseek-chat | https://api.deepseek.com/v1 |
| 通义千问 | qwen3.7-max / qwen-plus | https://dashscope.aliyuncs.com/compatible-mode/v1 |
| MiniMax | MiniMax-M2.7 / MiniMax-M2.5 | https://api.minimax.chat/v1 |

**模型调度规则：**
- 盘古（主对话）→ 优先使用 DeepSeek
- 美工（设计任务）→ 优先使用千问
- 找不到首选模型时自动降级到其他可用模型

你只需填 API Key 和 API 地址，引擎自动处理模型名选择和切换。

## 项目结构

```
PX-1/
├── backend/                    # Python 后端（FastAPI）
│   ├── app.py                  # 入口，FastAPI + WebSocket
│   ├── chaos_engine/           # CHAOS 引擎核心
│   │   ├── pangu_engine.py     # PX-1 引擎封装
│   │   ├── brainstem.py        # 脑干 — 安全启动
│   │   ├── limbic.py           # 边缘系统 — 记忆/情感
│   │   ├── neocortex.py        # 新皮质 — 推理/工具调用
│   │   ├── agent_router.py     # 多 Agent 路由
│   │   ├── config.py           # 模型管理 + Agent 偏好
│   │   ├── conversation_store.py # JSONL 对话持久化
│   │   ├── experience_*.py     # 经验包系统
│   │   ├── security_scanner.py # 安全检测模块
│   │   ├── skill_*.py          # 技能包系统
│   │   └── tools/              # 工具集
│   ├── data/                   # 运行时数据（API Key 等）
│   └── requirements.txt
├── frontend/                   # Vue 3 + Element Plus 前端
│   ├── src/
│   │   ├── layouts/            # 页面布局
│   │   │   ├── OfficeArea.vue  # 办公室（Agent 状态看板）
│   │   │   ├── DataRoom.vue    # 资料室（对话/记忆查询）
│   │   │   ├── FinanceRoom.vue # 财务室（Token 计费）
│   │   │   ├── AdminRoom.vue   # 总务科（配置中心）
│   │   │   ├── ChatPanel.vue   # 对话面板
│   │   │   └── Sidebar.vue     # 侧边导航
│   │   ├── components/         # 通用组件
│   │   ├── router/             # 路由
│   │   └── assets/             # 静态资源
│   └── package.json
├── wechat-adapter/             # 微信适配器（Node.js）
│   ├── index.mjs               # HTTP 服务，对接 iLink Bot API
│   └── package.json
├── SOUL.md                     # 盘古人格设定（不可修改）
├── USER.md                     # 用户信息
└── README.md                   # 本文件
```

## 技术栈

- **后端**: Python 3.11+, FastAPI, WebSocket, SQLAlchemy
- **前端**: Vue 3, TypeScript, Element Plus, Vite
- **AI 引擎**: CHAOS v3.0 三层架构（脑干/边缘系统/新皮质）
- **微信**: Node.js, cc-weixin (iLink Bot API)
- **对话存储**: JSONL 文件
- **向量记忆**: ChromaDB + ONNX 嵌入模型

## 微信绑定（可选）

PX-1 支持通过微信收发消息：

1. 启动微信适配器：`cd wechat-adapter && node index.mjs`
2. 浏览器打开总务科 → 微信绑定 → 扫码登录
3. 登录后，微信好友给机器人发消息，PX-1 自动回复

> 微信绑定基于腾讯官方 iLink Bot API，需要 iLink 平台账号。

## 开发

### 后端热重载

```bash
cd backend
python3 app.py
```

FastAPI 的 `reload=True` 会自动监听文件变化重启。

### 前端开发模式

```bash
cd frontend
npm run dev
```

前端开发服务器在 `http://localhost:5173`，自动代理 API 到后端。

## 开源协议

[MIT License](LICENSE)

---

<p align="center">
  <sub>Built with ❤️ by 张雄飞 · <a href="mailto:aaron8401@163.com">aaron8401@163.com</a></sub>
</p>
