# skill_loader.py
"""PXP技能包加载器 - v2 (支持 PXP v3 MCP 格式)

支持：
- 加载 .pxp 格式的技能包（native Python / MCP）
- 验证签名
- 动态导入 Python 代码
- MCP 服务器进程管理

.pxp 格式: HEADER(32字节) + ZIP数据 + SIGNATURE(64字节)
"""

import os
import sys
import json
import zipfile
import importlib.util
import tempfile
import logging
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field

logger = logging.getLogger("CHAOS.skill_loader")

# 全局加载器引用（供 tools/__init__.py 的 _get_mcp_manager 使用）
_global_loader = None


@dataclass
class SkillInfo:
    """技能包元信息"""
    skill_id: str
    name: str
    version: str = "1.0.0"
    author: str = ""
    description: str = ""
    trigger_keywords: list = field(default_factory=list)
    trigger_intents: list = field(default_factory=list)
    priority: int = 5
    entry_module: str = ""
    file_path: str = ""

    # v3 新字段
    skill_type: str = "native"  # native | mcp | experience
    mcp_config: Optional[dict] = None
    permissions: List[str] = field(default_factory=list)
    # 解包后的工作目录（MCP 类型技能包使用）
    extracted_dir: str = ""


class SkillLoader:
    """.pxp技能包加载器 v2"""

    def __init__(self, skills_dir: str = None):
        if skills_dir is None:
            skills_dir = os.path.join(os.path.dirname(__file__), "skills")
        self.skills_dir = skills_dir
        os.makedirs(skills_dir, exist_ok=True)
        self.loaded_skills: Dict[str, SkillInfo] = {}
        self._skill_instances: Dict[str, Any] = {}
        # v3: MCP 管理器（惰性导入避免循环依赖）
        self._mcp_manager = None
        # 注册全局引用
        global _global_loader
        _global_loader = self

    @property
    def mcp_manager(self):
        if self._mcp_manager is None:
            from chaos_engine.mcp_manager import MCPManager
            self._mcp_manager = MCPManager()
            self._mcp_manager.initialize()
        return self._mcp_manager

    def verify_signature(self, file_path: str) -> bool:
        """验证.pxp签名（简化版，生产环境用Ed25519完整实现）"""
        # TODO: 完整的 Ed25519 签名验证
        logger.info(f"  [skill_loader] 签名验证: {os.path.basename(file_path)}")
        return True

    def _find_payload_size(self, file_path: str) -> int:
        """查找ZIP数据结束位置（跳过HEADER）"""
        # PXP格式: HEADER(固定大小) + ZIP数据 + 签名(64字节)
        # 简化版：直接当成ZIP打开尝试
        return 0

    def load_skill(self, file_path: str, force_reload: bool = True) -> Optional[SkillInfo]:
        """加载单个.pxp技能包

        支持 native（Python 技能）和 mcp（MCP 服务器）两种类型
        force_reload: 如果为 True，先卸载同 skill_id 的旧版本再加载
        """
        if not os.path.exists(file_path):
            logger.warning(f"  [skill_loader] 文件不存在: {file_path}")
            return None

        if not self.verify_signature(file_path):
            logger.warning(f"  [skill_loader] 签名验证失败: {file_path}")
            return None

        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                with zipfile.ZipFile(file_path, 'r') as zf:
                    zf.extractall(tmpdir)

                # 读取 manifest.json
                manifest_path = os.path.join(tmpdir, "manifest.json")
                if not os.path.exists(manifest_path):
                    logger.warning(f"  [skill_loader] 缺少 manifest.json: {file_path}")
                    return None

                with open(manifest_path, 'r', encoding='utf-8') as f:
                    manifest = json.load(f)

                skill_id = manifest.get("skill_id", "")
                if not skill_id:
                    logger.warning(f"  [skill_loader] manifest 缺少 skill_id")
                    return None

                # 判断技能包类型
                skill_type = manifest.get("type", "native")

                trigger = manifest.get("trigger", {})
                trigger_rules = manifest.get("trigger_rules", [])

                # 从 trigger_rules 或 trigger 中提取关键词
                keywords = trigger.get("keywords", [])
                if not keywords:
                    for rule in trigger_rules:
                        if rule.get("type") == "keyword":
                            words = rule.get("words", [])
                            keywords.extend(words)

                skill_info = SkillInfo(
                    skill_id=skill_id,
                    name=manifest.get("name", skill_id),
                    version=manifest.get("version", "1.0.0"),
                    author=manifest.get("author", ""),
                    description=manifest.get("description", ""),
                    trigger_keywords=keywords,
                    trigger_intents=trigger.get("intents", []),
                    priority=trigger.get("priority", 5),
                    file_path=file_path,
                    # v3 字段
                    skill_type=skill_type,
                    mcp_config=manifest.get("mcp_config"),
                    permissions=manifest.get("permissions", []),
                )

                # force_reload: 先卸载旧版本（如果有的话）
                if force_reload and skill_id in self.loaded_skills:
                    logger.info(f"  [skill_loader] 热加载: 先卸载旧版本 {skill_id}")
                    self.unload_skill(skill_id)

                if skill_type == "mcp":
                    # MCP 类型：启动 MCP 服务器进程
                    ok = self._load_mcp_skill(skill_info, tmpdir)
                    if not ok:
                        logger.warning(f"  [skill_loader] MCP 启动失败: {skill_id}")
                        return None
                else:
                    # native 类型：动态导入 Python 代码
                    ok = self._load_native_skill(skill_info, tmpdir)
                    if not ok:
                        logger.warning(f"  [skill_loader] 原生技能加载失败: {skill_id}")
                        return None

                self.loaded_skills[skill_id] = skill_info
                logger.info(f"  [skill_loader] ✅ 已加载: {skill_info.name} v{skill_info.version} [{skill_type}]")
                return skill_info

        except Exception as e:
            logger.warning(f"  [skill_loader] 加载失败 {file_path}: {e}")
            return None

    def _load_native_skill(self, skill_info: SkillInfo, tmpdir: str) -> bool:
        """加载原生 Python 技能包（支持热加载：先清除 sys.modules 缓存）"""
        py_files = [f for f in os.listdir(tmpdir) if f.endswith('.py')]
        if not py_files:
            logger.warning(f"  [skill_loader] 缺少 Python 入口文件: {skill_info.skill_id}")
            return False

        # 先清除旧模块缓存（热加载关键）
        module_name = f"skill_{skill_info.skill_id}"
        if module_name in sys.modules:
            logger.info(f"  [skill_loader] 清除旧模块缓存: {module_name}")
            del sys.modules[module_name]

        # 先移除旧的 skill_instance
        if skill_info.skill_id in self._skill_instances:
            del self._skill_instances[skill_info.skill_id]
        if skill_info.skill_id in self.loaded_skills:
            del self.loaded_skills[skill_info.skill_id]

        try:
            entry_file = os.path.join(tmpdir, py_files[0])
            spec = importlib.util.spec_from_file_location(module_name, entry_file)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            if not hasattr(module, 'Skill'):
                logger.warning(f"  [skill_loader] 缺少 Skill 类: {skill_info.skill_id}")
                return False

            skill_instance = module.Skill()
            skill_info.entry_module = py_files[0][:-3]
            self._skill_instances[skill_info.skill_id] = skill_instance
            return True
        except Exception as e:
            logger.warning(f"  [skill_loader] Python 加载失败 {skill_info.skill_id}: {e}")
            return False

    def _load_mcp_skill(self, skill_info: SkillInfo, tmpdir: str) -> bool:
        """加载 MCP 类型技能包（启动 MCP 服务器进程）

        支持两种模式：
        1. mcp_config.command 存在 → 传统模式（npx 等）
        2. 无 mcp_config / 自包含 → server.py 模式
        """
        if skill_info.mcp_config and skill_info.mcp_config.get("command"):
            # 传统模式：有 command 配置，走外部命令
            return self.mcp_manager.register(skill_info.skill_id, skill_info.mcp_config)

        # 自包含模式：查找 server.py
        server_py = os.path.join(tmpdir, "server.py")
        if not os.path.exists(server_py):
            logger.warning(f"  [skill_loader] MCP 自包含模式缺少 server.py: {skill_info.skill_id}")
            return False

        # 保存解包目录，让 MCPManager 启动时知道 cwd
        skill_info.extracted_dir = tmpdir

        # 构建自包含 mcp_config
        mcp_config = {
            "command": "python3",
            "args": [server_py],
            "transport": "stdio",
            "env": {},
            "_cwd": tmpdir,  # MCPManager start() 会读取这个字段设置 cwd
        }
        skill_info.mcp_config = mcp_config
        return self.mcp_manager.register(skill_info.skill_id, mcp_config)

    def unload_skill(self, skill_id: str) -> bool:
        """卸载技能包"""
        if skill_id not in self.loaded_skills:
            return False

        skill_info = self.loaded_skills[skill_id]

        if skill_info.skill_type == "mcp":
            self.mcp_manager.unregister(skill_id)

        self.loaded_skills.pop(skill_id, None)
        self._skill_instances.pop(skill_id, None)
        logger.info(f"  [skill_loader] 已卸载: {skill_id}")
        return True

    def load_all_skills(self):
        """加载 skills 目录下所有 .pxp 文件"""
        if not os.path.exists(self.skills_dir):
            logger.info(f"  [skill_loader] skills 目录不存在: {self.skills_dir}")
            return

        count = 0
        for filename in sorted(os.listdir(self.skills_dir)):
            if filename.endswith('.pxp'):
                file_path = os.path.join(self.skills_dir, filename)
                if self.load_skill(file_path):
                    count += 1

        logger.info(f"  [skill_loader] 已加载 {count}/{len(self.loaded_skills)} 个技能包")
        for sid, sinfo in self.loaded_skills.items():
            logger.info(f"    - {sinfo.name} v{sinfo.version} [{sinfo.skill_type}]")

    def get_instance(self, skill_id: str) -> Optional[Any]:
        """获取技能包实例（仅 native 类型有 Python 实例）"""
        return self._skill_instances.get(skill_id)

    def get_skill(self, skill_id: str) -> Optional[SkillInfo]:
        """获取技能包信息"""
        return self.loaded_skills.get(skill_id)

    def list_skills(self) -> list:
        """列出所有已加载技能包"""
        return [
            {
                "skill_id": s.skill_id,
                "name": s.name,
                "version": s.version,
                "description": s.description,
                "keywords": s.trigger_keywords,
                "priority": s.priority,
                "skill_type": s.skill_type,
                "permissions": s.permissions,
            }
            for s in self.loaded_skills.values()
        ]
