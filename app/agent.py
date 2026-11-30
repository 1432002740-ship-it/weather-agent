"""Agent 层：把"查天气"包装成工具，交给大模型自己决定什么时候调用。

一个最小的 Agent 只有三样东西：
1. 模型（LLM）：负责理解问题、决定调工具、组织语言
2. 工具（Tool）：普通 Python 函数 + 一段说明，模型靠说明判断该不该用
3. 循环（AgentExecutor）：模型说"要调工具" -> 执行 -> 把结果还给模型 -> 模型再决定

LangChain 把这些串起来，我们只写工具和提示词。
"""

from __future__ import annotations

import json
from typing import Any

from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

from . import config
from . import weather as weather_api
from .advice import build_advice


class LLMNotConfigured(Exception):
    """没填 .env 里的模型配置时抛出，前端会给出配置引导。"""


SYSTEM_PROMPT = """你是「天气小助手」，帮用户查天气并给出实用的生活建议。

工作规则：
1. 每一轮只要提到天气，都必须重新调用工具，包括追问（"那明天呢""上海呢""后天呢"）。
   历史对话里出现过的温度、降水、风力一律不能复用 —— 那是上一轮的数据，不是这一轮的。
   如果你没调用工具就说出了具体温度数字，那就是编造，属于最严重的错误。
2. 只要问题涉及某个城市或地区的天气，必须先调用工具拿真实数据。绝对不许凭记忆编造温度、降水、风力。
   调用 query_weather 时 days 统一传 3（用户明确问"今天"也传 3，多查两天没有坏处，用户常会追问明天）。
3. 用户一次问多个城市（"北京和上海哪个冷"），用 compare_cities 一次查完，再对比。
4. 工具返回的 advice 字段已经是按规则算好的建议，你要用它，不要自己另编一套。
5. 回答用简洁中文，按这个结构（不要输出标题符号，用自然分段）：
   先用一句话给结论；然后两三句说天气情况（温度、体感、降水、风）；再给 2-4 条具体建议（穿衣、带伞、防晒、出行）；最后一句温馨提示。
6. 建议必须具体，比如"带把伞""穿薄外套"，不要说"注意天气变化"这类空话。
7. 城市查不到时，如实说明，并请用户换个更常见的写法（可加省份）。
8. 和天气无关的问题，一句话回应，然后把话题带回天气。

语气：像一个靠谱的朋友，简短、直接，不啰嗦、不用敬语堆砌。"""


# ---------------------------------------------------------------- 工具定义
# @tool 装饰器会读取函数名、类型注解、docstring，自动生成给模型看的"工具说明书"。
# docstring 写得越清楚，模型越不容易调错，这是新手最容易忽略的一点。

@tool
def query_weather(city: str, days: int = 3) -> str:
    """查询一个城市当前的天气和未来几天的预报，并给出生活建议。

    Args:
        city: 城市名称，中文或英文均可，例如 "杭州"、"Beijing"。
        days: 查询未来几天，1-7，默认 3。
    """
    try:
        data = weather_api.query_weather(city, days)
    except weather_api.WeatherError as exc:
        # 工具内部不要抛异常给模型，返回结构化的错误，模型才知道怎么跟用户解释
        return json.dumps({"error": str(exc)}, ensure_ascii=False)

    data["advice"] = build_advice(data)
    return json.dumps(data, ensure_ascii=False)


@tool
def compare_cities(cities: list[str]) -> str:
    """同时查询多个城市的天气用于对比，例如比较北京、上海、广州哪里更暖和。

    Args:
        cities: 城市名称列表，最多 5 个，例如 ["北京", "上海"]。
    """
    cities = [c.strip() for c in cities if c and c.strip()][:5]
    if not cities:
        return json.dumps({"error": "没有提供城市名"}, ensure_ascii=False)

    results: list[dict[str, Any]] = []
    for city in cities:
        try:
            data = weather_api.query_weather(city, 1)
        except weather_api.WeatherError as exc:
            results.append({"city": city, "error": str(exc)})
            continue

        today = data["daily"][0] if data["daily"] else {}
        results.append(
            {
                "city": data["city"],
                "region": data["region"],
                "now": data["current"],
                "today": today,
                "advice": build_advice(data),
            }
        )
    return json.dumps({"cities": results}, ensure_ascii=False)


TOOLS = [query_weather, compare_cities]


# ---------------------------------------------------------------- 组装 Agent
_executor: AgentExecutor | None = None


def _build_executor() -> AgentExecutor:
    """只在第一次调用时创建，之后复用（创建 LLM 客户端有开销）。"""
    if not config.llm_configured():
        raise LLMNotConfigured(
            "还没有配置大模型。请复制 .env.example 为 .env，填入 LLM_API_KEY 后重启服务。"
        )

    llm = ChatOpenAI(
        model=config.LLM_MODEL,
        api_key=config.LLM_API_KEY,
        base_url=config.LLM_BASE_URL or None,  # 留空则用 OpenAI 官方地址
        temperature=0.3,  # 查天气这种任务不需要发散，温度调低更稳
        timeout=60,
        max_retries=1,
    )

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", SYSTEM_PROMPT),
            # 历史对话：让"那明天呢"这种追问能接上上文
            MessagesPlaceholder("chat_history", optional=True),
            ("human", "{input}"),
            # Agent 的"草稿纸"：LangChain 把工具调用记录塞在这里，必须有
            MessagesPlaceholder("agent_scratchpad"),
        ]
    )

    agent = create_tool_calling_agent(llm, TOOLS, prompt)
    return AgentExecutor(
        agent=agent,
        tools=TOOLS,
        verbose=config.DEBUG_AGENT,  # 终端能看到它调了什么工具、传了什么参数
        max_iterations=5,            # 防止模型无限循环调工具
        return_intermediate_steps=True,
        handle_parsing_errors=True,
    )


def get_executor() -> AgentExecutor:
    global _executor
    if _executor is None:
        _executor = _build_executor()
    return _executor


def _to_messages(history: list[dict[str, str]]) -> list[Any]:
    """前端传来的 [{role, content}] 转成 LangChain 的消息对象。"""
    messages: list[Any] = []
    for item in history[-8:]:  # 只带最近 8 条，控制 token 开销
        content = (item.get("content") or "").strip()
        if not content:
            continue
        if item.get("role") == "user":
            messages.append(HumanMessage(content=content))
        else:
            messages.append(AIMessage(content=content))
    return messages


def _extract_weather(intermediate_steps: list[Any]) -> dict[str, Any] | None:
    """从工具调用记录里捞出天气数据，给前端画卡片用。

    工具返回的是 JSON 字符串，这里挑最后一条带 current 字段的解析出来。
    """
    for action, observation in reversed(intermediate_steps or []):
        if not isinstance(observation, str):
            continue
        try:
            data = json.loads(observation)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and "current" in data:
            return data
    return None


def run_agent(question: str, history: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """跑一轮对话，返回 {answer, weather}。

    weather 可能为 None（比如用户只是闲聊），前端据此决定要不要画天气卡片。
    """
    executor = get_executor()
    result = executor.invoke(
        {"input": question, "chat_history": _to_messages(history or [])}
    )
    return {
        "answer": result.get("output", "").strip(),
        "weather": _extract_weather(result.get("intermediate_steps", [])),
    }
