# experience_incubator.py
"""经验包孵化器

职责：
  1. 草稿状态经验包的管理
  2. 固化条件检测：草稿被执行3次无修正 → 自动转正active
  3. 草稿参与评分（但权重低于正式经验）
"""

import time
import json
import logging
from typing import Optional, Dict, Any
from pathlib import Path

from chaos_engine.experience_manager import ExperienceManager

logger = logging.getLogger("CHAOS.experience_incubator")

DRAFT_PROMOTION_THRESHOLD = 3  # 草稿执行3次无修正→转正


class ExperienceIncubator:
    """经验包孵化器"""

    def __init__(self, exp_manager: ExperienceManager = None):
        self.exp_manager = exp_manager or ExperienceManager()

    def create_draft(self, trigger: str, action: str, params: dict = None,
                     context_tags: list = None, source: str = "auto_detect",
                     notes: str = "", confidence: float = 0.5) -> dict:
        """创建草稿经验包（默认confidence 0.5）"""
        exp = self.exp_manager.create(
            trigger=trigger,
            action=action,
            params=params or {},
            context_tags=context_tags or [],
            source=source,
            status="draft",
            confidence=confidence,
            notes=notes,
        )
        logger.info(f"  [incubator] 创建草稿: trigger='{trigger}' id={exp['exp_id'][:8]}...")
        return exp

    def record_draft_use(self, exp_id: str) -> Optional[dict]:
        """记录草稿的一次使用"""
        exp = self.exp_manager.get(exp_id)
        if exp is None:
            return None
        if exp.get("status") != "draft":
            return None

        now = time.time()
        use_count = exp.get("use_count", 0) + 1

        updates = {
            "use_count": use_count,
            "last_used_at": now,
            "confidence": round(min(0.95, exp.get("confidence", 0.5) + 0.05), 4),
        }

        updated = self.exp_manager.update(exp_id, updates)

        # 检查固化条件：使用3次→自动转正
        if use_count >= DRAFT_PROMOTION_THRESHOLD:
            self.promote_to_active(exp_id)
            logger.info(f"  [incubator] 草稿固化转正: {exp_id[:8]}... (已使用{use_count}次)")
        else:
            logger.info(f"  [incubator] 草稿使用记录: {exp_id[:8]}... ({use_count}/{DRAFT_PROMOTION_THRESHOLD})")

        return updated

    def promote_to_active(self, exp_id: str) -> Optional[dict]:
        """将草稿转正为正式经验包"""
        exp = self.exp_manager.get(exp_id)
        if exp is None:
            return None

        # confidence提升到正式级别
        old_conf = exp.get("confidence", 0.5)
        new_conf = round(max(old_conf, 0.7), 4)

        self.exp_manager.update(exp_id, {
            "confidence": new_conf,
            "source": "incubated",
        })
        moved = self.exp_manager.move_to(exp_id, "active")
        logger.info(f"  [incubator] 草稿转正: {exp_id[:8]}... confidence {old_conf}→{new_conf}")
        return moved

    def demote_to_draft(self, exp_id: str) -> Optional[dict]:
        """将正式经验包降级为草稿（用户发现记错了时用）"""
        exp = self.exp_manager.get(exp_id)
        if exp is None:
            return None

        old_conf = exp.get("confidence", 0.5)
        new_conf = round(max(0.1, old_conf - 0.3), 4)

        self.exp_manager.update(exp_id, {
            "confidence": new_conf,
            "source": "user_demoted",
        })
        moved = self.exp_manager.move_to(exp_id, "draft")
        logger.info(f"  [incubator] 正式降级为草稿: {exp_id[:8]}... confidence {old_conf}→{new_conf}")
        return moved

    def correct_draft(self, exp_id: str, new_trigger: str = None,
                      new_action: str = None, new_params: dict = None) -> Optional[dict]:
        """修正草稿（用于用户反馈后调整）"""
        exp = self.exp_manager.get(exp_id)
        if exp is None:
            return None

        updates = {}

        # 修正后重置使用计数
        updates["use_count"] = 0
        updates["confidence"] = round(max(0.3, exp.get("confidence", 0.5) - 0.1), 4)

        if new_trigger:
            updates["trigger"] = new_trigger
        if new_action:
            updates["action"] = new_action
        if new_params:
            existing_params = exp.get("params", {})
            existing_params.update(new_params)
            updates["params"] = existing_params

        updated = self.exp_manager.update(exp_id, updates)
        logger.info(f"  [incubator] 修正草稿: {exp_id[:8]}... ")
        return updated

    def get_drafts(self) -> list:
        """获取所有草稿"""
        return [e for e in self.exp_manager.list_all() if e.get("status") == "draft"]
