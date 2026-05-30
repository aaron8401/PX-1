# experience_manager.py
"""经验包管理器

职责：
  1. CRUD 操作（创建、读取、更新、删除 .exp 文件）
  2. 评分制竞争（经验包 ×0.8 vs 技能包 ×1.0）
  3. 加载时自动老化
  4. 根据用户输入匹配经验包

.exp 文件格式：
  {
    "exp_id": "uuid-string",
    "trigger": "用户说的触发内容",
    "action": "AI应该执行的操作描述",
    "params": {"key": "value"},
    "context_tags": ["标签1", "标签2"],
    "confidence": 0.8,
    "use_count": 5,
    "reject_count": 0,
    "source": "user_taught|auto_detect",
    "status": "active|draft|rejected",
    "created_at": 1234567890.0,
    "last_used_at": 1234567890.0,
    "last_rejected_at": null,
    "last_aged_at": 1234567890.0,
    "notes": "用户教的",
    "tags": ["经验", "重要"],
    "cuisine": "zh-CN"
  }

评分规则：
  - 经验包匹配分数 = confidence × 0.8
  - 技能包匹配分数 = priority × 1.0（由外部传入）
  - 同级内取最高分
"""

import os
import json
import time
import uuid
import logging
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple

from chaos_engine.experience_aging import ExperienceAging

logger = logging.getLogger("CHAOS.experience_manager")

# 经验包 vs 技能包 权重
EXPERIENCE_WEIGHT = 0.8
SKILL_WEIGHT = 1.0


