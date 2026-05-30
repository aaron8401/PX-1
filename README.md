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
  <img src="https://img.shields.io/badge/version-1.0.0-orange">
</p>

---

## 目录

- [简介](#简介)
- [环境要求](#环境要求)
- [快速开始](#快速开始)
- [模型配置](#模型配置)
- [微信绑定](#微信绑定)
- [项目结构](#项目结构)
- [常见问题](#常见问题)
- [技术栈](#技术栈)
- [联系](#联系)

---

## 简介

PX-1（代号"盘古"）是一个基于多 Agent 群体智能架构的 AI 助手系统。你作为 CEO 坐镇中央，盘古担任总经理，手下五员大将各司其职。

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

### 核心特性

- **三层大脑架构**：脑干（安全启动）+ 边缘系统（记忆）+ 新皮质（推理/工具）
- **多 Agent 路由**：根据任务类型自动分派给对应子 Agent
- **微信集成**：扫码绑定后微信上也能聊天
- **对话持久化**：JSONL 文件存储，重启不丢
- **Token 计费**：按模型定价自动统计
- **经验自动抽取**：越用越聪明
- **多模型自适应**：支持 DeepSeek / 千问 / MiniMax，自动选择
- **安全检测**：端口监控、文件完整性、入侵检测

---

## 环境要求

| 组件 | 最低版本 | 说明 |
|------|---------|------|
| Python | ≥ 3.11 | 后端运行环境 |
| pip | ≥ 23 | Python 包管理器 |
| Node.js | ≥ 18 | 构建前端 + 运行微信适配器 |
| npm | ≥ 9 | Node 包管理器 |

> Windows 用户建议使用 Python 3.11+ 版本，安装时勾选"Add Python to PATH"。
> macOS/Linux 用户建议通过系统包管理器安装（homebrew / apt）。

---

## 快速开始

### 1. 克隆项目

```bash
git clone https://github.com/aaron8401/PX-1.git
cd PX-1
```

### 2. 安装后端依赖

```bash
cd backend
pip install -r requirements.txt
```

> **常见问题：**
> - **pip 安装慢**：使用国内镜像 `pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple`
> - **Windows 报错**：确保已安装 Microsoft C++ Build Tools，或使用管理员模式运行终端
> - **macOS arm64 报错**：部分包可能需要 Rosetta 2，运行 `softwareupdate --install-rosetta`

### 3. 安装前端依赖并构建

```bash
cd frontend
npm install
npm run build
```

> **常见问题：**
> - **npm install 报错**：检查 Node.js 版本（`node -v`），需要 ≥ 18
> - **npm run build 报错**：尝试 `npx vite build`，或删除 `node_modules` 重新 `npm install`
> - **TypeScript 类型错误**：不影响构建，vite build 会跳过类型检查强制构建

### 4. 启动服务

```bash
cd backend
python3 app.py
```

启动后浏览器打开 **http://127.0.0.1:8765** 即可使用。

> **Windows 用户注意：** 使用 `python app.py` 而非 `python3 app.py`

### 5. 新手引导

首次打开页面会自动弹出新手引导，分步教你：
1. **选择身份** — 告诉 PX-1 你主要用它做什么
2. **配置模型** — 填入 API Key 启用模型
3. **绑定微信（可选）** — 扫码后微信也能用
4. **开始使用** — 点右上角「▼ 对话」聊天

左侧导航底部随时可以点「新手引导」重新查看。

---

## 模型配置

PX-1 使用 OpenAI 兼容 API 协议，**支持目前市面上所有主流 AI 模型**。只要模型厂商提供了 OpenAI 兼容的 API 接口，就能直接使用。

目前已完成配置适配的提供商（开箱即用）：

| 提供商 | 推荐模型 | API 地址 |
|--------|---------|---------|
| **DeepSeek** | `deepseek-chat` | https://api.deepseek.com/v1 |
| **通义千问** | `qwen3.7-max` | https://dashscope.aliyuncs.com/compatible-mode/v1 |
| **MiniMax** | `MiniMax-M2.7` | https://api.minimax.chat/v1 |

### 配置步骤

1. 打开总务科 → 模型配置
2. 点击「添加模型」
3. 选择提供商，自动填充 API 地址和模型名
4. 填写 API Key（从对应官网申请）
5. 确保「已启用」开关打开
6. 点击保存

> **获取 API Key：**
> - DeepSeek：https://platform.deepseek.com/api_keys
> - 通义千问：https://bailian.console.aliyun.com
> - MiniMax：https://platform.minimaxi.com

### 模型调度规则

引擎会根据任务类型和 Agent 偏好自动选择最佳模型：

| Agent | 首选模型 | 降级 |
|-------|---------|------|
| 盘古（主对话） | DeepSeek | 千问 → MiniMax |
| 美工（设计） | 千问 | MiniMax → DeepSeek |
| 其他 Agent | DeepSeek | 千问 → MiniMax |

只要**至少启用一个模型**，所有 Agent 就能工作。API Key 和 API 地址填好后，模型名由引擎自动管理。

---

## 微信绑定

PX-1 支持通过微信收发消息，基于腾讯官方 iLink Bot API。

### 第一步：启动微信适配器

```bash
cd wechat-adapter
npm install
node index.mjs
```

看到输出 `[wechat-adapter] started on port 18081` 表示启动成功。

### 第二步：扫码登录

在总务科 → 微信绑定 → 点击「扫码登录」，用微信扫描页面上的二维码。

### 第三步：开始使用

登录后，微信好友给机器人发消息，PX-1 会自动回复。

> **注意事项：**
> - 微信适配器需要单独启动（与后端服务是两个独立进程）
> - iLink Bot API 可能需要实名认证和充值
> - Session token 保存在 `~/.cc-weixin/token.json`，重启后自动恢复登录状态

---

## 项目结构

```
PX-1/
├── backend/                    # Python 后端（FastAPI）
│   ├── app.py                  # 入口文件
│   ├── chaos_engine/           # CHAOS 引擎核心
│   │   ├── pangu_engine.py     # PX-1 引擎封装
│   │   ├── brainstem.py        # 脑干（安全启动）
│   │   ├── limbic.py           # 边缘系统（记忆）
│   │   ├── neocortex.py        # 新皮质（推理/工具）
│   │   ├── agent_router.py     # 多 Agent 路由
│   │   ├── config.py           # 模型管理 + Agent 偏好
│   │   ├── conversation_store.py # 对话持久化
│   │   ├── security_scanner.py # 安全检测
│   │   └── tools/              # 工具集
│   ├── data/                   # 运行时数据（自动生成）
│   │   ├── cloud_models.example.json  # 模型配置模板
│   │   └── .gitkeep
│   └── requirements.txt
├── frontend/                   # Vue 3 前端
│   ├── src/
│   │   ├── layouts/
│   │   │   ├── OfficeArea.vue  # 办公室（Agent 看板）
│   │   │   ├── DataRoom.vue    # 资料室（对话/记忆）
│   │   │   ├── FinanceRoom.vue # 财务室（计费）
│   │   │   ├── AdminRoom.vue   # 总务科（配置）
│   │   │   ├── ChatPanel.vue   # 对话面板
│   │   │   └── Sidebar.vue     # 导航栏
│   │   └── components/
│   │       └── GuideModal.vue  # 新手引导
│   └── package.json
├── wechat-adapter/             # 微信适配器（Node.js）
│   ├── index.mjs               # HTTP 服务
│   └── package.json
├── SOUL.md                     # 盘古人格设定
├── USER.md                     # 用户信息
└── README.md
```

---

## 常见问题

### Q: 启动后浏览器访问不了？

确保服务正在运行：
```bash
# 检查端口
lsof -i :8765
# 如果端口被占用，先杀掉旧进程再重启
lsof -ti :8765 | xargs kill -9
```

### Q: 所有 Agent 显示"异常"？

**没有配置模型 API Key。** 去总务科 → 模型配置 → 添加一个模型并填入 API Key，启用后保存。

### Q: 对话框一直显示"连接中"？

WebSocket 连接失败。检查后端是否正常运行，刷新页面重试。

### Q: 微信绑定后收不到回复？

1. 确认 wechat-adapter 正在运行（`node index.mjs`）
2. 确认后端服务正在运行（`python3 app.py`）
3. 检查 iLink 平台账号是否实名认证和余额充足
4. 查看适配器控制台是否有错误输出

### Q: 对话记录重启后消失了？

对话记录存在 `backend/data/conversations/` 目录下的 JSONL 文件中。删除该目录会导致历史丢失。如果需要保留，不要删除此目录。

### Q: 如何切换默认模型？

引擎自动根据 Agent 偏好选择模型。如果你想主对话走其他模型，可以在总务科调整启用状态，或者修改 `backend/chaos_engine/config.py` 中的 `AGENT_MODEL_PREFERENCE`。

### Q: Windows 上运行报错？

- 使用 `python` 而不是 `python3`
- 如果 pip 安装报错，尝试 `pip install --upgrade setuptools wheel`
- 前端构建建议使用 Git Bash 或 WSL

---

## 技术栈

- **后端**：Python 3.11+, FastAPI, WebSocket
- **前端**：Vue 3, TypeScript, Element Plus, Vite
- **AI 引擎**：CHAOS v3.0 三层架构
- **微信**：Node.js, cc-weixin (iLink Bot API)
- **对话存储**：JSONL 文件
- **向量记忆**：ChromaDB + ONNX 嵌入模型

---

## 联系

<p align="center">
  <sub>Built with ❤️ by 张雄飞 · <a href="mailto:aaron8401@163.com">aaron8401@163.com</a></sub>
</p>
