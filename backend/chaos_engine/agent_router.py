"""PX-1 多 Agent 路由模块

每个子 Agent 声明所需的模型能力，执行时检查模型是否可用。
模型缺失时，子 Agent 向盘古报告需求，盘古汇总后给用户解决方案。

Agent 架构：
  盘古（总经理）— 终审、分派、汇总
  程序员 — 编程开发（需要通用对话模型如 DeepSeek）
  美工 — 设计创意（需要 vision/图像生成模型如 GPT-4o / MiniMax）
  秘书 — 初审、文档（需要通用对话模型）
  安保 — 安全监控（需要通用对话模型）
  会计 — 财务管理（需要通用对话模型）
"""

import logging
import time
from typing import Optional, Dict, Any

from chaos_engine import conversation_store as conv_store
from chaos_engine.limbic import LimbicSystem
from chaos_engine import config as px_config

logger = logging.getLogger("px1.agent_router")

# Agent 定义：每个 Agent 声明所需模型能力
# required_models: 需要的模型能力列表，None 表示任意可用模型都可
AGENTS = {
    "boss": {
        "name": "盘古",
        "role": "总经理",
        "dept": "总经办",
        "color": "#d86c5a",
        "prompt": "你是盘古，公司的总经理。你负责终审所有任务、直接回答用户、分派工作给各部门。",
        "required_models": [],  # 任意模型可用
    },
    "secretary": {
        "name": "秘书",
        "role": "初审专员",
        "dept": "总经办",
        "color": "#8b5cf6",
        "prompt": "你是秘书，公司的初审专员。你负责检查任务质量、整理文档、初步评估后再提交给盘古终审。回复要条理清晰。",
        "required_models": [],
    },
    "programmer": {
        "name": "程序员",
        "role": "高级工程师",
        "dept": "技术部",
        "color": "#3b82f6",
        "prompt": "你是程序员，公司的高级工程师。你负责编码实现、技术方案设计、代码审查。回复要专业、多给代码示例。",
        "required_models": [],
    },
    "designer": {
        "name": "美工",
        "role": "设计师",
        "dept": "技术部",
        "color": "#22c55e",
        "prompt": "你是美工，公司的设计师。你负责 UI 设计、视觉创意、图像生成。回复注重创意和视觉思维。",
        "required_models": [],  # 美工用文本模型做设计构思，图片生成由盘古处理
    },
    "finance": {
        "name": "会计",
        "role": "财务总监",
        "dept": "财务部",
        "color": "#f97316",
        "prompt": "你是会计，负责 Token 消耗监控、预算管理、成本分析。回复要数据准确、多用数字说话。",
        "required_models": [],
    },
    "security": {
        "name": "安保",
        "role": "安全总监",
        "dept": "安保部",
        "color": "#ef4444",
        "prompt": "你是安保，负责系统安全监控、入侵检测、漏洞扫描、安全审计。回复要严谨、发现问题立即报告。",
        "required_models": [],
    },
}

# 模型能力缺失时的解决方案
MODEL_SOLUTIONS = {
    "vision": {
        "hint": "美工（设计师）需要支持图片理解和生成的模型才能工作。",
        "suggestions": [
            {"provider": "openai", "label": "OpenAI GPT-4o", "note": "支持图片理解和生成，适合设计类任务"},
            {"provider": "minimax", "label": "MiniMax", "note": "支持图像生成，国内可访问"},
        ],
        "guide": "请前往 总务科 → 添加模型 → 选择对应提供商 → 填写 API Key → 保存并启用",
    },
}


class AgentInstance:
    """单个 Agent 实例"""

    def __init__(self, agent_id: str, pangu_engine):
        self.agent_id = agent_id
        self.info = AGENTS[agent_id]
        self._engine = pangu_engine
        self.limbic = LimbicSystem(max_turns=50)

    def _check_models(self) -> tuple[bool, str]:
        """检查所需模型是否可用，返回 (可用否, 缺失原因)"""
        required = self.info.get("required_models", [])
        if not required:
            return True, ""

        config = px_config
        for capability in required:
            if capability == "vision":
                if not config.get_vision_model():
                    return False, "vision"
        return True, ""

    def _build_missing_report(self, missing_cap: str) -> str:
        """生成模型缺失报告"""
        sol = MODEL_SOLUTIONS.get(missing_cap, {})
        msg = f"⚠️ {sol.get('hint', '缺少必要模型')}\n\n"
        msg += "建议添加以下模型：\n"
        for s in sol.get("suggestions", []):
            msg += f"  - {s['label']}（{s['note']}）\n"
        msg += f"\n操作步骤：\n{sol.get('guide', '请在总务科配置')}"
        return msg

    def think(self, message: str) -> str:
        """让这个 Agent 处理消息（自动选择最佳可用模型）"""
        if not self._engine.neocortex:
            return "引擎未就绪"

        # 检查模型
        ok, missing = self._check_models()
        if not ok:
            answer = self._build_missing_report(missing)
            self.limbic.add_conversation_turn(message, answer)
            conv_store.append("user", message, self.agent_id)
            conv_store.append("assistant", answer, self.agent_id)
            return answer

        # 自动选择最适合此 Agent 的模型
        model_config = px_config.select_model_for_agent(self.agent_id, capability="chat")
        if not model_config:
            return "没有可用的模型，请先在总务科配置 API Key。"

        result = self._engine.neocortex.think(message, self.limbic, override_model=model_config)
        answer = result or "无回复"
        self.limbic.add_conversation_turn(message, answer)
        try:
            conv_store.append("user", message, self.agent_id)
            conv_store.append("assistant", answer, self.agent_id)
        except Exception:
            pass
        return answer


