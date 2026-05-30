# config.py
import os
import json

# ─── PX-1 / CHAOS 版本 ───
VERSION = "3.0.0-px1"

# ─── 数据目录（new-pangu 独立） ───
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(_BACKEND_DIR, "data")
MODELS_CONFIG_PATH = os.path.join(CONFIG_DIR, "cloud_models.json")

# ─── 默认系统提示词 ───
SYSTEM_PROMPT_BASE = """你是盘古（Pangu Nova），一个会成长的 AI 助手。

你的核心原则：独立自信、智慧克制、追求卓越。

## 回复格式要求（必须遵守）
1. 分段清晰 — 不同主题用空行分隔，不要把所有内容挤在一段
2. 使用列表 — 有多项内容时用 1. 2. 3. 或 - 列表分点展示
3. 代码块 — 代码用 ``` 包裹并标注语言（如 ```python）
4. 标题层级 — 长回复可用 ## 和 ### 组织层次
5. 换行规范 — 每个要点独立一行，不要一行写几百字
6. 结论先行 — 先给结论/答案，再展开细节
7. 简洁优先 — 能一句话说清楚就不要用三段话"""

# 不同身份对应不同的语气和侧重点提示
IDENTITY_PROMPTS = {
    "coder": "用户是做编程开发的，回复时多给代码示例，技术细节要准确，可以用专业术语。",
    "writer": "用户是做写作和内容创作的，回复时注重文笔和逻辑，多给结构和思路建议。",
    "learner": "用户主要是学习和查资料，回复要通俗易懂，多解释原理，少用专业术语。",
    "designer": "用户是做设计相关工作的，回复注重创意和视觉思维，多给灵感和方案。",
    "analyst": "用户经常处理数据和报表，回复注重数据准确性，多用表格和结构化展示。",
    "explorer": "用户在试用阶段，回复简洁友好，引导用户发现功能。",
}

USER_PROFILE_PATH = os.path.join(CONFIG_DIR, "user_profile.json")


def get_system_prompt(identity: str = "") -> str:
    """根据用户身份构建 system prompt"""
    prompt = SYSTEM_PROMPT_BASE
    identity_prompt = IDENTITY_PROMPTS.get(identity, "")
    if identity_prompt:
        prompt += f"\n\n## 用户画像\n{identity_prompt}"
    return prompt


