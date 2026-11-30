"""天气数据层：只负责"把天气查回来"，不做任何建议、不涉及大模型。

用到的两个接口都来自 Open-Meteo，免费、免注册：
1. 地理编码：把"杭州"这类城市名换成经纬度
2. 天气预报：用经纬度取当前天气 + 未来几天预报
"""

from __future__ import annotations

from typing import Any

import httpx

from . import config

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


class WeatherError(Exception):
    """可预期的查询失败（城市找不到、接口挂了），上层会转成友好提示。"""


# WMO 天气代码 -> 中文描述。Open-Meteo 用数字表示天气现象，必须自己翻译成中文
WMO_CODES: dict[int, str] = {
    0: "晴",
    1: "晴间多云",
    2: "多云",
    3: "阴",
    45: "雾",
    48: "雾凇",
    51: "小毛毛雨",
    53: "毛毛雨",
    55: "大毛毛雨",
    56: "冻毛毛雨",
    57: "强冻毛毛雨",
    61: "小雨",
    63: "中雨",
    65: "大雨",
    66: "冻雨",
    67: "强冻雨",
    71: "小雪",
    73: "中雪",
    75: "大雪",
    77: "雪粒",
    80: "小阵雨",
    81: "阵雨",
    82: "强阵雨",
    85: "小阵雪",
    86: "强阵雪",
    95: "雷阵雨",
    96: "雷阵雨伴小冰雹",
    99: "雷阵雨伴大冰雹",
}

# 需要提醒带伞的天气代码
RAIN_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}
SNOW_CODES = {71, 73, 75, 77, 85, 86}


def describe(code: int | None) -> str:
    """把天气代码翻译成中文，未知代码给个兜底文案。"""
    if code is None:
        return "未知"
    return WMO_CODES.get(int(code), f"未知天气({code})")


def _round(value: Any, digits: int = 1) -> float | None:
    """接口偶尔返回 null，统一处理，避免后面到处判空。"""
    if value is None:
        return None
    return round(float(value), digits)


def geocode(city: str) -> dict[str, Any]:
    """城市名 -> 经纬度。中文名直接传，接口会返回中文地名。"""
    city = city.strip()
    if not city:
        raise WeatherError("城市名不能为空")

    try:
        resp = httpx.get(
            GEOCODE_URL,
            params={"name": city, "count": 1, "language": "zh", "format": "json"},
            timeout=config.WEATHER_TIMEOUT,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise WeatherError(f"城市查询服务暂时不可用：{exc}") from exc

    results = resp.json().get("results") or []
    if not results:
        raise WeatherError(
            f"没有找到城市「{city}」。请换成更常见的写法，"
            f"例如「杭州」「乌鲁木齐」「Tokyo」，或加上省份如「吉林 长春」。"
        )
    return results[0]


def query_weather(city: str, days: int = 3) -> dict[str, Any]:
    """查某个城市当前天气 + 未来 days 天预报。

    返回结构（也是给大模型看的工具结果，字段名要语义清楚）：
    {
      "city": "杭州", "region": "浙江省 / 中国",
      "current": {"temperature": 21.3, "condition": "多云", ...},
      "daily": [{"date": "2026-11-30", "temp_max": 23.1, ...}],
    }
    """
    days = max(1, min(int(days), 7))  # 限制 1~7 天，防止参数乱传
    place = geocode(city)

    params = {
        "latitude": place["latitude"],
        "longitude": place["longitude"],
        "timezone": "auto",  # 用当地时间，避免跨时区算错日期
        "wind_speed_unit": "kmh",
        "current": (
            "temperature_2m,relative_humidity_2m,apparent_temperature,"
            "precipitation,weather_code,wind_speed_10m"
        ),
        "daily": (
            "weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_probability_max,wind_speed_10m_max,uv_index_max"
        ),
        "forecast_days": days,
    }

    try:
        resp = httpx.get(FORECAST_URL, params=params, timeout=config.WEATHER_TIMEOUT)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise WeatherError(f"天气服务暂时不可用：{exc}") from exc

    data = resp.json()
    current = data.get("current") or {}
    daily = data.get("daily") or {}

    daily_list: list[dict[str, Any]] = []
    dates = daily.get("time") or []
    for i, date in enumerate(dates):
        daily_list.append(
            {
                "date": date,
                "condition": describe(_pick(daily, "weather_code", i)),
                "temp_max": _round(_pick(daily, "temperature_2m_max", i)),
                "temp_min": _round(_pick(daily, "temperature_2m_min", i)),
                "precip_prob": _pick(daily, "precipitation_probability_max", i),
                "wind_max": _round(_pick(daily, "wind_speed_10m_max", i)),
                "uv_max": _round(_pick(daily, "uv_index_max", i)),
            }
        )

    region_parts = [place.get("admin1"), place.get("country")]
    return {
        "city": place.get("name") or city,
        "region": " / ".join(p for p in region_parts if p),
        "latitude": place.get("latitude"),
        "longitude": place.get("longitude"),
        "timezone": data.get("timezone"),
        "current": {
            "time": current.get("time"),
            "temperature": _round(current.get("temperature_2m")),
            "apparent_temperature": _round(current.get("apparent_temperature")),
            "humidity": _pick(current, "relative_humidity_2m", None),
            "precipitation": _round(current.get("precipitation")),
            "wind_speed": _round(current.get("wind_speed_10m")),
            "condition": describe(_pick(current, "weather_code", None)),
            "code": _pick(current, "weather_code", None),
        },
        "daily": daily_list,
    }


def _pick(source: dict[str, Any], key: str, index: int | None) -> Any:
    """从接口返回的字典/列表里安全取值：字段可能缺失，长度也可能对不上。"""
    value = source.get(key)
    if index is None:
        return value
    if not isinstance(value, list) or index >= len(value):
        return None
    return value[index]
