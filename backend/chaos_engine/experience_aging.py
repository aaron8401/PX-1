# experience_aging.py
"""经验包老化系统

负责经验包的 confidence 衰减、遗忘、自动淘汰。

遗忘算法：
  confidence × 0.95^months，但 use_count ≥ 3 永不遗忘
阈值删除：
  confidence < 0.3 且 use_count < 3 → 自动删除
"""

import time
import math
import json
import logging
from pathlib import Path

logger = logging.getLogger("CHAOS.experience_aging")

# 配置
AGING_FACTOR = 0.95          # 每月衰减系数
CONFIDENCE_THRESHOLD = 0.3   # 低于此值且有次数限制的将被淘汰
PROTECTED_USAGE = 3          # use_count >= 3 永不遗忘
REJECT_COOLDOWN_DAYS = 30    # 被拒3次后冷却期（天）
REJECT_COOLDOWN_LIMIT = 3    # 同一skill累计被拒几次触发冷却


class ExperienceAging:
    """经验包老化引擎"""

    def __init__(self, experiences_dir: str = None):
        if experiences_dir is None:
            # 默认路径 ~/.chaos/experiences/
            self.base_dir = Path.home() / ".chaos" / "experiences"
        else:
            self.base_dir = Path(experiences_dir)

        self.active_dir = self.base_dir / "active"
        self.drafts_dir = self.base_dir / "drafts"
        self.rejected_dir = self.base_dir / "rejected"

    def age_exp(self, exp: dict) -> dict:
        """对单个经验包执行老化计算，返回更新后的 exp（不写文件）"""
        now = time.time()
        exp = dict(exp)  # 浅拷贝避免副作用

        # 计算上次使用距今的月份数
        last_used = exp.get("last_used_at", exp.get("created_at", now))
        months_since_use = max(0, (now - last_used) / (30 * 24 * 3600))

        # 保护性检查：use_count >= 3 永不遗忘
        use_count = exp.get("use_count", 0)
        if use_count >= PROTECTED_USAGE:
            # 即使受保护，confidence 也做轻微衰减（但不至于淘汰）
            exp["confidence"] = max(CONFIDENCE_THRESHOLD + 0.05, exp.get("confidence", 0.5) * (AGING_FACTOR ** months_since_use))
            exp["last_aged_at"] = now
            return exp

        # 正常衰减
        old_confidence = exp.get("confidence", 0.5)
        new_confidence = old_confidence * (AGING_FACTOR ** months_since_use)
        exp["confidence"] = round(max(0.01, new_confidence), 4)
        exp["last_aged_at"] = now
        return exp

    def should_eliminate(self, exp: dict) -> bool:
        """判断是否该淘汰（confidence < 阈值 且 使用次数不足）"""
        use_count = exp.get("use_count", 0)
        if use_count >= PROTECTED_USAGE:
            return False
        return exp.get("confidence", 0.5) < CONFIDENCE_THRESHOLD

    def is_in_cooldown(self, exp: dict) -> bool:
        """检查是否在冷却期中（被拒3次后30天冷却）"""
        reject_count = exp.get("reject_count", 0)
        if reject_count < REJECT_COOLDOWN_LIMIT:
            return False
        last_rejected = exp.get("last_rejected_at", 0)
        now = time.time()
        days_passed = (now - last_rejected) / (24 * 3600)
        if days_passed >= REJECT_COOLDOWN_DAYS:
            return False  # 冷却期已过
        return True

    def age_all(self) -> tuple:
        """对所有目录下的经验包执行老化，返回 (eliminated_count, aged_count)"""
        aged_count = 0
        eliminated_count = 0

        for directory in [self.active_dir, self.drafts_dir, self.rejected_dir]:
            if not directory.exists():
                continue
            for exp_file in directory.iterdir():
                if exp_file.suffix != ".exp":
                    continue
                try:
                    exp = json.loads(exp_file.read_text(encoding="utf-8"))
                    aged = self.age_exp(exp)

                    if self.should_eliminate(aged):
                        exp_file.unlink()
                        logger.info(f"  [aging] 淘汰: {exp_file.name} (confidence={aged['confidence']:.3f}, use_count={aged.get('use_count', 0)})")
                        eliminated_count += 1
                    else:
                        exp_file.write_text(json.dumps(aged, ensure_ascii=False, indent=2), encoding="utf-8")
                        aged_count += 1
                except (json.JSONDecodeError, OSError) as e:
                    logger.warning(f"  [aging] 跳过损坏文件 {exp_file.name}: {e}")

        logger.info(f"  [aging] 老化完成: {aged_count} 个已老化, {eliminated_count} 个已淘汰")
        return (eliminated_count, aged_count)
