# long_term_memory.py
"""长期记忆模块 — 基于向量检索的事实存储

使用 chromadb 做向量存储，sentence-transformers 做嵌入。
支持持久化，重启后记忆仍在。
"""

import os
import time
import hashlib
import logging
from typing import List, Dict, Optional

logger = logging.getLogger("CHAOS.long_term_memory")


class LongTermMemory:
    """长期记忆：基于向量检索的事实存储"""

    def __init__(self, persist_dir: str = None):
        if persist_dir is None:
            persist_dir = os.path.join(os.path.dirname(__file__), "memory_store")
        self.persist_dir = persist_dir
        os.makedirs(persist_dir, exist_ok=True)

        self._collection = None
        self._embedder = None
        self._initialized = False

    def initialize(self) -> bool:
        """初始化 chromadb 和 embedding 模型"""
        try:
            import os as _os
            # 禁用 posthog 网络请求（只需要它的模块存在，不需要它发数据）
            _os.environ["POSTHOG_DISABLED"] = "1"

            import chromadb
            from chromadb.config import Settings as ChromaSettings

            # 禁用 telemetry（不加载 posthog）
            _settings = ChromaSettings(
                anonymized_telemetry=False,
                chroma_telemetry_impl="",
            )
            self._client = chromadb.PersistentClient(
                path=self.persist_dir,
                settings=_settings,
            )
            self._collection = self._client.get_or_create_collection(
                name="long_term_memory",
                metadata={"hnsw:space": "cosine"}
            )

            # embedding 模型：优先用 chromadb 内置的 ONNX 方案（无需 torch 和 sentence-transformers）
            _use_onnx = False
            try:
                from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
                test = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])
                test(["test"])
                self._embed_fn = lambda text: test([text])[0]
                _use_onnx = True
                logger.info("  [long_term_memory] 使用 ONNX embedding（chromadb 内置）")
            except Exception:
                pass

            if not _use_onnx:
                try:
                    from sentence_transformers import SentenceTransformer
                    model = SentenceTransformer('all-MiniLM-L6-v2')
                    self._embed_fn = lambda text: model.encode(text).tolist()
                    logger.info("  [long_term_memory] 使用 sentence-transformers embedding")
                except Exception:
                    pass

            self._initialized = True
            count = self._collection.count()
            logger.info(f"  [long_term_memory] 已初始化，现有 {count} 条记忆")
            return True
        except Exception as e:
            logger.warning(f"  [long_term_memory] 初始化失败: {e}")
            return False

    @property
    def is_ready(self) -> bool:
        return self._initialized

    def _generate_id(self, content: str) -> str:
        raw = f"{content}_{time.time()}"
        return hashlib.md5(raw.encode()).hexdigest()[:16]

    def _get_embedding(self, text: str) -> list:
        """获取文本的 embedding 向量"""
        if hasattr(self, '_embed_fn'):
            return self._embed_fn(text)
        # 降级：返回零向量（chromadb 仍能存储，但语义检索效果差）
        return [0.0] * 384

    def remember_fact(self, fact: str, metadata: Optional[Dict] = None) -> bool:
        """记住一个事实"""
        if not self._initialized:
            return False
        try:
            vector = self._get_embedding(fact)
            meta = metadata or {}
            if "timestamp" not in meta:
                meta["timestamp"] = time.time()
            self._collection.add(
                embeddings=[vector],
                documents=[fact],
                metadatas=[meta],
                ids=[self._generate_id(fact)]
            )
            logger.debug(f"  [long_term_memory] 记住: {fact[:40]}...")
            return True
        except Exception as e:
            logger.warning(f"  [long_term_memory] 存储失败: {e}")
            return False

    def recall_facts(self, query: str, top_k: int = 5) -> List[str]:
        """召回相关事实"""
        if not self._initialized:
            return []
        try:
            vector = self._get_embedding(query)
            results = self._collection.query(
                query_embeddings=[vector],
                n_results=min(top_k, self._collection.count() or 1),
            )
            if results and results.get('documents'):
                return results['documents'][0]
            return []
        except Exception as e:
            logger.warning(f"  [long_term_memory] 召回失败: {e}")
            return []

    def recall_as_context(self, query: str, top_k: int = 5) -> str:
        """召回事实并格式化为上下文文本"""
        facts = self.recall_facts(query, top_k)
        if not facts:
            return ""
        lines = ["[长期记忆]", ""]
        for i, fact in enumerate(facts[:5], 1):
            lines.append(f"  {i}. {fact}")
        return "\n".join(lines)

    def forget_all(self):
        """清空所有记忆"""
        if not self._initialized:
            return
        try:
            self._client.delete_collection("long_term_memory")
            self._collection = self._client.create_collection(
                name="long_term_memory",
                metadata={"hnsw:space": "cosine"}
            )
            logger.info("  [long_term_memory] 全部记忆已清空")
        except Exception as e:
            logger.warning(f"  [long_term_memory] 清空失败: {e}")

    def count(self) -> int:
        """记忆数量"""
        if not self._initialized:
            return 0
        try:
            return self._collection.count()
        except Exception:
            return 0

    def list_all(self) -> list[dict]:
        """列出所有记忆"""
        if not self._initialized:
            return []
        try:
            results = self._collection.get()
            items = []
            for i in range(len(results.get("ids", []))):
                items.append({
                    "id": results["ids"][i],
                    "content": results["documents"][i] if results.get("documents") else "",
                    "metadata": results["metadatas"][i] if results.get("metadatas") else {},
                })
            return items
        except Exception:
            return []

    def search(self, query: str, top_k: int = 10) -> list[dict]:
        """搜索记忆，返回带相关度的结果"""
        if not self._initialized:
            return []
        try:
            vector = self._get_embedding(query)
            results = self._collection.query(
                query_embeddings=[vector],
                n_results=min(top_k, max(1, self._collection.count())),
            )
            items = []
            if results and results.get("documents"):
                for i in range(len(results["documents"][0])):
                    items.append({
                        "id": results["ids"][0][i] if results.get("ids") else "",
                        "content": results["documents"][0][i],
                        "metadata": results["metadatas"][0][i] if results.get("metadatas") else {},
                        "distance": results["distances"][0][i] if results.get("distances") else 0,
                    })
            return items
        except Exception as e:
            logger.warning(f"  [long_term_memory] 搜索失败: {e}")
            return []
