"""建议规则的单元测试：不联网、不调模型，跑得很快。

运行：pytest -v
这一课想说明的是：把规则抽成纯函数，测试就变得极其简单。
"""

from app.advice import build_advice, rain_warning


def make_weather(
    temp_min: float = 15,
    temp_max: float = 22,
    temp_now: float = 18,
    feels: float | None = None,
    prob: int = 0,
    condition: str = "晴",
    code: int = 0,
    uv: float = 3,
    wind: float = 10,
    humidity: int = 50,
) -> dict:
    return {
        "current": {
            "temperature": temp_now,
            "apparent_temperature": feels if feels is not None else temp_now,
            "humidity": humidity,
            "code": code,
            "condition": condition,
        },
        "daily": [
            {
                "date": "2026-11-30",
                "condition": condition,
                "temp_max": temp_max,
                "temp_min": temp_min,
                "precip_prob": prob,
                "wind_max": wind,
                "uv_max": uv,
            }
        ],
    }


def test_cold_weather_suggests_thick_coat():
    advice = " ".join(build_advice(make_weather(temp_min=-5, temp_max=2)))
    assert "羽绒服" in advice


def test_rain_probability_suggests_umbrella():
    advice = " ".join(build_advice(make_weather(prob=80, condition="小雨", code=61)))
    assert "伞" in advice


def test_strong_uv_suggests_sunscreen():
    advice = " ".join(build_advice(make_weather(uv=8, temp_max=33)))
    assert "防晒" in advice


def test_large_temperature_gap_is_mentioned():
    advice = " ".join(build_advice(make_weather(temp_min=8, temp_max=24)))
    assert "温差" in advice


def test_normal_weather_still_gives_clothing_advice():
    advice = build_advice(make_weather())
    assert len(advice) >= 1
    assert "长袖" in " ".join(advice)


def test_rain_warning_flag():
    assert rain_warning(make_weather(prob=60)) is True
    assert rain_warning(make_weather(prob=0, code=0)) is False
