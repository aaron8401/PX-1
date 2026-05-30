"""
BashTool — Shell 命令执行

借鉴 Claude Code 的 BashTool，支持命令执行和超时控制。
"""
import shlex
import subprocess
import logging
from typing import Dict, Any, Optional

from chaos_engine.tools.base import BaseTool, ToolResult

logger = logging.getLogger("CHAOS.tools.bash")


class BashTool(BaseTool):
    """Shell 命令执行工具"""

    name = "bash"
    description = "执行 shell 命令并返回输出。支持任意 Unix 命令。超时默认 30 秒。"

    parameters = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "要执行的 shell 命令",
            },
            "timeout": {
                "type": "integer",
                "description": "超时时间（秒），默认 30",
                "default": 30,
            },
            "workdir": {
                "type": "string",
                "description": "工作目录（默认当前目录）",
                "default": "",
            },
        },
        "required": ["command"],
    }

    def __init__(self, allowed_commands: Optional[list] = None):
        super().__init__()
        self.allowed_commands = allowed_commands  # None = 允许所有

    def execute(self, params: Dict[str, Any]) -> ToolResult:
        command = params.get("command", "").strip()
        timeout = params.get("timeout", 30)
        workdir = params.get("workdir", "")

        if not command:
            return ToolResult.fail("命令不能为空")

        # 安全检查：阻止危险命令
        danger_keywords = [
            "rm -rf /", "mkfs.", "dd if=/dev/zero",
            ":(){ :|:& };:", "chmod 777 /",
        ]
        for dk in danger_keywords:
            if dk in command:
                return ToolResult.fail(f"危险命令被阻止: {command[:50]}...")

        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=workdir if workdir else None,
            )

            output_parts = []
            if result.stdout.strip():
                output_parts.append(result.stdout.strip())
            if result.stderr.strip():
                output_parts.append(f"[stderr]\n{result.stderr.strip()}")

            output = "\n".join(output_parts) if output_parts else "(无输出)"
            exit_code = result.returncode

            # 限制输出长度
            max_output = 10000
            if len(output) > max_output:
                output = output[:max_output] + f"\n... (输出截断，共 {len(output)} 字符)"

            output = f"退出码: {exit_code}\n{output}"
            return ToolResult.ok(output)

        except subprocess.TimeoutExpired:
            return ToolResult.fail(f"命令执行超时（{timeout}秒）: {command[:80]}")
        except FileNotFoundError:
            return ToolResult.fail(f"命令未找到，请检查是否已安装")
        except PermissionError:
            return ToolResult.fail(f"权限不足")
        except Exception as e:
            return ToolResult.fail(f"执行异常: {e}")
