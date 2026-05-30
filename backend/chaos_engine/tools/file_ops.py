"""
FileReadTool — 文件读取

借鉴 Claude Code 的 FileReadTool，支持行号显示和分段读取。
"""
import os
import logging
from typing import Dict, Any

from chaos_engine.tools.base import BaseTool, ToolResult

logger = logging.getLogger("CHAOS.tools.file_read")


class FileReadTool(BaseTool):
    """文件读取工具"""

    name = "read"
    description = "读取文件内容，支持指定行范围。默认显示行号。"

    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "文件路径（绝对或相对路径）",
            },
            "offset": {
                "type": "integer",
                "description": "起始行号（1-indexed），默认 1",
                "default": 1,
            },
            "limit": {
                "type": "integer",
                "description": "最多读取行数，默认 200，最大 2000",
                "default": 200,
            },
        },
        "required": ["path"],
    }

    def execute(self, params: Dict[str, Any]) -> ToolResult:
        filepath = params.get("path", "").strip()
        offset = params.get("offset", 1)
        limit = params.get("limit", 200)

        if not filepath:
            return ToolResult.fail("文件路径不能为空")

        # 路径安全检查
        filepath = os.path.expanduser(filepath)
        if not os.path.exists(filepath):
            return ToolResult.fail(f"文件不存在: {filepath}")
        if os.path.isdir(filepath):
            return ToolResult.fail(f"路径是目录，不是文件: {filepath}")

        try:
            with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
                lines = f.readlines()
        except PermissionError:
            return ToolResult.fail(f"权限不足: {filepath}")
        except Exception as e:
            return ToolResult.fail(f"读取失败: {e}")

        total = len(lines)
        if offset < 1:
            offset = 1
        if offset > total:
            return ToolResult.ok(f"文件共 {total} 行，起始行 {offset} 超出范围")

        end = min(offset + limit - 1, total)
        selected = lines[offset - 1:end]

        output = f"文件: {filepath} ({total} 行, 显示 {offset}-{end} 行)\n"
        output += "=" * 40 + "\n"
        for i, line in enumerate(selected, offset):
            output += f"{i:6d}|{line}"

        if not output.endswith("\n"):
            output += "\n"
        if end < total:
            output += f"... (还有 {total - end} 行未显示，用 offset={end + 1} 继续读取)"

        return ToolResult.ok(output)


class FileWriteTool(BaseTool):
    """文件写入工具"""

    name = "write"
    description = "写入或覆盖文件内容。会创建不存在的父目录。注意：会完全覆盖已有文件。"

    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "文件路径",
            },
            "content": {
                "type": "string",
                "description": "要写入的文件内容",
            },
        },
        "required": ["path", "content"],
    }

    def execute(self, params: Dict[str, Any]) -> ToolResult:
        filepath = params.get("path", "").strip()
        content = params.get("content", "")

        if not filepath:
            return ToolResult.fail("文件路径不能为空")

        filepath = os.path.expanduser(filepath)

        try:
            # 创建父目录
            parent = os.path.dirname(filepath)
            if parent:
                os.makedirs(parent, exist_ok=True)

            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(content)

            size = len(content.encode('utf-8'))
            lines = content.count('\n') + 1
            return ToolResult.ok(f"已写入: {filepath} ({size} bytes, {lines} 行)")

        except PermissionError:
            return ToolResult.fail(f"权限不足: {filepath}")
        except IsADirectoryError:
            return ToolResult.fail(f"路径是目录: {filepath}")
        except Exception as e:
            return ToolResult.fail(f"写入失败: {e}")


class FileEditTool(BaseTool):
    """文件编辑工具（替换模式）"""

    name = "edit"
    description = "在文件中查找并替换文本。用于修改已有文件，不会改变文件的其他部分。"

    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "文件路径",
            },
            "old_string": {
                "type": "string",
                "description": "要查找的旧文本（必须唯一匹配）",
            },
            "new_string": {
                "type": "string",
                "description": "替换后的新文本",
            },
        },
        "required": ["path", "old_string", "new_string"],
    }

    def execute(self, params: Dict[str, Any]) -> ToolResult:
        filepath = params.get("path", "").strip()
        old_str = params.get("old_string", "")
        new_str = params.get("new_string", "")

        if not filepath:
            return ToolResult.fail("文件路径不能为空")
        if not old_str:
            return ToolResult.fail("old_string 不能为空")

        filepath = os.path.expanduser(filepath)
        if not os.path.exists(filepath):
            return ToolResult.fail(f"文件不存在: {filepath}")

        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()

            count = content.count(old_str)
            if count == 0:
                return ToolResult.fail(f"未找到匹配文本: '{old_str[:50]}'")
            if count > 1:
                return ToolResult.fail(f"找到 {count} 处匹配（需唯一匹配），请提供更多上下文")

            new_content = content.replace(old_str, new_str, 1)
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(new_content)

            return ToolResult.ok(f"已替换: {filepath}")

        except PermissionError:
            return ToolResult.fail(f"权限不足: {filepath}")
        except Exception as e:
            return ToolResult.fail(f"编辑失败: {e}")


class GrepTool(BaseTool):
    """代码搜索工具（grep/ripgrep）"""

    name = "grep"
    description = "在文件中搜索文本或正则表达式模式。支持限定文件类型。"

    parameters = {
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "搜索模式（正则表达式）",
            },
            "path": {
                "type": "string",
                "description": "搜索路径（目录或文件），默认当前目录",
                "default": ".",
            },
            "file_glob": {
                "type": "string",
                "description": "文件过滤模式，如 '*.py' '*.rs' '*.svelte'",
                "default": "",
            },
            "max_results": {
                "type": "integer",
                "description": "最大结果数，默认 30",
                "default": 30,
            },
        },
        "required": ["pattern"],
    }

    def execute(self, params: Dict[str, Any]) -> ToolResult:
        pattern = params.get("pattern", "").strip()
        search_path = params.get("path", ".")
        file_glob = params.get("file_glob", "")
        max_results = params.get("max_results", 30)

        if not pattern:
            return ToolResult.fail("搜索模式不能为空")

        # 构建 rg/grep 命令
        search_path = os.path.expanduser(search_path)

        # 优先使用 ripgrep（更快）
        import subprocess
        import shutil

        has_rg = shutil.which("rg") is not None

        try:
            if has_rg:
                cmd = ["rg", "-n", "--color", "never"]
                if file_glob:
                    cmd.extend(["-g", file_glob])
                cmd.extend([pattern, search_path])
            else:
                cmd = ["grep", "-rn", "--color=never"]
                if file_glob:
                    cmd.extend(["--include", file_glob])
                cmd.extend([pattern, search_path])

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )

            output = result.stdout.strip() or "(无匹配)"
            if result.stderr.strip():
                output += f"\n[stderr]\n{result.stderr.strip()}"

            # 限制输出
            lines = output.split("\n")
            if len(lines) > max_results:
                output = "\n".join(lines[:max_results])
                output += f"\n... (结果截断，共 {len(lines)} 行)"

            return ToolResult.ok(f"搜索 '{pattern}' 在 {search_path}:\n{output}")

        except subprocess.TimeoutExpired:
            return ToolResult.fail(f"搜索超时（30秒）")
        except FileNotFoundError:
            return ToolResult.fail("未找到 grep 命令")
        except Exception as e:
            return ToolResult.fail(f"搜索异常: {e}")
