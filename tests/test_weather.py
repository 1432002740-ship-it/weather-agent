"""天气数据层的测试：用假数据替换网络请求，不真的联网。

这里演示新手最该会的一招：monkeypatch 把真实请求换掉，测试就稳定、免费、秒回。
"""

import httpx
import pytest

from app import weather
from app.weather import WeatherError, describe, geocode, query_weather


class FakeResponse:
    """冒充 httpx.Response，只需要 json() 和 raise_for_status()。"""

    def __init__(self, payload: dict, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def json(self) -> dict:
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "fake error",
                request=httpx.Request("GET", "https://example.com"),
                response=httpx.Response(self.status_code),
            )


GEOCODE_PAYLOAD = {
    "results": [
        {
            "name": "杭州",
            "admin1": "浙江省",
            "country": "中国",
            "latitude": 30.29365,
            "longitude": 120.16142,
        }
    ]
}

FORECAST_PAYLOAD = {
    "timezone": "Asia/Shanghai",
    "current": {
        "time": "2026-11-30T12:00",
        "temperature_2m": 21.34,
        "relative_humidity_2m": 66,
        "apparent_temperature": 20.1,
        "precipitation": 0.0,
        "weather_code": 2,
        "wind_speed_10m": 8.7,
    },
    "daily": {
        "time": ["2026-11-30", "2026-12-01"],
        "weather_code": [2, 61],
        "temperature_2m_max": [23.15, 18.0],
        "temperature_2m_min": [13.2, 11.4],
        "precipitation_probability_max": [10, 80],
        "wind_speed_10m_max": [15.3, 22.0],
        "uv_index_max": [4.1, 2.0],
    },
}


def fake_get(url: str, **kwargs) -> FakeResponse:
    """按 URL 区分是地理编码还是天气预报。"""
    if "geocoding" in url:
        return FakeResponse(GEOCODE_PAYLOAD)
    return FakeResponse(FORECAST_PAYLOAD)


def test_describe_maps_known_code():
    assert describe(0) == "晴"
    assert describe(61) == "小雨"


def test_describe_handles_unknown_and_none():
    assert "未知" in describe(999)
    assert describe(None) == "未知"


def test_geocode_returns_first_match(monkeypatch):
    monkeypatch.setattr(weather.httpx, "get", fake_get)
    place = geocode("杭州")
    assert place["name"] == "杭州"
    assert place["latitude"] == pytest.approx(30.29, abs=0.01)


def test_geocode_empty_result_raises_friendly_error(monkeypatch):
    monkeypatch.setattr(
        weather.httpx, "get", lambda *a, **k: FakeResponse({"results": []})
    )
    with pytest.raises(WeatherError) as exc:
        geocode("某个不存在的地方")
    assert "没有找到" in str(exc.value)


def test_query_weather_builds_clean_structure(monkeypatch):
    monkeypatch.setattr(weather.httpx, "get", fake_get)
    data = query_weather("杭州", 2)

    assert data["city"] == "杭州"
    assert data["region"] == "浙江省 / 中国"
    assert data["current"]["temperature"] == 21.3  # 保留一位小数
    assert data["current"]["condition"] == "多云"  # 代码 2 翻译成中文
    assert len(data["daily"]) == 2
    assert data["daily"][1]["condition"] == "小雨"
    assert data["daily"][1]["precip_prob"] == 80


def test_query_weather_clamps_days(monkeypatch):
    """days 传 99 也只查 7 天，防止打爆接口。"""
    captured = {}

    def capture(url, params=None, **kwargs):
        captured.update(params or {})
        return fake_get(url)

    monkeypatch.setattr(weather.httpx, "get", capture)
    query_weather("杭州", 99)
    assert captured["forecast_days"] == 7
