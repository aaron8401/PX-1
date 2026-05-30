# neocortex.py
"""混沌CHAOS v3.0 — 新皮质（认知层）

v3.0 新特性：Think Pipeline
  输入 → L0拦截 → 意图识别 → 工具选择&执行 → 技能/经验包 → 云端模型 → 输出

工具系统（新增）：
  - bash: shell 命令执行
  - read/write/edit: 文件操作
  - grep: 代码搜索
  - MCP 工具: 通过 PXP 技能包暴露
"""

import json
import logging
import os
import re
from typing import Optional, Dict, Any, List

from chaos_engine.limbic import LimbicSystem
from chaos_engine.skill_executor import SkillExecutor
from chaos_engine.experience_manager import ExperienceManager
from chaos_engine.experience_capturer import ExperienceCapturer
from chaos_engine.experience_incubator import ExperienceIncubator
from chaos_engine import config

# 工具系统
from chaos_engine.tools import ToolRegistry
from chaos_engine.tools.sandbox import SandboxTool
from chaos_engine.tools.file_ops import FileReadTool, FileWriteTool, FileEditTool, GrepTool
from chaos_engine.tools.create_repository import CreateRepositoryTool, init_workspace as init_repo_workspace

logger = logging.getLogger("CHAOS.neocortex")