class ExperienceManager:
    """经验包管理器"""

    def __init__(self, experiences_dir: str = None):
        if experiences_dir is None:
            from chaos_engine import config as chaos_config
            self.base_dir = Path(chaos_config.get_experiences_dir())
        else:
            self.base_dir = Path(experiences_dir)

        self.active_dir = self.base_dir / "active"
        self.drafts_dir = self.base_dir / "drafts"
        self.rejected_dir = self.base_dir / "rejected"

        self.aging = ExperienceAging(str(self.base_dir))
        self._cache: Dict[str, dict] = {}  # exp_id -> exp

    # ---------- 初始化 ----------

    def initialize(self):
        """初始化：创建目录 + 加载老化"""
        for d in [self.active_dir, self.drafts_dir, self.rejected_dir]:
            d.mkdir(parents=True, exist_ok=True)

        # 执行加载时老化
        eliminated, aged = self.aging.age_all()
        logger.info(f"  [experience_mgr] 初始化完成: {aged} 个老化, {eliminated} 个淘汰")
        self._rebuild_cache()
        return True

    def _rebuild_cache(self):
        """重建缓存（从文件系统读取所有经验包）"""
        self._cache = {}
        for directory in [self.active_dir, self.drafts_dir]:
            if not directory.exists():
                continue
            for exp_file in directory.iterdir():
                if exp_file.suffix != ".exp":
                    continue
                try:
                    exp = json.loads(exp_file.read_text(encoding="utf-8"))
                    exp_id = exp.get("exp_id", exp_file.stem)
                    exp["_file_path"] = str(exp_file)
                    self._cache[exp_id] = exp
                except (json.JSONDecodeError, OSError):
                    continue

    # ---------- CRUD ----------

    def create(self, trigger: str, action: str, params: dict = None,
               context_tags: list = None, source: str = "user_taught",
               status: str = "active", notes: str = "",
               confidence: float = 0.8) -> dict:
        """创建新的经验包"""
        now = time.time()
        exp_id = str(uuid.uuid4())
        exp = {
            "exp_id": exp_id,
            "trigger": trigger,
            "action": action,
            "params": params or {},
            "context_tags": context_tags or [],
            "confidence": round(confidence, 4),
            "use_count": 0,
            "reject_count": 0,
            "source": source,
            "status": status,
            "created_at": now,
            "last_used_at": now,
            "last_rejected_at": None,
            "last_aged_at": now,
            "notes": notes,
            "tags": [],
            "cuisine": "zh-CN",
        }

        if status == "draft":
            target_dir = self.drafts_dir
        elif status == "rejected":
            target_dir = self.rejected_dir
        else:
            target_dir = self.active_dir

        file_path = target_dir / f"{exp_id}.exp"
        file_path.write_text(json.dumps(exp, ensure_ascii=False, indent=2), encoding="utf-8")
        exp["_file_path"] = str(file_path)
        self._cache[exp_id] = exp
        logger.info(f"  [experience_mgr] 创建: {exp_id[:8]}... trigger='{trigger}' status={status}")
        return exp

    def get(self, exp_id: str) -> Optional[dict]:
        """获取单个经验包"""
        return self._cache.get(exp_id)

    def update(self, exp_id: str, updates: dict) -> Optional[dict]:
        """更新经验包字段"""
        exp = self._cache.get(exp_id)
        if exp is None:
            return None

        exp = dict(exp)  # 拷贝
        exp.update(updates)
        exp["last_aged_at"] = time.time()

        file_path = exp.get("_file_path")
        if file_path and os.path.exists(file_path):
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(exp, f, ensure_ascii=False, indent=2)
        self._cache[exp_id] = exp
        return exp

    def delete(self, exp_id: str) -> bool:
        """删除经验包"""
        exp = self._cache.get(exp_id)
        if exp is None:
            return False

        file_path = exp.get("_file_path")
        if file_path and os.path.exists(file_path):
            os.unlink(file_path)

        self._cache.pop(exp_id, None)
        logger.info(f"  [experience_mgr] 删除: {exp_id[:8]}...")
        return True

    def move_to(self, exp_id: str, target_status: str) -> Optional[dict]:
        """移动经验包到指定状态目录"""
        exp = self._cache.get(exp_id)
        if exp is None:
            return None

        source_path = exp.get("_file_path")
        if source_path and os.path.exists(source_path):
            os.unlink(source_path)

        if target_status == "active":
            target_dir = self.active_dir
        elif target_status == "draft":
            target_dir = self.drafts_dir
        elif target_status == "rejected":
            target_dir = self.rejected_dir
        else:
            target_dir = self.active_dir

        exp["status"] = target_status
        new_path = target_dir / f"{exp_id}.exp"
        with open(new_path, "w", encoding="utf-8") as f:
            json.dump(exp, f, ensure_ascii=False, indent=2)
        exp["_file_path"] = str(new_path)
        self._cache[exp_id] = exp
        logger.info(f"  [experience_mgr] 移动到 {target_status}: {exp_id[:8]}...")
        return exp

    # ---------- 匹配与评分 ----------

    def match_experience(self, user_input: str) -> Optional[dict]:
        """根据用户输入匹配经验包，返回最高分者"""
        input_lower = user_input.lower()

        best_exp = None
        best_score = 0.0

        for exp_id, exp in self._cache.items():
            if exp.get("status") not in ("active", "draft"):
                continue

            # 冷却期检查
            if self.aging.is_in_cooldown(exp):
                continue

            trigger = exp.get("trigger", "").lower()
            if trigger and trigger in input_lower:
                # 匹配成功，计算评分
                score = exp.get("confidence", 0.5) * EXPERIENCE_WEIGHT
                if score > best_score:
                    best_score = score
                    best_exp = exp

        if best_exp:
            logger.info(f"  [experience_mgr] 匹配经验包: {best_exp['exp_id'][:8]}... score={best_score:.3f}")
            return best_exp
        return None

    def get_best_choice(self, user_input: str,
                        skill_score: float = None) -> Tuple[str, Optional[dict]]:
        """评分竞争：返回 ('experience'|'skill'|'none', 匹配到的经验包或None)

        skill_score: 技能包匹配到的分数（由外部skill_executor提供）
        返回决定：经验包 ×0.8  vs  技能包 ×1.0
        """
        exp = self.match_experience(user_input)
        exp_score = 0.0
        if exp:
            exp_score = exp.get("confidence", 0.5) * EXPERIENCE_WEIGHT

        skill_score = skill_score or 0.0
        actual_skill_score = skill_score * SKILL_WEIGHT

        if exp_score > actual_skill_score and exp_score > 0:
            return ("experience", exp)
        elif actual_skill_score > exp_score and actual_skill_score > 0:
            return ("skill", None)
        elif exp_score > 0 and exp_score == actual_skill_score:
            # 平局：经验包优先（用户教的优先级高）
            return ("experience", exp) if exp else ("skill", None)
        else:
            return ("none", None)

    # ---------- 使用/拒绝 记录 ----------

    def record_use(self, exp_id: str) -> Optional[dict]:
        """记录一次使用"""
        exp = self._cache.get(exp_id)
        if exp is None:
            return None
        now = time.time()
        return self.update(exp_id, {
            "use_count": exp.get("use_count", 0) + 1,
            "last_used_at": now,
            # 每次使用小幅度提升confidence（上限0.99）
            "confidence": round(min(0.99, exp.get("confidence", 0.5) + 0.02), 4),
        })

    def record_reject(self, exp_id: str) -> Optional[dict]:
        """记录一次拒绝"""
        exp = self._cache.get(exp_id)
        if exp is None:
            return None
        now = time.time()
        reject_count = exp.get("reject_count", 0) + 1
        updates = {
            "reject_count": reject_count,
            "last_rejected_at": now,
            # 每次拒绝降低confidence
            "confidence": round(max(0.1, exp.get("confidence", 0.5) - 0.1), 4),
        }

        # 如果被拒次数达到冷却阈值，移到 rejected 目录
        if reject_count >= 3:
            updated = self.update(exp_id, updates)
            self.move_to(exp_id, "rejected")
            return updated
        return self.update(exp_id, updates)

    # ---------- 用户反馈修正（泡咪学习皮层启发） ----------

    def feedback_correct(self, user_input: str, match_threshold: float = 0.3) -> int:
        """用户给出了否定/修正反馈时，自动降权匹配到的经验包

        检测用户输入中的否定/修正关键词，找到匹配的经验包并降权。
        如果 confidence 降到阈值以下，移入 rejected 目录。

        Args:
            user_input: 用户输入文本
            match_threshold: 自动淘汰的 confidence 阈值

        Returns:
            受影响的经验包数量
        """
        input_lower = user_input.lower().strip()

        # 否定/修正关键词
        correction_keywords = [
            "不对", "不是", "错了", "不对的", "不正确", "错误",
            "不是这样", "不是那个", "你错了", "说错了",
            "我的意思是", "我说的不是", "重来", "重新",
        ]
        has_correction = any(kw in input_lower for kw in correction_keywords)
        if not has_correction:
            return 0

        affected = 0
        # 对每个匹配 user_input 中关键词的经验包降权
        for exp_id, exp in list(self._cache.items()):
            if exp.get("status") not in ("active", "draft"):
                continue
            trigger = exp.get("trigger", "").lower()
            # 检查 user_input 中是否包含 trigger 的关键词
            trigger_keywords = trigger.split()
            match_count = sum(1 for kw in trigger_keywords if len(kw) > 2 and kw in input_lower)
            if match_count > 0:
                # 有重叠 → 可能是触发错了，降权
                old_conf = exp.get("confidence", 0.3)
                new_conf = max(0.1, old_conf - 0.15)
                updates = {
                    "confidence": round(new_conf, 4),
                    "reject_count": exp.get("reject_count", 0) + 1,
                    "last_rejected_at": time.time(),
                }
                self.update(exp_id, updates)
                affected += 1
                logger.info(f"  [experience_mgr] 反馈修正降权: {exp_id[:8]}... {old_conf:.2f} -> {new_conf:.2f}")

                # 如果降权后低于阈值，移入 rejected
                if new_conf < match_threshold:
                    self.move_to(exp_id, "rejected")
                    logger.info(f"  [experience_mgr] 自动淘汰: {exp_id[:8]}... confidence={new_conf:.2f}")

        if affected:
            logger.info(f"  [experience_mgr] 反馈修正: {affected} 个经验包受影响")

        return affected

    # ---------- 查询 ----------

    def list_all(self, include_rejected: bool = False) -> List[dict]:
        """列出所有经验包"""
        result = []
        for exp in self._cache.values():
            if not include_rejected and exp.get("status") == "rejected":
                continue
            result.append(exp)
        return result

    def count(self) -> dict:
        """统计各状态数量"""
        counts = {"active": 0, "draft": 0, "rejected": 0}
        for exp in self._cache.values():
            status = exp.get("status", "active")
            counts[status] = counts.get(status, 0) + 1
        return counts

    def get_for_prompt(self) -> str:
        """生成经验包描述，注入到系统提示中供模型理解"""
        active = [e for e in self._cache.values() if e.get("status") == "active"]
        if not active:
            return ""

        lines = ["", "【经验包】用户之前教过我的事情："]
        for exp in sorted(active, key=lambda x: x.get("confidence", 0), reverse=True)[:10]:
            trigger = exp.get("trigger", "")
            action = exp.get("action", "")
            conf = exp.get("confidence", 0)
            lines.append(f"- 当用户说\"{trigger}\"时，我应该{action}（可信度：{conf:.1f}）")
        lines.append("注意：经验包是用户教的，优先级比内置技能包更高。")
        lines.append("")
        return "\n".join(lines)
