"""对话持久化模块

每轮对话追加到 JSONL 文件，按 Agent 分文件存储。
格式（每行一个 JSON）：
  {"role":"user|assistant","content":"...","agent":"boss|secretary|...","timestamp":1234567890.0}
"""

import os
import json
import time
import logging
from typing import Optional
from pathlib import Path

logger = logging.getLogger("px1.conversation")

CONVERSATIONS_DIR = None  # 由 init 时设置


def init(data_dir: str):
    global CONVERSATIONS_DIR
    CONVERSATIONS_DIR = os.path.join(data_dir, "conversations")
    os.makedirs(CONVERSATIONS_DIR, exist_ok=True)


def _get_path(agent_id: str = "boss") -> str:
    assert CONVERSATIONS_DIR, "conversations 未初始化"
    return os.path.join(CONVERSATIONS_DIR, f"{agent_id}.jsonl")


def append(role: str, content: str, agent_id: str = "boss", source: str = ""):
    """追加一条对话记录"""
    entry = {
        "role": role,
        "content": content,
        "agent": agent_id,
        "source": source or "px1",
        "timestamp": time.time(),
    }
    path = _get_path(agent_id)
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as e:
        logger.warning(f"对话持久化写入失败: {e}")


def read(agent_id: str = "boss", limit: int = 100, offset: int = 0) -> list[dict]:
    """读取对话历史，最新的在前，limit 控制条数"""
    path = _get_path(agent_id)
    if not os.path.exists(path):
        return []
    messages = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        messages.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
    except OSError:
        return []
    # 最新的在前，分页
    messages.reverse()
    return messages[offset:offset + limit]


def count(agent_id: str = "boss") -> int:
    """获取对话记录总数"""
    path = _get_path(agent_id)
    if not os.path.exists(path):
        return 0
    count = 0
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    count += 1
    except OSError:
        pass
    return count


def list_agents() -> list[str]:
    """列出有对话记录的 Agent ID"""
    if not CONVERSATIONS_DIR or not os.path.isdir(CONVERSATIONS_DIR):
        return []
    agents = []
    for f in os.listdir(CONVERSATIONS_DIR):
        if f.endswith(".jsonl"):
            agents.append(f[:-6])
    return agents


def clear(agent_id: str = "boss"):
    """清空指定 Agent 的对话记录"""
    path = _get_path(agent_id)
    if os.path.exists(path):
        try:
            os.remove(path)
            logger.info(f"已清空 {agent_id} 的对话记录")
        except OSError as e:
            logger.warning(f"清空对话记录失败: {e}")
