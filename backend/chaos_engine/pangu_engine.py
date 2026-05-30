"""
PX-1 混沌引擎 — 女娲造人计划主脑

从 CHAOS v3.0 fork，移除 JSON-RPC 层，暴露 Python 接口。
可直接被 FastAPI 后端导入调用。
"""

import os
import sys
import time
import json
import logging
import threading
from typing import Optional, Dict, Any, List

# ─── 对话持久化 ───
from chaos_engine import conversation_store as conv_store

# ─── 包内导入，不依赖外部 PATH ───
_ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
if _ENGINE_DIR not in sys.path:
    sys.path.insert(0, os.path.dirname(_ENGINE_DIR))

logger = logging.getLogger("PX1")

# ─── 延迟导入 AgentRouter ───
_agent_router: Optional['AgentRouter'] = None

# ─── 计费记录 JSONL ───
_BILLING_PATH = None

# 各模型定价（每百万 token 人民币，缓存未命中价）
MODEL_PRICING = {
    "DeepSeek Chat":       {"input": 1.0, "output": 2.0},
    "DeepSeek V4 Flash":   {"input": 1.0, "output": 2.0},
    "DeepSeek V4 Pro":     {"input": 12.0, "output": 24.0},
    "通义千问 Plus":        {"input": 2.0, "output": 6.0},
    "文心一言 4.0":         {"input": 3.0, "output": 9.0},
    "GLM-4-Plus":          {"input": 2.0, "output": 6.0},
    "MiniMax-M2.5":        {"input": 2.1, "output": 8.4},
    "MiniMax-M2.5-highspeed": {"input": 4.2, "output": 16.8},
    "MiniMax-M2.7":        {"input": 2.1, "output": 8.4},
    "MiniMax-M2.7-highspeed": {"input": 4.2, "output": 16.8},
    "M2-her":              {"input": 2.1, "output": 8.4},
    "Moonshot v1 8K":      {"input": 1.0, "output": 3.0},
    "混元 Turbo":           {"input": 1.5, "output": 4.5},
    "Step-1 8K":           {"input": 1.0, "output": 3.0},
    "百川4":                {"input": 1.5, "output": 4.5},
    "GPT-4o":              {"input": 15.0, "output": 60.0},
    "Claude Sonnet 4":     {"input": 20.0, "output": 80.0},
    "OpenRouter":          {"input": 2.0, "output": 6.0},
    "硅基流动":             {"input": 1.0, "output": 2.0},
}


def _get_model_pricing(model_name: str) -> tuple:
    """获取模型定价 (input_price_per_m, output_price_per_m)，找不到返回 DeepSeek 价格"""
    p = MODEL_PRICING.get(model_name, {"input": 1.0, "output": 2.0})
    return p["input"], p["output"]


def _calc_cost(model_name: str, input_tokens: int, output_tokens: int) -> float:
    """计算一次调用的费用（人民币）"""
    in_price, out_price = _get_model_pricing(model_name)
    return (input_tokens * in_price + output_tokens * out_price) / 1_000_000


def _init_billing(data_dir: str):
    global _BILLING_PATH
    _BILLING_PATH = os.path.join(data_dir, "billing.jsonl")
    os.makedirs(data_dir, exist_ok=True)


