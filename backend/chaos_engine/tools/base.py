"""
Tool 系统基类 — 借鉴 Claude Code 的 Tool 架构

所有工具继承 BaseTool，实现 execute() 方法。
工具通过 JSON Schema 定义输入输出。
"""
import json
import logging
from typing import Dict, Any, Optional, List, Callable

logger = logging.getLogger("CHAOS.tools")


class ToolResult:
    """工具执行结果"""

    def __init__(self, success: bool, output: str = "", error: str = ""):
        self.success = success
        self.output = output
        self.error = error

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "output": self.output,
            "error": self.error,
        }

    def to_text(self) -> str:
        if self.success:
            return self.output
        return f"[错误] {self.error}"

    @classmethod
    def ok(cls, output: str) -> "ToolResult":
        return cls(success=True, output=output)

    @classmethod
    def fail(cls, error: str) -> "ToolResult":
        return cls(success=False, error=error)


class BaseTool:
    """工具基类

    每个工具需要：
    - name: 工具名称（唯一标识）
    - description: 工具描述（给 LLM 看）
    - parameters: JSON Schema 格式的参数定义
    - execute(): 执行逻辑
    """

    name: str = ""
    description: str = ""
    parameters: dict = {}

    def __init__(self):
        if not self.name:
            self.name = self.__class__.__name__.lower()

    def execute(self, params: Dict[str, Any]) -> ToolResult:
        """执行工具（子类必须实现）"""
        raise NotImplementedError(f"{self.name}.execute() 未实现")

    def to_openai_tool(self) -> dict:
        """转换为 OpenAI 工具格式（供 LLM 调用）"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            }
        }

    def to_mcp_tool(self) -> dict:
        """转换为 MCP 工具格式"""
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.parameters,
        }

    def validate_params(self, params: Dict[str, Any]) -> List[str]:
        """验证参数（根据 JSON Schema 中的 required）"""
        errors = []
        required = self.parameters.get("required", [])
        properties = self.parameters.get("properties", {})
        for key in required:
            if key not in params or params[key] is None:
                errors.append(f"缺少必填参数: {key}")
        for key, value in params.items():
            if key in properties:
                prop_type = properties[key].get("type", "")
                if prop_type == "string" and not isinstance(value, str):
                    errors.append(f"参数 {key} 应为 string，实际为 {type(value).__name__}")
                elif prop_type == "integer" and not isinstance(value, int):
                    errors.append(f"参数 {key} 应为 integer，实际为 {type(value).__name__}")
                elif prop_type == "array" and not isinstance(value, list):
                    errors.append(f"参数 {key} 应为 array，实际为 {type(value).__name__}")
        return errors


class ToolRegistry:
    """工具注册中心

    管理所有可用工具的注册、查找和调用。
    融合了来自原生工具和 MCP 服务器的工具。
    """

    def __init__(self):
        self._tools: Dict[str, BaseTool] = {}
        self._mcp_tools: Dict[str, List[Dict[str, Any]]] = {}

    def register(self, tool: BaseTool):
        """注册内置工具"""
        self._tools[tool.name] = tool
        logger.info(f"  [tools] 注册工具: {tool.name} - {tool.description}")

    def register_mcp_tools(self, skill_id: str, tools: List[dict]):
        """注册 MCP 服务器提供的工具"""
        self._mcp_tools[skill_id] = tools
        logger.info(f"  [tools] MCP 工具注册: {skill_id} -> {len(tools)} 个")

    def unregister_mcp_tools(self, skill_id: str):
        """卸载 MCP 工具"""
        self._mcp_tools.pop(skill_id, None)

    def get_tool(self, name: str) -> Optional[BaseTool]:
        """按名称获取内置工具"""
        return self._tools.get(name)

    def get_all_tools(self) -> List[dict]:
        """获取所有工具的 OpenAI 格式描述"""
        result = []
        for tool in self._tools.values():
            result.append(tool.to_openai_tool())
        for sid, tools in self._mcp_tools.items():
            for t in tools:
                tc = dict(t)
                tc["_mcp_skill_id"] = sid
                result.append(tc)
        return result

    def get_tools_prompt(self) -> str:
        """生成工具描述文本（注入系统提示）"""
        if not self._tools and not self._mcp_tools:
            return ""

        lines = ["", "【可用工具】"]
        for tool in self._tools.values():
            lines.append(f"- {tool.name}: {tool.description}")

        for sid, tools in self._mcp_tools.items():
            for t in tools:
                name = t.get("name", "?")
                desc = t.get("description", "MCP tool")
                lines.append(f"- {name} (MCP/{sid}): {desc}")

        lines.append("")
        lines.append("当需要使用工具时，以 JSON 格式输出工具调用：")
        lines.append('  {"tool": "工具名", "params": {参数}}')
        lines.append("系统会自动解析并执行，然后将结果返回。")
        return "\n".join(lines)

    def execute_tool_call(self, tool_name: str, params: Dict[str, Any]) -> str:
        """解析并执行工具调用"""
        if tool_name.startswith("mcp:"):
            parts = tool_name[4:].split("/", 1)
            if len(parts) != 2:
                return f"[错误] 无效的 MCP 工具格式: {tool_name}"
            skill_id, mcp_tool_name = parts
            return self._call_mcp_tool(skill_id, mcp_tool_name, params)

        tool = self._tools.get(tool_name)
        if not tool:
            return f"[错误] 未知工具: {tool_name}。可用工具: {', '.join(self._tools.keys())}"

        errors = tool.validate_params(params)
        if errors:
            return f"[错误] 参数验证失败: {'; '.join(errors)}"

        try:
            result = tool.execute(params)
            return result.to_text()
        except Exception as e:
            logger.warning(f"  [tools] 工具 {tool_name} 执行异常: {e}")
            return f"[错误] 工具执行异常: {e}"

    def _call_mcp_tool(self, skill_id: str, tool_name: str, params: dict) -> str:
        """调用 MCP 服务器上的工具"""
        try:
            import chaos_engine.skill_loader as sl
            if sl._global_loader:
                mcp_mgr = sl._global_loader.mcp_manager
                server = mcp_mgr.get_server(skill_id)
                if not server:
                    return f"[错误] MCP 服务器 {skill_id} 未运行"
                result = server.call_tool(tool_name, params)
                if result is None:
                    return f"[错误] MCP 工具 {tool_name} 无响应"
                if isinstance(result, dict):
                    if "error" in result:
                        return f"[错误] MCP: {result['error']}"
                    if "result" in result:
                        content = result["result"].get("content", [])
                        if isinstance(content, list):
                            texts = []
                            for c in content:
                                if isinstance(c, dict):
                                    texts.append(c.get("text", json.dumps(c, ensure_ascii=False)))
                                else:
                                    texts.append(str(c))
                            return "\n".join(texts)
                        return json.dumps(result["result"], ensure_ascii=False)
                return str(result)
            return "[错误] MCP 管理器未初始化"
        except Exception as e:
            return f"[错误] MCP 调用异常: {e}"

    def count(self) -> dict:
        return {
            "builtin": len(self._tools),
            "mcp": sum(len(t) for t in self._mcp_tools.values()),
        }