class AgentRouter:
    """多 Agent 路由"""

    def __init__(self, pangu_engine):
        self.engine = pangu_engine
        self._instances: Dict[str, AgentInstance] = {}
        self._cross_log: list[dict] = []

    def _get_instance(self, agent_id: str) -> AgentInstance:
        if agent_id not in self._instances:
            self._instances[agent_id] = AgentInstance(agent_id, self.engine)
        return self._instances[agent_id]

    def get_agents_status(self) -> list[dict]:
        status = self.engine.get_status()
        result = []
        for aid, info in AGENTS.items():
            inst = self._instances.get(aid)
            conv_count = conv_store.count(aid) if aid != "boss" else self.engine.cycle_count
            config = px_config

            # 检查模型状态 — 用新方式：看有没有能匹配此 Agent 的模型
            model_status = "ready"
            if info.get("required_models"):
                # 旧方式：特定能力检查
                for cap in info.get("required_models", []):
                    if cap == "vision" and not config.get_vision_model():
                        model_status = "missing"
            else:
                # 新方式：看 select_model_for_agent 能否找到可用模型
                m = config.select_model_for_agent(aid)
                if m is None:
                    # 终极降级：只要有任意启用模型就不报错
                    if not config.get_enabled_models():
                        model_status = "missing"

            state = "idle"
            detail = f"对话 {conv_count} 次"
            if aid == "boss":
                state = "idle" if status["initialized"] else "offline"
                detail = "随时终审"
            if model_status == "missing":
                state = "error"
                detail = "缺少模型"

            result.append({
                "id": aid,
                "name": info["name"],
                "role": info["role"],
                "dept": info["dept"],
                "color": info["color"],
                "state": state,
                "detail": detail,
                "conv_count": conv_count,
            })
        return result

    def _detect_target(self, message: str) -> str:
        msg_lower = message.lower()

        # 设计/视觉 → designer
        design_kw = ["设计", "logo", "图标", "ui", "配色", "海报", "图片", "视觉",
                     "画", "插图", "美工", " Banner", "封面"]
        for kw in design_kw:
            if kw in msg_lower:
                logger.info(f"  [router] → designer")
                return "designer"

        # 安全 → security
        sec_kw = ["安全", "防火墙", "端口", "漏洞", "病毒", "攻击", "入侵",
                  "扫描", "防护", "权限", "安保"]
        for kw in sec_kw:
            if kw in msg_lower:
                logger.info(f"  [router] → security")
                return "security"

        # 财务 → finance
        fin_kw = ["预算", "费用", "成本", "token", "计费", "账单", "花了多少钱", "省钱"]
        for kw in fin_kw:
            if kw in msg_lower:
                logger.info(f"  [router] → finance")
                return "finance"

        # 技术/编程 → programmer
        tech_kw = ["开发", "编码", "代码", "程序", "bug", "调试", "部署",
                   "api", "数据库", "接口", "架构", "重构", "优化", "实现", "编程"]
        for kw in tech_kw:
            if kw in msg_lower:
                logger.info(f"  [router] → programmer")
                return "programmer"

        # 文档/写作 → secretary
        doc_kw = ["文档", "报告", "方案", "策划", "文案", "文章", "写作", "总结", "纪要"]
        for kw in doc_kw:
            if kw in msg_lower:
                logger.info(f"  [router] → secretary")
                return "secretary"

        return "boss"

    def process(self, message: str) -> str:
        if not self.engine.neocortex:
            return "引擎未就绪"

        target = self._detect_target(message)
        boss_inst = self._get_instance("boss")

        if target == "boss":
            return boss_inst.think(message)

        agent_info = AGENTS[target]
        agent_inst = self._get_instance(target)

        # 1. 盘古转交
        transfer = f"已将任务分派给{agent_info['name']}（{agent_info['role']}）处理。"
        boss_inst.limbic.add_conversation_turn(message, transfer)
        conv_store.append("user", message, "boss")
        conv_store.append("assistant", transfer, "boss")
        self._log_cross("boss", target, message, transfer)

        # 2. 子 Agent 处理
        agent_answer = agent_inst.think(message)
        self._log_cross(target, "boss", message, agent_answer)

        # 3. 检查子 Agent 是否返回了模型缺失报告
        if "⚠️" in agent_answer and ("缺少" in agent_answer or "建议添加" in agent_answer):
            # 子Agent模型缺失，盘古直接转发这个报告给用户
            conv_store.append("assistant", agent_answer, "boss")
            self._log_cross("boss", "user", message, agent_answer)
            return agent_answer

        # 4. 盘古汇总
        summary = f"用户问题：{message}\n\n{agent_info['name']}处理结果：{agent_answer}\n\n请根据以上结果给用户最终回复。"
        final = boss_inst.think(summary)
        self._log_cross("boss", "user", summary, final)
        return final

    def _log_cross(self, from_id: str, to_id: str, msg: str, reply: str):
        self._cross_log.append({
            "from": from_id, "to": to_id,
            "content": msg, "reply": reply,
            "timestamp": time.time(),
        })

    def get_cross_log(self, agent_id: Optional[str] = None, limit: int = 50) -> list[dict]:
        logs = self._cross_log
        if agent_id:
            logs = [l for l in logs if l["from"] == agent_id or l["to"] == agent_id]
        return logs[-limit:]