def _record_call(model_name: str, input_tokens: int, output_tokens: int, cost: float):
    """记录一次模型调用（自动初始化路径）"""
    global _BILLING_PATH
    if not _BILLING_PATH:
        _BILLING_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "billing.jsonl")
        os.makedirs(os.path.dirname(_BILLING_PATH), exist_ok=True)
    entry = {
        "model": model_name,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "tokens": input_tokens + output_tokens,
        "cost": round(cost, 6),
        "timestamp": time.time(),
    }
    try:
        with open(_BILLING_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _get_billing(year: int = None, month: int = None) -> list[dict]:
    """获取计费记录，可按年月筛选"""
    if not _BILLING_PATH or not os.path.exists(_BILLING_PATH):
        return []
    records = []
    try:
        with open(_BILLING_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except OSError:
        return []
    if year and month:
        records = [r for r in records if _ts_to_ym(r.get("timestamp", 0)) == (year, month)]
    return records


def _get_billing_summary(year: int = None, month: int = None) -> dict:
    """获取计费汇总: 总消耗, 各模型用量, 每日数据"""
    # 启动时清理超过 12 个月的数据
    _cleanup_old_billing()

    records = _get_billing(year, month)
    total_cost = sum(r.get("cost", 0) for r in records)
    total_tokens = sum(r.get("tokens", 0) for r in records)
    model_usage = {}
    daily = {}
    for r in records:
        mn = r.get("model", "未知")
        model_usage.setdefault(mn, {"calls": 0, "tokens": 0, "cost": 0.0})
        model_usage[mn]["calls"] += 1
        model_usage[mn]["tokens"] += r.get("tokens", 0)
        model_usage[mn]["cost"] += r.get("cost", 0)
        day_key = _ts_to_date_str(r.get("timestamp", 0))
        daily.setdefault(day_key, {"tokens": {}, "cost": {}})
        daily[day_key]["tokens"].setdefault(mn, 0)
        daily[day_key]["tokens"][mn] += r.get("tokens", 0)
        daily[day_key]["cost"].setdefault(mn, 0.0)
        daily[day_key]["cost"][mn] += r.get("cost", 0)
    if year and month:
        import calendar
        _, days_in_month = calendar.monthrange(year, month)
        full_daily = {}
        for d in range(1, days_in_month + 1):
            key = f"{year}-{month:02d}-{d:02d}"
            full_daily[key] = daily.get(key, {})
        daily = full_daily
    return {
        "total_cost": round(total_cost, 4),
        "total_tokens": total_tokens,
        "total_calls": len(records),
        "model_usage": model_usage,
        "daily": daily,
    }


def _ts_to_ym(ts: float) -> tuple:
    t = time.localtime(ts)
    return (t.tm_year, t.tm_mon)


def _ts_to_date_str(ts: float) -> str:
    t = time.localtime(ts)
    return f"{t.tm_year}-{t.tm_mon:02d}-{t.tm_mday:02d}"


def _cleanup_old_billing():
    """清理超过 12 个月的计费记录"""
    if not _BILLING_PATH or not os.path.exists(_BILLING_PATH):
        return
    cutoff = time.time() - 365 * 24 * 3600  # 12 个月前
    records = []
    try:
        with open(_BILLING_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                    if r.get("timestamp", 0) >= cutoff:
                        records.append(r)
                except json.JSONDecodeError:
                    continue
        if len(records) > 0:
            with open(_BILLING_PATH, "w", encoding="utf-8") as f:
                for r in records:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
    except OSError:
        pass

# ─── 惰性导入（避免启动时加载所有依赖） ───

def _lazy_import():
    """延迟加载核心模块"""
    global Brainstem, LimbicSystem, Neocortex, MCPManager, CronScheduler, WorkflowEngine, config

    from chaos_engine.brainstem import Brainstem
    from chaos_engine.limbic import LimbicSystem
    from chaos_engine.neocortex import Neocortex
    from chaos_engine.mcp_manager import MCPManager
    from chaos_engine.cron_scheduler import CronScheduler
    from chaos_engine.workflow_engine import WorkflowEngine
    from chaos_engine import config

    return Brainstem, LimbicSystem, Neocortex, MCPManager, CronScheduler, WorkflowEngine, config


class PanguEngine:
    """PX-1 混沌引擎 — 三层架构：脑干 / 边缘系统 / 新皮质"""

    def __init__(self):
        self.start_time = time.time()
        self.cycle_count = 0
        self.initialized = False
        self._ready_event = threading.Event()

        self.brainstem = None
        self.limbic = None
        self.neocortex = None
        self.mcp_manager = None
        self.cron_scheduler = None
        self.workflow_engine = None
        self._config = None

        try:
            B, L, N, M, C, W, cfg = _lazy_import()
            self._Brainstem = B
            self._LimbicSystem = L
            self._Neocortex = N
            self._MCPManager = M
            self._CronScheduler = C
            self._WorkflowEngine = W
            self._config = cfg

            self._init_subsystems()
            self.initialized = True
            self._ready_event.set()
            logger.info("PX-1 混沌引擎初始化完成")
        except Exception as e:
            logger.error(f"引擎初始化失败: {e}")
            import traceback
            traceback.print_exc()

    def wait_ready(self, timeout: float = 10.0) -> bool:
        """等待引擎就绪"""
        return self._ready_event.wait(timeout=timeout)

    def _init_subsystems(self):
        cfg = self._config

        # 初始化对话持久化
        conv_store.init(cfg.CONFIG_DIR)

        # 初始化计费系统
        _init_billing(cfg.CONFIG_DIR)

        # 脑干
        self.brainstem = self._Brainstem()
        self.brainstem.secure_boot()

        # 边缘系统
        self.limbic = self._LimbicSystem(max_turns=cfg.MAX_CONVERSATION_TURNS)
        self.limbic.init_long_term_memory()

        # 新皮质
        self.neocortex = self._Neocortex()
        self.neocortex.initialize()

        # MCP
        self.mcp_manager = self._MCPManager()
        self.mcp_manager.initialize()

        # 定时调度器
        self.cron_scheduler = self._CronScheduler()
        self.cron_scheduler.start()

        # 工作流引擎
        self.workflow_engine = self._WorkflowEngine()
        if self.neocortex:
            executor = self.neocortex.skill_executor if self.neocortex.skill_executor else None
            registry = getattr(self.neocortex, 'tool_registry', None)
            self.workflow_engine.set_dependencies(executor, registry)
        self.workflow_engine.start()

        # 初始化 Agent 路由
        global _agent_router
        from chaos_engine.agent_router import AgentRouter
        _agent_router = AgentRouter(self)

        logger.info("  [px1] 多 Agent 路由就绪")

        logger.info("  [px1] 三层架构就绪（脑干 + 边缘系统 + 新皮质）")

    def process_message(self, message: str, context: Optional[Dict] = None) -> Dict[str, Any]:
        """处理用户消息，返回回复

        通过 AgentRouter 进行多 Agent 路由分发和记录。
        """
        if not self.initialized:
            return {"answer": "引擎正在初始化，请稍后再试", "cycle": 0}

        self.cycle_count += 1

        # 通过 AgentRouter 处理（多 Agent 路由）
        global _agent_router
        if _agent_router:
            answer = _agent_router.process(message)
        else:
            answer = self.neocortex.think(message, self.limbic) or "无回复"

        if self.limbic:
            self.limbic.add_conversation_turn(message, answer)

        # 持久化对话记录（无论走不走 router 都记录）
        try:
            from chaos_engine import conversation_store as conv_store
            conv_store.append("user", message, "boss")
            conv_store.append("assistant", answer, "boss")
        except Exception:
            pass
        try:
            # 计费：用实际调用的模型名（走 agent 偏好选择），不用 get_selected_model
            from chaos_engine import config as px_config
            billing_model = px_config.select_model_for_agent("boss", capability="chat")
            model_name = billing_model.get("name", "未知") if billing_model else "未知"
            input_tokens = max(1, len(message) // 4)
            output_tokens = max(1, len(answer) // 4)
            cost = _calc_cost(model_name, input_tokens, output_tokens)
            if _BILLING_PATH:
                _record_call(model_name, input_tokens, output_tokens, cost)
            else:
                logger.warning(f"计费跳过: _BILLING_PATH 未初始化")
        except Exception as e:
            logger.warning(f"计费异常: {e}")

        return {
            "answer": answer,
            "cycle": self.cycle_count,
        }

    def get_agents_status(self) -> list[dict]:
        """获取所有 Agent 状态"""
        global _agent_router
        if _agent_router:
            return _agent_router.get_agents_status()
        # fallback
        status = self.get_status()
        return [
            {"id": "boss", "name": "盘古", "role": "总经理", "state": "idle" if status["initialized"] else "offline",
             "detail": "随时终审", "dept": "总经办", "color": "#d86c5a"},
            {"id": "secretary", "name": "秘书", "role": "初审专员", "state": "working",
             "detail": f"引擎 {status.get('engine','')}", "dept": "总经办", "color": "#8b5cf6"},
            {"id": "dev-a", "name": "开发A", "role": "高级工程师", "state": "working",
             "detail": f"模型: {status.get('selected_model_name','未配置')}", "dept": "技术部", "color": "#3b82f6"},
            {"id": "dev-b", "name": "测试B", "role": "测试工程师", "state": "idle",
             "detail": "待命", "dept": "技术部", "color": "#22c55e"},
            {"id": "finance", "name": "会计", "role": "财务总监", "state": "idle",
             "detail": f"对话轮次: {self.cycle_count}", "dept": "财务部", "color": "#f97316"},
            {"id": "security", "name": "安保", "role": "安全总监", "state": "working",
             "detail": "系统运行正常", "dept": "安保部", "color": "#ef4444"},
        ]

    def get_status(self) -> Dict[str, Any]:
        """获取引擎状态"""
        uptime = time.time() - self.start_time
        model = self.neocortex.get_selected_model() if self.neocortex else None

        all_models = self._config.load_cloud_models() if self._config else []

        return {
            "engine": "PX-1 / CHAOS v3.0",
            "uptime": round(uptime, 1),
            "cycle_count": self.cycle_count,
            "initialized": self.initialized,
            "selected_model": model.get("id") if model else "",
            "selected_model_name": model.get("name", "") if model else "未设置",
            "model_configured": model is not None and bool(model.get("api_key", "")),
            "total_models": len(all_models),
            "enabled_models": len(self._config.get_enabled_models()) if self._config else 0,
            "data_dir": self._config.CONFIG_DIR if self._config else "",
        }

    def set_model(self, model_id: str):
        """切换当前模型"""
        if self.neocortex:
            self.neocortex.set_model(model_id)

    def list_models_raw(self) -> list:
        """列出所有已配置模型（原始数据，含 API Key）"""
        if not self._config:
            return []
        return self._config.load_cloud_models()

    def list_models(self) -> list:
        """列出所有已配置模型（隐藏 API Key）"""
        if not self._config:
            return []
        models = self._config.load_cloud_models()
        safe = []
        for m in models:
            sm = dict(m)
            ak = sm.get("api_key", "")
            if ak and len(ak) > 8:
                sm["api_key"] = ak[:8] + "..." + ak[-4:]
            elif ak:
                sm["api_key"] = "****"
            safe.append(sm)
        return safe

    def save_models(self, models: list) -> bool:
        """保存全部模型配置到 JSON 文件"""
        if not self._config:
            return False
        try:
            self._config.save_cloud_models(models)
            return True
        except Exception as e:
            logger.error(f"保存模型配置失败: {e}")
            return False

    def add_model(self, model_config: dict) -> tuple[bool, str]:
        """添加一个新模型配置"""
        if not self._config:
            return False, "配置系统未就绪"
        models = self._config.load_cloud_models()
        mid = model_config.get("id", "")
        if not mid:
            return False, "模型 ID 不能为空"
        if any(m["id"] == mid for m in models):
            return False, f"模型 ID 已存在: {mid}"
        models.append(model_config)
        self._config.save_cloud_models(models)
        return True, "ok"

    # ─── 对话历史 ───

    def get_conversations(self, agent_id: str = "boss", limit: int = 100, offset: int = 0) -> list[dict]:
        """获取对话历史"""
        return conv_store.read(agent_id, limit=limit, offset=offset)

    def get_conversation_count(self, agent_id: str = "boss") -> int:
        return conv_store.count(agent_id)

    def list_conversation_agents(self) -> list[str]:
        return conv_store.list_agents()

    def clear_conversations(self, agent_id: str = "boss"):
        conv_store.clear(agent_id)

    # ─── SOUL / USER.md ───

    _SOUL_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..")

    def read_soul_file(self) -> dict:
        soul_path = os.path.join(self._SOUL_DIR, "SOUL.md")
        user_path = os.path.join(self._SOUL_DIR, "USER.md")
        soul = ""
        user = ""
        if os.path.exists(soul_path):
            with open(soul_path, "r", encoding="utf-8") as f:
                soul = f.read()
        if os.path.exists(user_path):
            with open(user_path, "r", encoding="utf-8") as f:
                user = f.read()
        return {"soul": soul, "user": user}

    def save_soul_file(self, soul: str = "", user: str = ""):
        soul_path = os.path.join(self._SOUL_DIR, "SOUL.md")
        user_path = os.path.join(self._SOUL_DIR, "USER.md")
        if soul:
            with open(soul_path, "w", encoding="utf-8") as f:
                f.write(soul)
        if user:
            with open(user_path, "w", encoding="utf-8") as f:
                f.write(user)

    # ─── 计费查询 ───

    def get_billing_summary(self, year: int = None, month: int = None) -> dict:
        return _get_billing_summary(year, month)

    def shutdown(self):
        """关闭引擎"""
        if self.cron_scheduler:
            self.cron_scheduler.stop()
        if self.workflow_engine:
            self.workflow_engine.stop()
        if self.brainstem:
            self.brainstem.shutdown()
        logger.info("PX-1 引擎已关闭")


# ─── 单例 ───
_engine: Optional[PanguEngine] = None


def get_engine() -> PanguEngine:
    global _engine
    if _engine is None:
        _engine = PanguEngine()
    return _engine
