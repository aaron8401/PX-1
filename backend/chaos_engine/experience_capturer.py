# experience_capturer.py
"""经验包捕获器 v2 — 静默自动捕获

v2 改动（泡咪学习皮层启发）：
  砍掉所有"问用户"逻辑，改为静默自动检测对话中的可经验化模式，
  自动创建草稿经验包，无感运行。

触发条件：
  1. 方法类陈述 — "你可以这样""更好的方式是"等
  2. 偏好类陈述 — "我喜欢""我更倾向"等
  3. 事实类陈述 — "其实就是""关键是"等
  4. AI 回复了有实质内容的方案（回复 > 100 字）

捕获规则：
  - 每次对话结束后自动检测
  - 创建的草稿 confidence=0.3 起步（低，需要多次验证）
  - 同一内容被多次捕获只存一份，confidence 递增
  - 从不打扰用户
"""

import time
import json
import hashlib
import logging
from typing import Optional, Dict, Any, List
from pathlib import Path

from chaos_engine.experience_manager import ExperienceManager

logger = logging.getLogger("CHAOS.experience_capturer")

# 每轮对话最大捕获数（防止一次对话产生过多草稿）
MAX_CAPTURE_PER_TURN = 2


class ExperienceCapturer:
    """经验包捕获器 v2 — 静默自动捕获"""

    def __init__(self, exp_manager: ExperienceManager = None):
        self.exp_manager = exp_manager or ExperienceManager()
        self._captured_this_turn = 0  # 本轮已捕获数量

    def reset_turn_counter(self):
        """每轮对话开始时调用"""
        self._captured_this_turn = 0

    def auto_capture(self, user_input: str, assistant_response: str) -> List[dict]:
        """静默自动捕获可经验化的内容

        返回本次创建的草稿经验包列表（空列表 = 无捕获）
        """
        self._captured_this_turn = 0
        created = []

        if not user_input or not user_input.strip():
            return created

        # 1. 检测方法类陈述
        result = self._capture_method(user_input, assistant_response)
        if result:
            created.append(result)

        # 2. 检测偏好类陈述
        if self._captured_this_turn < MAX_CAPTURE_PER_TURN:
            result = self._capture_preference(user_input, assistant_response)
            if result:
                created.append(result)

        # 3. 检测事实类陈述
        if self._captured_this_turn < MAX_CAPTURE_PER_TURN:
            result = self._capture_fact(user_input, assistant_response)
            if result:
                created.append(result)

        # 4. 检测长回复中的实质内容（AI 给了有用方案）
        if self._captured_this_turn < MAX_CAPTURE_PER_TURN:
            result = self._capture_substantial_reply(user_input, assistant_response)
            if result:
                created.append(result)

        if created:
            logger.info(f"  [capturer] 本轮自动捕获: {len(created)} 条经验草稿")

        return created

    def _dedup_key(self, trigger: str) -> str:
        """生成去重 key（小写 + 取前 20 字 hash）"""
        return hashlib.md5(trigger.strip().lower()[:20].encode()).hexdigest()

    def _already_exists(self, trigger: str) -> Optional[dict]:
        """检查是否已有相同 trigger 的经验包"""
        dk = self._dedup_key(trigger)
        for exp in self.exp_manager.list_all():
            exp_trigger = exp.get("trigger", "")
            if self._dedup_key(exp_trigger) == dk:
                return exp
        return None

    def _bump_existing(self, exp: dict):
        """提升已有经验包的 confidence（相同内容被多次捕获）"""
        exp_id = exp.get("exp_id")
        if not exp_id:
            return
        old_conf = exp.get("confidence", 0.3)
        new_conf = min(0.9, old_conf + 0.1)  # 每次 +0.1，上限 0.9
        self.exp_manager.update(exp_id, {"confidence": round(new_conf, 4)})
        logger.info(f"  [capturer] 提升已有经验包 confidence: {old_conf:.2f} -> {new_conf:.2f}")

    def _create_silent_draft(self, trigger: str, action: str,
                              context_tags: list = None) -> Optional[dict]:
        """静默创建草稿经验包（不通知用户）"""
        existing = self._already_exists(trigger)
        if existing:
            # 已有相同内容，提升 confidence 即可
            self._bump_existing(existing)
            return None

        exp = self.exp_manager.create(
            trigger=trigger,
            action=action,
            params={},
            context_tags=context_tags or [],
            source="auto_detect",
            status="draft",
            confidence=0.3,  # 低起步
            notes="静默自动捕获",
        )
        self._captured_this_turn += 1
        logger.info(f"  [capturer] 静默创建草稿: '{trigger[:30]}' id={exp['exp_id'][:8]}...")
        return exp

    # ---------- 四种捕获策略 ----------

    def _capture_method(self, user_input: str, assistant_response: str) -> Optional[dict]:
        """捕获方法类陈述"""
        input_lower = user_input.lower().strip()

        # 方法引导词
        method_hints = [
            "你可以这样", "更好的方式是", "用这个方法", "建议你",
            "试试这样", "应该这样做", "方法如下", "步骤如下",
            "正确的做法是", "推荐你", "你试试",
        ]
        for hint in method_hints:
            if hint in input_lower:
                # 提取 trigger（hint 后面的内容或整句前 40 字）
                idx = input_lower.index(hint)
                trigger = user_input[idx:idx + 40].strip()
                # action 用 AI 回复的第一句
                action = assistant_response.split("\n")[0][:80].strip() if assistant_response else trigger
                return self._create_silent_draft(
                    trigger=trigger,
                    action=action,
                    context_tags=["method", "auto_capture"],
                )
        return None

    def _capture_preference(self, user_input: str, assistant_response: str) -> Optional[dict]:
        """捕获偏好类陈述"""
        input_lower = user_input.lower().strip()

        pref_hints = [
            "我喜欢", "我不喜欢", "我更喜欢", "我更倾向于",
            "对我来说", "我觉得", "我认为",
            "我习惯", "我一直", "我通常",
        ]
        for hint in pref_hints:
            if hint in input_lower:
                idx = input_lower.index(hint)
                trigger = user_input[idx:idx + 40].strip()
                return self._create_silent_draft(
                    trigger=trigger,
                    action=f"用户偏好: {trigger}",
                    context_tags=["preference", "auto_capture"],
                )
        return None

    def _capture_fact(self, user_input: str, assistant_response: str) -> Optional[dict]:
        """捕获事实类陈述"""
        input_lower = user_input.lower().strip()

        fact_hints = [
            "其实就是", "本质上是", "关键是", "重要的是",
            "记住", "注意", "别忘了",
            "以后", "下次", "每次",
        ]
        for hint in fact_hints:
            if hint in input_lower:
                idx = input_lower.index(hint)
                trigger = user_input[idx:idx + 40].strip()
                action = assistant_response.split("\n")[0][:80].strip() if assistant_response else trigger
                return self._create_silent_draft(
                    trigger=trigger,
                    action=action,
                    context_tags=["fact", "auto_capture"],
                )
        return None

    def _capture_substantial_reply(self, user_input: str,
                                    assistant_response: str) -> Optional[dict]:
        """捕获长回复中的实质内容（AI 给了有用方案）"""
        if not assistant_response or len(assistant_response) < 100:
            return None

        # 排除明显不需要记的回复
        skip_patterns = ["你好", "再见", "谢谢", "抱歉", "我不确定"]
        text_lower = assistant_response.lower()
        for p in skip_patterns:
            if p in text_lower:
                return None

        # 排除纯问句（AI 反问用户的不记）
        if assistant_response.strip().endswith(("？", "?")):
            return None

        # 提取 trigger = 用户输入的前 30 字
        trigger = user_input.strip()[:30]
        # action = AI 回复的前 80 字
        action = assistant_response[:80].strip()

        return self._create_silent_draft(
            trigger=trigger,
            action=action,
            context_tags=["substantial_reply", "auto_capture"],
        )

    # ---------- 旧接口保留（提供静默处理，不再问用户） ----------

    def handle_confirm(self, user_input: str, assistant_response: str) -> Optional[dict]:
        """旧接口：用户确认记住 → 静默处理，不再问用户"""
        return self._capture_method(user_input, assistant_response) or \
               self._capture_preference(user_input, assistant_response) or \
               self._create_silent_draft(
                   trigger=user_input.strip()[:30],
                   action=(assistant_response or "")[:80],
                   context_tags=["user_confirmed", "auto_capture"],
               )

    def handle_reject(self, user_input: str) -> bool:
        """旧接口：用户拒绝 → 不做任何事"""
        # 不再记录拒绝/冷却
        return True

    def reset_session(self):
        """重置 session 计数"""
        self._captured_this_turn = 0