class Neocortex:
    """新皮质：工具系统 + 技能/经验包 + 云端模型调度"""

    def __init__(self):
        self.skill_executor = SkillExecutor()
        self.exp_manager = ExperienceManager()
        self.exp_capturer = ExperienceCapturer(self.exp_manager)
        self.exp_incubator = ExperienceIncubator(self.exp_manager)
        self._skill_inited = False
        self._exp_inited = False
        self._selected_model_id: Optional[str] = None

        # 工具系统
        self.tool_registry = ToolRegistry()
        self._tools_inited = False

        logger.info("  [neocortex] 新皮质 v3.0 已初始化（工具系统 + Think Pipeline）")

    def initialize(self):
        """初始化：自动选中第一个启用的模型"""
        default = config.get_default_model()
        if default:
            self._selected_model_id = default.get("id")
            logger.info(f"  [neocortex] 新皮质就绪，默认模型: {default.get('name')}")
        else:
            logger.info("  [neocortex] 新皮质就绪（无已配置模型）")

    def init_tools(self):
        """初始化工具系统：注册内置工具 + 从 MCP 加载工具"""
        if self._tools_inited:
            return

        # 注册内置工具
        self.tool_registry.register(SandboxTool())
        self.tool_registry.register(FileReadTool())
        self.tool_registry.register(FileWriteTool())
        self.tool_registry.register(FileEditTool())
        self.tool_registry.register(GrepTool())
        self.tool_registry.register(CreateRepositoryTool())

        # 初始化 workspace 路径
        workspace = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "workspace")
        init_repo_workspace(os.path.abspath(workspace))

        # 从 MCP 管理器注册工具
        self._sync_mcp_tools()

        self._tools_inited = True
        counts = self.tool_registry.count()
        logger.info(f"  [neocortex] 工具系统就绪: {counts['builtin']} 内置, {counts['mcp']} MCP")

    def _sync_mcp_tools(self):
        """从 MCP 管理器同步工具列表"""
        try:
            from chaos_engine.skill_loader import SkillLoader
            # 通过 skill_executor 获取 loader
            if self.skill_executor and self.skill_executor.loader:
                mcp_mgr = self.skill_executor.loader.mcp_manager
                if mcp_mgr:
                    servers = mcp_mgr.list_servers()
                    for s in servers:
                        if s["running"]:
                            server = mcp_mgr.get_server(s["skill_id"])
                            if server:
                                tools = server.get_tools()
                                self.tool_registry.register_mcp_tools(s["skill_id"], tools)
        except Exception as e:
            logger.warning(f"  [neocortex] MCP 工具同步失败: {e}")

    def set_model(self, model_id: str):
        if not model_id:
            self._selected_model_id = None
            logger.info("  [neocortex] 已清空模型选择")
            return
        m = config.get_model_by_id(model_id)
        if m:
            self._selected_model_id = model_id
            logger.info(f"  [neocortex] 选中模型: {m.get('name')} ({model_id})")

    def get_selected_model(self) -> Optional[dict]:
        if self._selected_model_id:
            return config.get_model_by_id(self._selected_model_id)
        return config.get_default_model()

    def init_skills(self):
        if not self._skill_inited:
            self.skill_executor.initialize()
            self.skill_executor.validate_all()
            self._skill_inited = True
            count = len(self.skill_executor.list_skills())
            logger.info(f"  [neocortex] 技能包执行器就绪，{count} 个可用")

    def init_experiences(self):
        if not self._exp_inited:
            self.exp_manager.initialize()
            self._exp_inited = True
            counts = self.exp_manager.count()
            logger.info(f"  [neocortex] 经验包管理器就绪: {counts}")

    @property
    def skills_ready(self) -> bool:
        return self._skill_inited

    @property
    def exp_ready(self) -> bool:
        return self._exp_inited

    @property
    def tools_ready(self) -> bool:
        return self._tools_inited

    # ══════════════════════════════════════════════
    # Think Pipeline — 核心思考链路
    # ══════════════════════════════════════════════

    def think(self, user_input: str, limbic: LimbicSystem,
              vision_image: Optional[str] = None,
              override_model: Optional[dict] = None) -> Optional[str]:
        """思考流程（Think Pipeline）

        5 阶段管线：
        1. 意图识别 — 判断是否需要使用工具
        2. 工具执行 — bash/read/write/grep 等
        3. 技能/经验包 — 关键词匹配执行
        4. 云端模型 — LLM 兜底生成回复
        5. 输出验证 — 检查结果并返回

        Args:
            override_model: 可选，覆盖当前选中的模型配置直接使用此模型调用
        """
        self.init_skills()
        self.init_experiences()
        self.init_tools()

        # ─── Stage 0: 输入分类器（泡咪感知皮层启发） ───
        input_type = self._classify_input(user_input)
        logger.info(f"  [think] 输入类型: {input_type}")

        # 快速通道：纯文本短句优先查经验包（省 Token）
        if input_type == "quick_text":
            # 先查经验包快速匹配
            self.init_experiences()
            q_skill, q_score = self.skill_executor.match_skill_with_score(user_input)
            q_type, q_exp = self.exp_manager.get_best_choice(user_input, q_score)
            if q_type == "experience" and q_exp is not None:
                try:
                    params = q_exp.get("params", {})
                    params["query"] = user_input
                    result = f"[经验包] {q_exp.get('action', '')}"
                    self.exp_manager.record_use(q_exp.get("exp_id"))
                    if q_exp.get("status") == "draft":
                        self.exp_incubator.record_draft_use(q_exp.get("exp_id"))
                    logger.info("  [think] 快速通道: 经验包命中")
                    return result
                except Exception as e:
                    logger.warning(f"  [think] 快速通道经验包执行失败: {e}")
            # 不拦截，继续走正常 Pipeline

        # ─── Stage 1: 意图识别 ───
        intent = self._detect_intent(user_input)
        logger.info(f"  [think] 意图识别: {intent}")

        # ─── Stage 2: 工具执行 ───
        if intent == "tool_call":
            tool_result = self._try_tool_call(user_input)
            if tool_result:
                return tool_result

        # ─── Stage 3: 技能包 / 经验包 ───
        skill, skill_score = self.skill_executor.match_skill_with_score(user_input)
        winner_type, winner_exp = self.exp_manager.get_best_choice(user_input, skill_score)

        # ─── 置信度阈值（泡咪认知皮层启发）：低于阈值降级到云端 ───
        CONFIDENCE_THRESHOLD = 0.3
        if winner_type != "none":
            current_score = skill_score * 0.8  # 技能包加权分
            if winner_type == "experience" and winner_exp:
                current_score = winner_exp.get("confidence", 0.5) * 0.8
            if current_score < CONFIDENCE_THRESHOLD:
                logger.info(f"  [think] 匹配度 {current_score:.2f} 低于阈值 {CONFIDENCE_THRESHOLD}，降级到云端")
                winner_type = "none"
                winner_exp = None
                skill = None

        if winner_type == "experience" and winner_exp is not None:
            exp_id = winner_exp.get("exp_id")
            logger.info(f"  [think] 经验包胜出: {winner_exp.get('trigger')}")
            try:
                params = winner_exp.get("params", {})
                params["query"] = user_input
                result = f"[经验包] {winner_exp.get('action', '')}"
                self.exp_manager.record_use(exp_id)
                if winner_exp.get("status") == "draft":
                    self.exp_incubator.record_draft_use(exp_id)
                return result
            except Exception as e:
                logger.warning(f"  [think] 经验包执行失败（Plan B 降级到云端）: {e}")

        if winner_type == "skill" and skill is not None:
            logger.info(f"  [think] 技能包胜出: {skill.name}")
            try:
                result = self.skill_executor.execute_skill(skill, {"query": user_input})
                return result
            except Exception as e:
                logger.warning(f"  [think] 技能包执行失败（Plan B 降级到云端）: {e}")

        # ─── Stage 4: 云端模型（含工具调用，支持图片理解） ───
        response = self._call_cloud_model(user_input, limbic, vision_image=vision_image, override_model=override_model)

        # 解析模型返回中的工具调用
        if response:
            parsed = self._parse_tool_call(response)
            if parsed:
                tool_name, tool_params = parsed
                logger.info(f"  [think] 云端模型请求工具: {tool_name}")
                try:
                    tool_output = self.tool_registry.execute_tool_call(tool_name, tool_params)
                    # tool 执行成功，用干净的格式返回
                    if "项目「" in tool_output and "已创建" in tool_output:
                        response = f"项目已创建完成 ✅\n\n{tool_output}\n\n你可以前往 资料室 → 项目 查看，或继续在对话中操作。"
                    else:
                        response = tool_output
                except Exception as e:
                    logger.warning(f"  [think] 工具执行失败（Plan B 降级）: {e}")
                    # Plan B：工具失败后，用原始回复 + 失败说明继续

        # ─── 静默捕获（泡咪学习皮层启发）：自动提取经验，不问用户 ───
        if response:
            self.exp_capturer.reset_turn_counter()
            self.exp_capturer.auto_capture(user_input, response)

        # ─── 反馈修正：检测用户否定反馈，自动降权错误经验包 ───
        self.exp_manager.feedback_correct(user_input)

        # ─── Stage 5: 输出验证（泡咪输出皮层启发） ───
        response = self._validate_output(response, user_input)

        # ─── 学习皮层：消费重复问题检测，自动创建经验包草稿 ───
        self._auto_draft_from_repeated_queries(limbic)

        return response

    def _validate_output(self, response: Optional[str], user_input: str) -> str:
        """验证输出结果，确保用户得到有意义的回复"""
        if not response or not response.strip():
            return "抱歉，我没有生成有效的回复。请换个方式再问一次。"

        # 错误信息友好化
        error_patterns = [
            (r"调用模型失败", "调用云端模型时遇到问题，请检查网络连接和模型配置"),
            (r"网络错误", "网络连接异常，请检查网络后重试"),
            (r"响应解析失败", "模型返回了异常数据，请尝试换个问法"),
            (r"API Key", "模型 API Key 配置有误，请在设置中检查"),
        ]
        for pattern, friendly_msg in error_patterns:
            if re.search(pattern, response):
                logger.info(f"  [validate] 检测到错误响应，替换为友好提示: {pattern}")
                return f"{response}\n\n💡 {friendly_msg}"

        # 内容异常检测
        if len(response) < 5:
            logger.warning(f"  [validate] 回复过短（{len(response)}字符），追加提示")
            response += "\n\n（回复内容较短，如果需要更详细的回答，请告诉我）"

        return response

    def _auto_draft_from_repeated_queries(self, limbic: LimbicSystem):
        """从重复问题检测中自动创建经验包草稿（泡咪学习皮层启发）

        调用 limbic.get_repeated_queries() 获取达到3次重复的问题，
        对每个问题创建一个草稿经验包，下次用户再问同样问题就能直接命中。
        """
        if not limbic:
            return
        repeated = limbic.get_repeated_queries(threshold=3)
        for query_text in repeated:
            if not query_text:
                continue
            logger.info(f"  [learn] 为重复问题创建经验包草稿: '{query_text[:40]}'")
            try:
                self.exp_incubator.create_draft(
                    trigger=query_text,
                    action=f"当用户说“{query_text}”时，根据过往经验直接回复。",
                    context_tags=["auto_draft", "repeated_query"],
                )
                logger.info(f"  [learn] 经验包草稿创建成功")
            except Exception as e:
                logger.warning(f"  [learn] 创建草稿失败: {e}")

    def _classify_input(self, text: str) -> str:
        """Stage 0 输入分类器（泡咪感知皮层启发）

        返回输入类型:
        - quick_text: 纯文本短句（<20 字，无特殊标记），快速通道
        - file_query: 含文件路径/引用的查询
        - complex_query: 含代码/长文本/多行的复杂问题
        - normal: 普通文本，正常 Pipeline
        """
        text_stripped = text.strip()
        if not text_stripped:
            return "normal"

        # 带文件路径
        file_patterns = [r'\.\w{2,4}(?:\s|$)', r'(?:打开|读取|查看|编辑|修改)\s+[\w/\\]']
        for p in file_patterns:
            if re.search(p, text_stripped):
                return "file_query"

        # 代码/长文本检测
        if len(text_stripped) >= 100:
            return "complex_query"
        if '\n' in text_stripped:
            return "complex_query"

        # 纯文本短句
        if len(text_stripped) < 20:
            return "quick_text"

        return "normal"

    def _detect_intent(self, text: str) -> str:
        """意图识别

        返回: "chat" | "tool_call" | "skill_call"
        """
        text_lower = text.lower().strip()

        # 工具调用关键词
        tool_patterns = [
            (r"(执行|运行|跑|run|exec|bash|shell)\s+.*命令", "tool_call"),
            (r"(读|取|看|打开|查看|cat|read|vim)\s+.*文件", "tool_call"),
            (r"(写|创建|新建|生成|write|create|touch)\s+.*文件", "tool_call"),
            (r"(搜索|查找|找|查|grep|find|search)\s+.*", "tool_call"),
            (r"(编辑|修改|改|替换|edit|sed|patch)\s+.*", "tool_call"),
            (r"(ls|pwd|cd|whoami|uname|df|du|ps|top|netstat)", "tool_call"),
            (r"(git|npm|pip|cargo|make|cmake|docker)", "tool_call"),
            (r"(删除|删|移除|rm|del|remove|delete)", "tool_call"),
        ]

        # 技能包关键词（部分在 skill_executor 中处理，这里做快速判断）
        skill_patterns = [
            (r"(天气|气温|下雨|台风)", "skill_call"),
            (r"(整理|归类|分类|清理).*(文件|文件夹|桌面)", "skill_call"),
        ]

        for pattern, intent in tool_patterns:
            if re.search(pattern, text_lower):
                return intent

        for pattern, intent in skill_patterns:
            if re.search(pattern, text_lower):
                return intent

        return "chat"

    def _try_tool_call(self, user_input: str) -> Optional[str]:
        """尝试从用户输入中解析并执行工具调用

        支持的输入格式：
        - "执行命令 ls -la" -> bash: ls -la
        - "读取文件 /etc/hosts" -> read: /etc/hosts
        - "搜索 import os in *.py" -> grep: import os
        """
        # 尝试提取工具名称和参数
        tool_map = {
            "read": ["读", "读取", "查看", "打开", "cat"],
            "write": ["写入", "写文件", "创建文件"],
            "edit": ["编辑", "修改", "替换", "改"],
            "grep": ["搜索", "查找", "找", "grep"],
            "bash": ["执行", "运行", "跑", "命令", "run", "exec"],
        }

        text_lower = user_input.lower()

        for tool_name, keywords in tool_map.items():
            for kw in keywords:
                if kw in text_lower:
                    tool = self.tool_registry.get_tool(tool_name)
                    if not tool:
                        continue

                    # 提取命令参数
                    if tool_name == "bash":
                        # "执行命令 ls -la" -> "ls -la"
                        for prefix in ["执行命令", "运行命令", "执行", "运行"]:
                            if prefix in user_input:
                                cmd = user_input.split(prefix, 1)[-1].strip().strip('"\'')
                                if cmd:
                                    return self.tool_registry.execute_tool_call("bash", {"command": cmd})

                    elif tool_name == "read":
                        for prefix in ["读取文件", "查看文件", "打开文件", "读取", "查看", "打开"]:
                            if prefix in user_input:
                                filepath = user_input.split(prefix, 1)[-1].strip().strip('"\'')
                                if filepath:
                                    return self.tool_registry.execute_tool_call("read", {"path": filepath})

                    elif tool_name == "grep":
                        for prefix in ["搜索", "查找"]:
                            if prefix in user_input:
                                pattern = user_input.split(prefix, 1)[-1].strip().strip('"\'')
                                if pattern:
                                    # 检查是否有文件过滤 "in *.py"
                                    if " in " in pattern:
                                        parts = pattern.split(" in ", 1)
                                        pattern_text = parts[0].strip()
                                        file_glob = parts[1].strip()
                                        return self.tool_registry.execute_tool_call(
                                            "grep", {"pattern": pattern_text, "file_glob": file_glob}
                                        )
                                    return self.tool_registry.execute_tool_call("grep", {"pattern": pattern})

                    # 通用：如果工具名明确出现
                    if tool_name in text_lower.split():
                        return None  # 让云端模型处理

        return None

    def _parse_tool_call(self, response: str) -> Optional[tuple]:
        """从模型输出中解析工具调用

        支持格式：
        - {"tool": "bash", "params": {"command": "ls"}}
        - {"tool": "read", "params": {"path": "/etc/hosts"}}
        - 【工具】bash|{"command": "ls"}
        """
        # JSON 格式
        json_match = re.search(r'\{[^{}]*"tool"\s*:\s*"[^"]+"[^{}]*\}', response)
        if json_match:
            try:
                data = json.loads(json_match.group())
                tool_name = data.get("tool", "")
                params = data.get("params", {})
                if tool_name:
                    return (tool_name, params)
            except (json.JSONDecodeError, KeyError):
                pass

        # 【工具】bash|{"command": "ls"} 格式
        marker_match = re.search(r'【工具】(\w+)\|(\{.*\})', response)
        if marker_match:
            tool_name = marker_match.group(1)
            try:
                params = json.loads(marker_match.group(2))
                return (tool_name, params)
            except json.JSONDecodeError:
                pass

        return None

    def _call_cloud_model(self, user_input: str, limbic: LimbicSystem,
                          vision_image: Optional[str] = None,
                          override_model: Optional[dict] = None) -> str:
        """调用云端模型（OpenAI 兼容 API）

        Args:
            user_input: 用户输入文本
            limbic: 边缘系统（对话历史/记忆）
            vision_image: 可选，图片 base64 数据（用于多模态理解）
            override_model: 可选，覆盖模型配置，由 AgentRouter 传入
        """
        model_config = override_model or self.get_selected_model()
        if not model_config:
            return "请先在设置中添加并启用一个云端模型。"

        api_key = model_config.get("api_key", "")
        if not api_key:
            return f"模型 {model_config.get('name', '')} 未配置 API Key，请在设置中填写。"

        api_base = model_config.get("api_base", "").rstrip("/")
        model_name = model_config.get("model", "")
        provider = model_config.get("provider", "openai")
        is_vision = model_config.get("vision", False)

        # 如果有图片但没有 vision 能力 → 自动路由到 vision 模型
        if vision_image and not is_vision:
            vision_model = config.get_vision_model()
            if vision_model:
                logger.info(
                    f"  [neocortex] 当前模型不支持 vision，自动切换到 {vision_model.get('name')}"
                )
                return self._call_vision_model(
                    user_input, vision_image, limbic, vision_model
                )
            # 没有 vision 模型 → 退化为纯文本（图片描述由上游 OCR 处理）
            vision_image = None

        # 构建对话消息
        messages = [{"role": "system", "content": self._build_system_prompt()}]

        # 长期记忆上下文（仅当用户明显在询问记忆内容时才触发）
        memory_ctx = ""
        if limbic and limbic.long_term_memory:
            _memory_keywords = ["记得", "之前", "上次", "以前", "刚才", "前面", "还记得", "回忆", "我说过"]
            if any(kw in user_input.lower() for kw in _memory_keywords):
                memory_ctx = limbic.long_term_memory.recall_as_context(user_input, top_k=3)
                if memory_ctx:
                    messages.append({"role": "system", "content": memory_ctx})

        # 对话历史
        if limbic:
            context = limbic.get_conversation_context(n=10)
            for turn in context:
                messages.append({"role": "user", "content": turn["user"]})
                if turn.get("assistant"):
                    messages.append({"role": "assistant", "content": turn["assistant"]})

        # 当前用户输入（含图片）
        if vision_image and is_vision:
            # 多模态消息格式
            user_msg = {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_input},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{vision_image}"
                        }
                    }
                ]
            }
            messages.append(user_msg)
        else:
            messages.append({"role": "user", "content": user_input})

        try:
            if provider == "anthropic":
                return self._call_anthropic(api_key, model_name, messages)
            else:
                return self._call_openai_compat(api_base, api_key, model_name, messages, model_config)
        except Exception as e:
            logger.warning(f"  [neocortex] 云端模型调用失败: {e}")
            return f"调用模型失败：{str(e)}"

    def _call_vision_model(self, user_input: str, vision_image: str,
                           limbic: LimbicSystem,
                           vision_model: dict) -> str:
        """调用 vision 模型进行图片理解

        当当前对话模型不支持 vision 时自动路由到此方法。
        使用 vision 模型的 API Key 和配置，独立调用。
        """
        api_key = vision_model.get("api_key", "")
        if not api_key:
            vision_name = vision_model.get("name", "")
            return (
                f"⚠️ 图片理解需要 {vision_name} 模型，"
                f"但该模型未配置 API Key。\n"
                f"💡 请在设置中为 {vision_name} 填写 API Key，"
                f"或在当前对话模型设置中开启图片理解。"
            )

        api_base = vision_model.get("api_base", "").rstrip("/")
        model_name = vision_model.get("model", "")
        provider = vision_model.get("provider", "openai")

        # 构建消息（简短 system prompt + 用户问题 + 图片）
        messages = [
            {"role": "system", "content": "你是一个图片理解助手。请根据用户提供的图片和问题，给出详细准确的回答。"}
        ]
        if limbic:
            context = limbic.get_conversation_context(n=5)
            for turn in context:
                messages.append({"role": "user", "content": turn["user"]})
                if turn.get("assistant"):
                    messages.append({"role": "assistant", "content": turn["assistant"]})

        user_msg = {
            "role": "user",
            "content": [
                {"type": "text", "text": user_input},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/png;base64,{vision_image}"
                    }
                }
            ]
        }
        messages.append(user_msg)

        logger.info(f"  [neocortex] 调用 vision 模型: {vision_model.get('name')}")

        try:
            if provider == "anthropic":
                return self._call_anthropic(api_key, model_name, messages)
            else:
                return self._call_openai_compat(
                    api_base, api_key, model_name, messages, vision_model
                )
        except Exception as e:
            logger.warning(f"  [neocortex] vision 模型调用失败: {e}")
            return (
                f"⚠️ 图片理解请求失败: {e}\n"
                f"当前已使用 OCR 提取了图片中的文字内容，请参考上面的提取结果。"
            )

    def _call_cloud_model_with_context(self, user_input: str, limbic: LimbicSystem,
                                        tool_call_info: str) -> str:
        """在工具执行后调用云端模型，带上工具结果"""
        model_config = self.get_selected_model()
        if not model_config:
            # 没有模型时直接返回工具执行结果（去掉前缀）
            return tool_call_info.split("执行结果:\n", 1)[-1] if "执行结果:\n" in tool_call_info else tool_call_info

        api_key = model_config.get("api_key", "")
        if not api_key:
            return tool_call_info.split("执行结果:\n", 1)[-1] if "执行结果:\n" in tool_call_info else tool_call_info

        api_base = model_config.get("api_base", "").rstrip("/")
        model_name = model_config.get("model", "")
        provider = model_config.get("provider", "openai")

        messages = [{"role": "system", "content": self._build_system_prompt() +
                     "\n\n你刚才请求了一个工具，以下是执行结果。请基于此回复用户。"}]
        messages.append({"role": "user", "content": user_input})
        messages.append({"role": "assistant", "content": f"我需要调用工具来回答这个问题。"})
        messages.append({"role": "user", "content": f"工具执行结果：\n{tool_call_info}\n\n请基于以上结果回复我。"})

        try:
            if provider == "anthropic":
                return self._call_anthropic(api_key, model_name, messages)
            else:
                return self._call_openai_compat(api_base, api_key, model_name, messages, model_config)
        except Exception as e:
            return f"{tool_call_info}\n\n(模型调用失败: {e})"

    def _build_system_prompt(self) -> str:
        """构建系统提示词，包含用户画像 + SOUL 设定 + 工具描述 + 技能包描述"""
        # 根据用户画像动态调整
        profile = config.load_user_profile()
        prompt = config.get_system_prompt(profile.get("identity", ""))

        # 从项目根目录 SOUL.md 加载 AI 自我认知
        soul_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "SOUL.md")
        if os.path.exists(soul_path):
            try:
                with open(soul_path, "r", encoding="utf-8") as f:
                    soul = f.read().strip()
                if soul:
                    prompt += f"\n\n## 你的身份设定\n{soul}"
            except Exception:
                pass

        # 从项目根目录 USER.md 加载用户信息
        user_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "USER.md")
        if os.path.exists(user_path):
            try:
                with open(user_path, "r", encoding="utf-8") as f:
                    user_info = f.read().strip()
                if user_info:
                    prompt += f"\n\n## 用户信息\n{user_info}"
            except Exception:
                pass

        # 追加工具描述
        tools_prompt = self.tool_registry.get_tools_prompt()
        if tools_prompt:
            prompt += tools_prompt
        # 追加技能包描述
        skills_prompt = self.skill_executor.get_skills_prompt()
        if skills_prompt:
            prompt += skills_prompt
        return prompt

    def _call_openai_compat(self, api_base: str, api_key: str, model: str,
                            messages: list, model_config: dict) -> str:
        url = f"{api_base}/chat/completions"
        max_tokens = model_config.get("max_tokens", 4096)

        body = json.dumps({
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.7,
            "stream": False,
        }).encode("utf-8")

        from urllib import request as urllib_request
        from urllib.error import URLError

        req = urllib_request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )

        try:
            resp = urllib_request.urlopen(req, timeout=60)
            result = json.loads(resp.read().decode("utf-8"))
            return result["choices"][0]["message"]["content"].strip()
        except URLError as e:
            raise Exception(f"网络错误: {e.reason}")
        except (KeyError, json.JSONDecodeError) as e:
            raise Exception(f"响应解析失败: {e}")

    def _call_anthropic(self, api_key: str, model: str, messages: list) -> str:
        url = "https://api.anthropic.com/v1/messages"

        system = ""
        filtered_messages = []
        for m in messages:
            if m["role"] == "system":
                system = m["content"]
            else:
                filtered_messages.append({"role": m["role"], "content": m["content"]})

        body = json.dumps({
            "model": model,
            "system": system,
            "messages": filtered_messages,
            "max_tokens": 4096,
        }).encode("utf-8")

        from urllib import request as urllib_request
        from urllib.error import URLError

        req = urllib_request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )

        try:
            resp = urllib_request.urlopen(req, timeout=60)
            result = json.loads(resp.read().decode("utf-8"))
            return result["content"][0]["text"].strip()
        except URLError as e:
            raise Exception(f"网络错误: {e.reason}")
        except (KeyError, json.JSONDecodeError) as e:
            raise Exception(f"响应解析失败: {e}")

    def handle_user_feedback(self, user_input: str, response: str):
        """处理用户反馈 — 静默模式，不再问\"要我记住吗\"

        用户的\"记住\"相关词汇不再触发显式保存，
        改为走 feedback_correct（用户说不对时降权）
        """
        input_lower = user_input.lower()
        reject_words = ["不用了", "不用", "不需要", "不要", "no", "不了"]

        for word in reject_words:
            if word in input_lower:
                self.exp_capturer.reset_session()
                return None

        return None

    def cleanup(self):
        logger.info("  [neocortex] 资源已清理")
