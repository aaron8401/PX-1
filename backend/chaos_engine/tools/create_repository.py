"""文件系统工具 — 在 workspace 下创建项目目录"""

import os
import json
import logging
from typing import Dict, Any
from pathlib import Path

from chaos_engine.tools.base import BaseTool, ToolResult

logger = logging.getLogger("tools.create_repo")

WORKSPACE_DIR = None


def init_workspace(workspace_path: str):
    global WORKSPACE_DIR
    WORKSPACE_DIR = workspace_path
    os.makedirs(workspace_path, exist_ok=True)


class CreateRepositoryTool(BaseTool):
    """在 workspace 下创建项目目录"""

    name = "create_repository"
    description = """在 workspace 目录下创建一个新的项目文件夹，并生成 README.md。

当用户要求"新建项目"、"创建项目"、"开一个新项目"时调用此工具。

params:
- name: 项目名称（必填，英文或中文均可）
- description: 项目描述（可选）"""

    parameters = {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "项目名称"
            },
            "description": {
                "type": "string",
                "description": "项目描述（可选）"
            }
        },
        "required": ["name"]
    }

    def execute(self, params: Dict[str, Any]) -> ToolResult:
        name = params.get("name", "").strip()
        if not name:
            return ToolResult.fail("项目名称不能为空")

        desc = params.get("description", "")

        if not WORKSPACE_DIR:
            return ToolResult.fail("工作空间未初始化")

        project_dir = os.path.join(WORKSPACE_DIR, name)
        if os.path.exists(project_dir):
            return ToolResult.fail(f"项目目录已存在: {name}")

        try:
            os.makedirs(project_dir, exist_ok=True)

            readme_content = f"# {name}\n\n{desc}\n\n由 PX-1 自动创建。\n"
            readme_path = os.path.join(project_dir, "README.md")
            with open(readme_path, "w", encoding="utf-8") as f:
                f.write(readme_content)

            return ToolResult.ok(f"项目「{name}」已创建在 workspace/{name}/ 目录下。")
        except Exception as e:
            return ToolResult.fail(f"创建项目失败: {e}")
