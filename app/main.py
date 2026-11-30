"""FastAPI 入口：对外提供网页 + 两个接口。

接口设计尽量简单：
    GET  /              -> 聊天网页
    GET  /api/health    -> 服务状态、模型是否配好
    POST /api/chat      -> 走 Agent 的对话（主功能）
    POST /api/weather   -> 直接查天气，不经过大模型（方便调试，也是教学示例）

把 /api/weather 单独留一个，是为了让你能分清"查数据"和"模型说话"这两件事。
出了问题先调 /api/weather，能返回数据就说明天气接口没问题，问题在模型那一侧。
"""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from openai import AuthenticationError, NotFoundError, RateLimitError
from pydantic import BaseModel, Field

from . import config
from . import weather as weather_api
from .advice import build_advice, rain_warning
from .agent import LLMNotConfigured, run_agent

app = FastAPI(title="天气小助手", description="一个入门级 Agent 项目", version="0.1.0")

# 静态文件（网页、图标）挂到 /static 下
app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")


# ---------------------------------------------------------------- 请求体模型
# 用 Pydantic 定义"前端应该发什么"，字段不对 FastAPI 会自动返回 422 和原因
class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500, description="用户这句话")
    history: list[ChatMessage] = Field(default_factory=list, description="之前的对话")


class WeatherRequest(BaseModel):
    city: str = Field(..., min_length=1, max_length=50)
    days: int = Field(3, ge=1, le=7)


# ---------------------------------------------------------------- 页面
@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(config.STATIC_DIR / "index.html")


# ---------------------------------------------------------------- 接口
@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "llm_configured": config.llm_configured(), "model": config.LLM_MODEL}


@app.post("/api/weather")
def get_weather(req: WeatherRequest) -> dict:
    """纯数据接口：不调用大模型，用来验证天气链路是否正常。"""
    try:
        data = weather_api.query_weather(req.city, req.days)
    except weather_api.WeatherError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    data["advice"] = build_advice(data)
    data["need_umbrella"] = rain_warning(data)
    return data


@app.post("/api/chat")
def chat(req: ChatRequest) -> dict:
    """主接口：交给 Agent 处理，模型自己决定要不要查天气。"""
    history = [m.model_dump() for m in req.history]

    try:
        result = run_agent(req.message, history)
    except LLMNotConfigured as exc:
        # 503：服务在，但缺配置。前端会显示成一条引导消息
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except weather_api.WeatherError as exc:
        raise HTTPException(status_code=502, detail=f"天气查询失败：{exc}") from exc
    # 把模型服务商的常见错误翻译成人话，新手看报错时能直接定位
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=401,
            detail=(
                "API Key 无效（401）。两种可能："
                "① key 复制错了，只复制 sk- 开头那一整串，不要带引号或空格；"
                f"② key 和地址不是一家 —— 当前地址是 {config.LLM_BASE_URL or 'OpenAI 官方'}，"
                "请确认 key 就是这家平台签发的。"
            ),
        ) from exc
    except NotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=(
                f"模型不存在（404）：当前 LLM_MODEL={config.LLM_MODEL}，"
                "这个模型名在你的服务商那边可能不叫这个，去控制台复制准确的模型名。"
            ),
        ) from exc
    except RateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail="请求过于频繁或账户余额不足（429）。稍等一会儿再试，或去控制台看余额。",
        ) from exc
    except Exception as exc:  # noqa: BLE001 - 兜底，避免前端只看到 500 白屏
        raise HTTPException(
            status_code=502,
            detail=f"调用大模型失败：{type(exc).__name__}: {exc}",
        ) from exc

    if result.get("weather"):
        result["weather"]["need_umbrella"] = rain_warning(result["weather"])
    return result


if __name__ == "__main__":
    # 直接 python -m app.main 也能启动（等价于 uvicorn 命令）
    import uvicorn

    uvicorn.run("app.main:app", host=config.HOST, port=config.PORT, reload=True)
