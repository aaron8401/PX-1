# limbic.py
"""混沌CHAOS — 边缘系统（记忆层）

短期记忆：对话历史
长期记忆：向量检索（集成 LongTermMemory）
"""

import re
import time
import hashlib
import logging
from typing import List, Dict, Optional

logger = logging.getLogger("CHAOS.limbic")


class LimbicSystem:
    """边缘系统：记忆与偏好"""

    def __init__(self, max_turns: int = 50):
        self.conversation: List[Dict[str, str]] = []
        self.preferences: Dict[str, str] = {}
        self.max_turns = max_turns
        self.long_term_memory = None
        self._memory_inited = False
        # 重复问题跟踪（泡咪学习皮层启发）
        self._query_freq: Dict[str, dict] = {}  # query_hash -> {count, first_seen, last_seen, text}
        logger.info(f"  [limbic] 边缘系统已初始化，最大记忆轮数: {max_turns}")

    def init_long_term_memory(self) -> bool:
        """惰性初始化长期记忆"""
        if self._memory_inited:
            return self.long_term_memory is not None
        self._memory_inited = True
        try:
            from chaos_engine.long_term_memory import LongTermMemory
            self.long_term_memory = LongTermMemory()
            ok = self.long_term_memory.initialize()
            if ok:
                logger.info(f"  [limbic] 长期记忆已接入（{self.long_term_memory.count()} 条事实）")
            else:
                logger.warning("  [limbic] 长期记忆初始化失败，降级为纯短期记忆")
            return ok
        except Exception as e:
            logger.warning(f"  [limbic] 长期记忆加载失败: {e}")
            return False

    @property
    def memory_ready(self) -> bool:
        return self._memory_inited and self.long_term_memory is not None

    def add_conversation_turn(self, user_input: str, assistant_response: str):
        """记录一轮对话，同时提取事实存入长期记忆"""
        self.conversation.append({
            "user": user_input,
            "assistant": assistant_response,
            "timestamp": time.time()
        })
        # 保留最近N轮
        if len(self.conversation) > self.max_turns:
            self.conversation = self.conversation[-self.max_turns:]

        # 提取用户明确陈述的事实存入长期记忆
        if self.memory_ready:
            self._extract_and_store_facts(user_input)

        # ─── 重复问题检测（泡咪学习皮层启发） ───
        self._track_repeated_query(user_input)

    def _extract_and_store_facts(self, text: str):
        """从用户输入中提取明确的事实陈述"""
        patterns = [
            r"我叫(.+?)(?:[，。]|$)",
            r"我喜欢(.+?)(?:[，。]|$)",
            r"我不喜欢(.+?)(?:[，。]|$)",
            r"我家在(.+?)(?:[，。]|$)",
            r"我来自(.+?)(?:[，。]|$)",
            r"我的(.+?)是(.+?)(?:[，。]|$)",
            r"我住在(.+?)(?:[，。]|$)",
            r"我今年(.+?)(?:[，。岁]|$)",
            r"我做(.+?)工作",
            r"我是(.+?)(?:[，。]|$)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                fact = match.group(0).rstrip("，。")
                self.long_term_memory.remember_fact(
                    fact,
                    metadata={"source": "user_statement", "timestamp": time.time()}
                )
                logger.info(f"  [limbic] 已提取事实: {fact}")
                break  # 一次只提取一条

    def get_conversation_context(self, n: int = 5) -> List[Dict[str, str]]:
        """获取最近n轮对话"""
        return self.conversation[-n:] if self.conversation else []

    def get_enhanced_context(self, user_input: str, n: int = 5) -> Dict:
        """获取增强上下文（对话历史 + 长期记忆）"""
        conv = self.get_conversation_context(n)
        memory_text = ""
        if self.memory_ready:
            memory_text = self.long_term_memory.recall_as_context(user_input, top_k=3)
        return {
            "conversation": conv,
            "memory_context": memory_text,
        }

    def remember(self, key: str, value: str, permanent: bool = False):
        """记住一个事实（旧接口，兼容）"""
        if permanent and self.memory_ready:
            self.long_term_memory.remember_fact(f"{key}：{value}")

    def recall(self, key: str) -> Optional[str]:
        """回忆一个事实（旧接口，兼容）"""
        if self.memory_ready:
            facts = self.long_term_memory.recall_facts(key, top_k=1)
            return facts[0] if facts else None
        return None

    def clear_conversation(self):
        """清空对话历史"""
        self.conversation = []
        logger.info("  [limbic] 对话记忆已清空")

    def clear_all_memory(self):
        """清空所有记忆（对话 + 长期）"""
        self.clear_conversation()
        if self.memory_ready:
            self.long_term_memory.forget_all()
            logger.info("  [limbic] 长期记忆已清空")

    # ─── 重复问题检测（泡咪学习皮层启发） ───

    def _track_repeated_query(self, user_input: str):
        """检测重复问题，第3次触发时自动生成草稿经验包

        通过 hash 用户输入（忽略大小写和首尾空格）来判断重复，
        追踪会话生命周期内的频次。同一问题出现3次及以上时，
        自动调用 experience_incubator 创建草稿。
        """
        if not user_input or not user_input.strip():
            return

        # 归一化：去空格、小写、取前50字符作为标识
        normalized = user_input.strip().lower()[:50]
        q_hash = hashlib.md5(normalized.encode()).hexdigest()

        now = time.time()
        if q_hash in self._query_freq:
            self._query_freq[q_hash]["count"] += 1
            self._query_freq[q_hash]["last_seen"] = now

            count = self._query_freq[q_hash]["count"]
            # 第3次出现 → 自动触发草稿经验包
            if count == 3:
                text_sample = self._query_freq[q_hash]["text"][:100]
                logger.info(f"  [limbic] 重复问题检测: '{text_sample}' 出现 {count} 次，准备自动创建经验包")
                self._auto_create_draft_experience(user_input)
        else:
            self._query_freq[q_hash] = {
                "count": 1,
                "first_seen": now,
                "last_seen": now,
                "text": user_input.strip()[:100],
            }

    def _auto_create_draft_experience(self, user_input: str):
        """自动创建草稿经验包

        在引擎层面调用 experience_incubator 创建草稿。
        这里只是记录日志并触发外部创建，具体创建由调用方（neocortex）处理。
        """
        # 记录到日志，供 neocortex 在 think() 末尾消费
        logger.info(f"  [limbic] 建议创建经验包: trigger='{user_input[:50]}'")

    def get_repeated_queries(self, threshold: int = 3) -> List[str]:
        """获取达到重复阈值的用户问题列表（供 neocortex 消费）

        Args:
            threshold: 重复次数阈值，默认3次

        Returns:
            达到阈值的用户输入原文列表
        """
        results = []
        for info in self._query_freq.values():
            if info["count"] >= threshold:
                results.append(info["text"])
        return results

    def clear_query_tracker(self):
        """清空重复问题跟踪器（新会话开始时调用）"""
        self._query_freq.clear()
        logger.info("  [limbic] 重复问题跟踪器已清空")