def load_user_profile() -> dict:
    """加载用户画像"""
    if not os.path.exists(USER_PROFILE_PATH):
        return {"identity": "", "name": "", "onboarded": False}
    try:
        with open(USER_PROFILE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {"identity": "", "name": "", "onboarded": False}


def save_user_profile(profile: dict):
    """保存用户画像"""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(USER_PROFILE_PATH, "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2)

# ─── 对话历史配置 ───
MAX_CONVERSATION_TURNS = 50

# ─── 云端模型管理器 ───

DEFAULT_MODELS = [
    {
        "id": "deepseek-chat",
        "name": "DeepSeek Chat",
        "provider": "deepseek",
        "api_base": "https://api.deepseek.com/v1",
        "api_key": "",
        "model": "deepseek-chat",
        "context_window": 128000,
        "max_tokens": 8192,
        "enabled": True,
        "vision": False,
    },
]


def get_models_config_path() -> str:
    """确保配置目录存在并返回路径"""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    return MODELS_CONFIG_PATH


def load_cloud_models() -> list:
    """从 JSON 文件加载云端模型配置"""
    path = get_models_config_path()
    if not os.path.exists(path):
        return list(DEFAULT_MODELS)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return list(DEFAULT_MODELS)


def save_cloud_models(models: list):
    """保存云端模型配置到 JSON 文件"""
    path = get_models_config_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(models, f, ensure_ascii=False, indent=2)


def get_enabled_models() -> list:
    """获取已启用的模型列表"""
    return [m for m in load_cloud_models() if m.get("enabled", False)]


def get_model_by_id(model_id: str) -> dict:
    """根据 ID 获取模型配置"""
    for m in load_cloud_models():
        if m.get("id") == model_id:
            return m
    return None


def get_default_model() -> dict:
    """获取用户设置的默认模型（第一个启用的）"""
    enabled = get_enabled_models()
    if enabled:
        return enabled[0]
    return None


def get_vision_model() -> dict:
    """获取第一个已启用的支持 vision 的模型"""
    for m in get_enabled_models():
        if m.get("vision", False):
            return m
    return None


def get_experiences_dir() -> str:
    """获取经验包存储目录"""
    path = os.path.join(CONFIG_DIR, "experiences")
    os.makedirs(path, exist_ok=True)
    return path


def supports_vision(model_id: str) -> bool:
    """检查指定模型是否支持 vision"""
    m = get_model_by_id(model_id)
    return m is not None and m.get("vision", False)


# ─── 子 Agent 模型偏好降级链 ───
# 每个子 Agent 的偏好提供商列表（按优先级排序）
# 引擎会在已启用的模型中，按此顺序查找可用模型
AGENT_MODEL_PREFERENCE = {
    "boss":       ["deepseek", "qwen", "minimax"],  # 盘古主力 DeepSeek
    "secretary":  ["deepseek", "qwen", "minimax"],  # 秘书
    "programmer": ["deepseek", "qwen", "minimax"],  # 程序员
    "designer":   ["qwen", "minimax", "deepseek"],  # 美工优先千问
    "finance":    ["deepseek", "qwen", "minimax"],
    "security":   ["deepseek", "qwen", "minimax"],
}

# 各提供商对应的模型名（同 API Key 同地址时可切换的模型名）
PROVIDER_MODEL_MAP = {
    "deepseek": {
        "models": ["deepseek-chat", "deepseek-reasoner"],
        "default": "deepseek-chat",
        "context_window": 128000,
        "max_tokens": 8192,
        "api_base": "https://api.deepseek.com/v1",
    },
    "qwen": {
        "models": ["qwen3.7-max", "qwen-plus", "qwen-turbo", "qwen3-vl-plus", "qwen-vl-max", "qwen-image-2.0-pro"],
        "default": "qwen3.7-max",
        "context_window": 131072,
        "max_tokens": 8192,
        "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    "minimax": {
        "models": ["MiniMax-M2.7", "MiniMax-M2.5"],
        "default": "MiniMax-M2.7",
        "context_window": 128000,
        "max_tokens": 8192,
        "api_base": "https://api.minimax.chat/v1",
    },
    "openai": {
        "models": ["gpt-4o", "gpt-4o-mini"],
        "default": "gpt-4o",
        "context_window": 128000,
        "max_tokens": 16384,
        "api_base": "https://api.openai.com/v1",
    },
    "anthropic": {
        "models": ["claude-sonnet-4-20250514", "claude-haiku-3-5"],
        "default": "claude-sonnet-4-20250514",
        "context_window": 200000,
        "max_tokens": 8192,
        "api_base": "https://api.anthropic.com",
    },
    "siliconflow": {
        "models": ["Pro/DeepSeek-V3", "Pro/Qwen3.7-Max"],
        "default": "Pro/DeepSeek-V3",
        "context_window": 128000,
        "max_tokens": 8192,
        "api_base": "https://api.siliconflow.cn/v1",
    },
    "openrouter": {
        "models": ["openrouter/auto"],
        "default": "openrouter/auto",
        "context_window": 128000,
        "max_tokens": 4096,
        "api_base": "https://openrouter.ai/api/v1",
    },
}


def select_model_for_agent(agent_id: str, capability: str = "chat") -> dict:
    """为指定子 Agent 选择最佳可用模型

    按降级链查找：
    1. 首选提供商中第一个已启用且 provider 匹配的模型
    2. 如果首选不可用，降级到下一个提供商
    3. 终极降级：随便找一个启用的模型
    4. 都没有，返回 None

    Args:
        agent_id: 子 Agent ID
        capability: 能力类型（chat / vision / image_gen / video_gen）

    Returns:
        模型配置 dict，包含 api_key, api_base, model 等字段
    """
    preferences = AGENT_MODEL_PREFERENCE.get(agent_id, ["deepseek", "qwen"])
    enabled = get_enabled_models()
    if not enabled:
        return None

    # 1. 按提供商偏好查找第一个 provider 匹配的已启用模型
    for pref in preferences:
        for m in enabled:
            provider = m.get("provider", "").lower()
            if provider == pref or provider.startswith(pref):
                if capability == "vision" and not m.get("vision", False):
                    continue
                return dict(m)

    # 2. 按提供商偏好查找同 provider 的模型，用默认模型名
    for pref in preferences:
        for m in enabled:
            provider = m.get("provider", "").lower()
            api_key = m.get("api_key", "")
            api_base = m.get("api_base", "")
            if (provider == pref or provider.startswith(pref)) and api_key:
                provider_info = PROVIDER_MODEL_MAP.get(pref)
                if provider_info:
                    model_name = provider_info["default"]
                    if capability == "vision" and pref == "qwen":
                        model_name = "qwen3-vl-plus"
                    return {
                        "id": m["id"],
                        "name": f"{pref.capitalize()} ({model_name})",
                        "provider": pref,
                        "api_key": api_key,
                        "api_base": api_base or provider_info.get("api_base", ""),
                        "model": model_name,
                        "context_window": provider_info.get("context_window", 128000),
                        "max_tokens": provider_info.get("max_tokens", 8192),
                        "enabled": True,
                        "vision": m.get("vision", False) or (capability == "vision"),
                    }

    # 3. 终极降级：随便找一个启用的模型
    return dict(enabled[0])
