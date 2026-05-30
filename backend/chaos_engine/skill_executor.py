# skill_executor.py
"""技能包执行器 - v2 (支持 native + MCP 技能包)

职责：
  1. 加载所有 .pxp 技能包
  2. 根据用户输入关键词匹配技能包（返回评分）
  3. 执行技能包并返回结果
  4. 生成技能包描述文本供模型调用
  5. validate 验证

支持两种技能包类型：
  - native: Python 技能（execute 方法）
  - mcp: MCP 服务器（通过 stdin/stdout JSON-RPC 调用）
"""

import json
import logging
from typing import Dict, Any, Optional, Tuple
from chaos_engine.skill_loader import SkillLoader, SkillInfo

logger = logging.getLogger("CHAOS.skill_executor")

# 技能包优先级 → 评分映射（priority 1-10 → score 0.1-1.0）
def _priority_to_score(priority: int) -> float:
    return max(0.1, min(1.0, priority / 10.0))


class SkillExecutor:
    """技能包执行器 v2"""

    def __init__(self):
        self.loader = SkillLoader()
        self._initialized = False

    def initialize(self):
        """初始化：加载所有技能包"""
        self.loader.load_all_skills()
        self._initialized = True

    @property
    def is_ready(self) -> bool:
        return self._initialized

    def match_skill(self, user_input: str) -> Optional[SkillInfo]:
        """智能匹配技能包：完整关键词优先，降级到子词匹配"""
        if not self._initialized:
            return None
        input_lower = user_input.lower()

        # 1. 先精确匹配完整关键词
        best_match = None
        best_priority = -1

        for skill_info in self.loader.loaded_skills.values():
            for keyword in skill_info.trigger_keywords:
                if keyword.lower() in input_lower:
                    if skill_info.priority > best_priority:
                        best_match = skill_info
                        best_priority = skill_info.priority
                    break

        if best_match:
            return best_match

        # 2. 降级：关键词拆成单个字词匹配
        for skill_info in self.loader.loaded_skills.values():
            for keyword in skill_info.trigger_keywords:
                kw_lower = keyword.lower()
                if len(kw_lower) >= 2:
                    if kw_lower[:2] in input_lower or kw_lower[-2:] in input_lower:
                        if skill_info.priority > best_priority:
                            best_match = skill_info
                            best_priority = skill_info.priority
                        break

        return best_match

    def match_skill_with_score(self, user_input: str) -> Tuple[Optional[SkillInfo], float]:
        """匹配技能包并返回评分（用于经验包竞争）"""
        match = self.match_skill(user_input)
        if match is None:
            return (None, 0.0)
        score = _priority_to_score(match.priority)
        return (match, score)

    def validate(self, skill_info: SkillInfo) -> Tuple[bool, str]:
        """验证技能包是否可用

        返回 (is_valid, error_message)
        """
        if skill_info.skill_type == "mcp":
            # MCP 类型：检查 MCP 服务器是否在运行
            if not self.loader.mcp_manager.is_running(skill_info.skill_id):
                return (False, f"MCP 技能包 {skill_info.name} 服务器未运行")
            return (True, "")

        # native 类型：检查 execute 方法
        instance = self.loader.get_instance(skill_info.skill_id)
        if instance is None:
            return (False, f"技能包 {skill_info.name} 实例不可用")

        if not hasattr(instance, 'execute'):
            return (False, f"技能包 {skill_info.name} 缺少 execute 方法")

        try:
            execute_method = getattr(instance, 'execute')
            if not callable(execute_method):
                return (False, f"技能包 {skill_info.name} 的 execute 属性不可调用")
        except Exception as e:
            return (False, f"技能包 {skill_info.name} 验证异常: {e}")

        if not skill_info.trigger_keywords:
            return (False, f"技能包 {skill_info.name} 缺少触发关键词")

        return (True, "")

    def validate_all(self) -> list:
        """验证所有已加载技能包，返回不可用的列表"""
        invalid = []
        for sid, sinfo in self.loader.loaded_skills.items():
            ok, msg = self.validate(sinfo)
            if not ok:
                invalid.append({"skill_id": sid, "name": sinfo.name, "error": msg})
                logger.warning(f"  [skill_executor] 验证失败: {msg}")
        if invalid:
            logger.warning(f"  [skill_executor] {len(invalid)}/{len(self.loader.loaded_skills)} 个技能包不可用")
        else:
            logger.info(f"  [skill_executor] 全部 {len(self.loader.loaded_skills)} 个技能包验证通过")
        return invalid

    def execute_skill(self, skill_info: SkillInfo, params: Dict[str, Any]) -> str:
        """执行技能包

        支持 native 和 mcp 两种类型
        """
        if skill_info.skill_type == "mcp":
            return self._execute_mcp_skill(skill_info, params)

        # native 类型
        return self._execute_native_skill(skill_info, params)

    def _execute_native_skill(self, skill_info: SkillInfo, params: Dict[str, Any]) -> str:
        """执行原生 Python 技能包"""
        instance = self.loader.get_instance(skill_info.skill_id)
        if instance is None:
            return f"技能包 {skill_info.name} 实例不可用"

        try:
            if hasattr(instance, 'execute'):
                result = instance.execute(params)
                return str(result)
            else:
                return f"技能包 {skill_info.name} 缺少 execute 方法"
        except Exception as e:
            logger.warning(f"  [skill_executor] 执行失败 {skill_info.name}: {e}")
            return f"技能包执行失败: {str(e)}"

    def _execute_mcp_skill(self, skill_info: SkillInfo, params: Dict[str, Any]) -> str:
        """执行 MCP 技能包

        对于 MCP 类型，调用其 tools/list 获取可用工具，
        然后根据 params 中的 tool_name 调用对应的 tool
        """
        mcp = self.loader.mcp_manager.get_server(skill_info.skill_id)
        if not mcp or not mcp.is_running:
            return f"MCP 技能包 {skill_info.name} 服务器未运行"

        tool_name = params.get("tool_name", "")
        tool_args = params.get("tool_args", {})

        if not tool_name:
            # 如果没有指定工具名，列出可用工具
            tools = mcp.get_tools()
            if not tools:
                return f"MCP 技能包 {skill_info.name} 无可用工具"
            tool_list = "\n".join([
                f"  - {t.get('name')}: {t.get('description', '无描述')}"
                for t in tools[:10]
            ])
            return f"【{skill_info.name}】可用工具：\n{tool_list}"

        # 调用指定工具
        result = mcp.call_tool(tool_name, tool_args)
        if result is None:
            return f"MCP 工具 {tool_name} 调用超时或无响应"
        if isinstance(result, dict) and "error" in result:
            return f"MCP 调用错误: {result['error']}"
        if isinstance(result, dict) and "result" in result:
            content = result["result"].get("content", [])
            if isinstance(content, list):
                return "\n".join(
                    c.get("text", json.dumps(c, ensure_ascii=False))
                    for c in content if isinstance(c, dict)
                )
            return json.dumps(result["result"], ensure_ascii=False)

        return json.dumps(result, ensure_ascii=False)

    def get_skills_prompt(self) -> str:
        """生成技能包描述，注入到系统提示中供模型理解"""
        if not self._initialized or not self.loader.loaded_skills:
            return ""

        lines = ["", "【可用技能包】"]
        for skill_info in self.loader.loaded_skills.values():
            kw = "、".join(skill_info.trigger_keywords[:5])
            stype = f"[{skill_info.skill_type}]"
            lines.append(f"- {stype} {skill_info.name}：{skill_info.description}")
            if kw:
                lines.append(f"  触发词：{kw}")
            if skill_info.skill_type == "mcp" and skill_info.permissions:
                lines.append(f"  权限：{'、'.join(skill_info.permissions)}")
        lines.append("")
        lines.append("当用户的问题明显匹配某个技能包时，输出格式：")
        lines.append("【技能包】技能包名称|{\"参数名\": \"参数值\"}")
        lines.append("系统会自动解析执行。")
        return "\n".join(lines)

    def parse_skill_call(self, response: str) -> Optional[tuple]:
        """解析模型输出中的技能包调用"""
        markers = ["【技能包】", "<<<SKILL>>>"]
        for marker in markers:
            if marker not in response:
                continue
            try:
                parts = response.split(marker, 1)[1].strip()
                if "|" in parts:
                    name, params_str = parts.split("|", 1)
                    params = json.loads(params_str)
                else:
                    name = parts.split("\n")[0].strip()
                    params = {}

                # 按名称或ID查找
                name = name.strip()
                for sid, sinfo in self.loader.loaded_skills.items():
                    if sinfo.name == name or sid == name:
                        return (sinfo, params)
                return None
            except Exception:
                return None
        return None

    def notify_skills_changed(self):
        """通知技能包列表已变化（热加载用）
        get_skills_prompt 每次调用实时构建，无需缓存刷新。
        这里保留作为扩展点，后续可做：清理MCP连接、更新模型上下文等
        """
        logger.info(f"  [skill_executor] 技能包列表已变更，当前 {len(self.loader.loaded_skills)} 个")

    def list_skills(self) -> list:
        """列出所有技能包"""
        if not self._initialized:
            return []
        return self.loader.list_skills()
