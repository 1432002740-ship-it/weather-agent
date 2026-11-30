"""集中管理配置。

所有"会变的东西"（密钥、模型名、端口）都放在这里，代码里不写死。
值从 .env 文件读取（见 .env.example），这样密钥不会被提交到 GitHub。
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# 项目根目录：app/config.py 往上两级
BASE_DIR = Path(__file__).resolve().parent.parent

# 读取项目根目录下的 .env（没有这个文件也不会报错，只是读不到值）
load_dotenv(BASE_DIR / ".env")

# ---------- 大模型配置 ----------
# 兼容所有 OpenAI 格式的接口：DeepSeek、通义、Kimi、智谱、中转站等
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat").strip()

# ---------- 天气接口配置 ----------
# Open-Meteo 免费、不用注册、不用 API Key，非常适合入门项目
WEATHER_TIMEOUT = float(os.getenv("WEATHER_TIMEOUT", "10"))

# ---------- 服务配置 ----------
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))

# 打开后会在终端打印 Agent 的思考过程（调用了哪个工具、参数是什么）
DEBUG_AGENT = os.getenv("DEBUG_AGENT", "true").lower() == "true"

# 网页文件目录
STATIC_DIR = BASE_DIR / "static"


def llm_configured() -> bool:
    """有没有配好大模型。没配好时前端会提示，而不是直接报错崩掉。"""
    return bool(LLM_API_KEY and LLM_MODEL)
