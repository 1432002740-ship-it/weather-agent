"""建议生成：纯规则，不调用大模型。

为什么不用大模型直接生成建议？
1. 规则可预测、可测试（tests/test_advice.py 就是验证这个）
2. 不会有"幻觉"，不会把 30 度说成要穿羽绒服
3. 大模型只负责把规则结果组织成人话，分工清晰

这其实是 Agent 设计的核心思想：能用代码算准的，就别交给模型猜。
"""

from __future__ import annotations

from typing import Any

from .weather import RAIN_CODES, SNOW_CODES


def build_advice(weather: dict[str, Any]) -> list[str]:
    """根据天气数据生成生活建议，返回若干条中文短句。"""
    current = weather.get("current") or {}
    daily = weather.get("daily") or []
    today = daily[0] if daily else {}

    temp_now = current.get("temperature")
    feels = current.get("apparent_temperature")
    temp_max = today.get("temp_max")
    temp_min = today.get("temp_min")
    code = today.get("weather_code")
    # daily 里没有原始代码，用 current 的代码和中文描述兜底
    condition = today.get("condition", "")
    precip_prob = today.get("precip_prob")
    wind_max = today.get("wind_max")
    uv_max = today.get("uv_max")
    humidity = current.get("humidity")

    advice: list[str] = []

    # ---------- 穿衣 ----------
    # 关键：昼夜温差大时，只按最低温建议会误导（7℃~24℃ 说"穿羽绒服"显然不对）。
    # 所以先判断温差，温差大就建议"洋葱式"穿法，否则按最低温给一档建议。
    base = temp_min if temp_min is not None else temp_now
    big_gap = (
        temp_min is not None and temp_max is not None and temp_max - temp_min >= 10
    )

    if big_gap:
        advice.append(
            f"早晚约 {round(temp_min)}℃、白天约 {round(temp_max)}℃，温差 {round(temp_max - temp_min)}℃，"
            f"建议薄内搭加一件外套，方便随时增减。"
        )
    elif base is not None:
        if base <= 0:
            advice.append("天气寒冷，穿羽绒服或厚棉服，注意帽子手套。")
        elif base < 8:
            advice.append("气温偏低，建议厚外套加毛衣。")
        elif base < 15:
            advice.append("有点凉，穿外套或风衣，里面配长袖。")
        elif base < 22:
            advice.append("温度舒适，长袖衬衫或薄外套就够。")
        elif base < 28:
            advice.append("比较暖和，短袖即可，早晚可备一件薄外套。")
        else:
            advice.append("天气炎热，穿轻薄透气的短袖短裤。")

    # ---------- 降水 ----------
    is_snow = "雪" in condition or "冰雹" in condition
    is_rain = any(k in condition for k in ("雨", "毛毛雨", "雷"))
    if is_snow:
        advice.append("有降雪，路面可能湿滑，穿防滑鞋并注意保暖。")
    elif is_rain or (precip_prob is not None and precip_prob >= 40):
        p = f"（降水概率 {precip_prob}%）" if precip_prob is not None else ""
        advice.append(f"可能下雨{p}，出门带伞。")
    elif precip_prob is not None and precip_prob >= 20:
        advice.append(f"降水概率 {precip_prob}%，可以备一把折叠伞。")

    # ---------- 紫外线 ----------
    if uv_max is not None and uv_max >= 6:
        advice.append(f"紫外线较强（UV {round(uv_max)}），涂防晒、戴帽子。")

    # ---------- 风 ----------
    if wind_max is not None and wind_max >= 30:
        advice.append(f"风力较大（最大 {round(wind_max)} km/h），注意高空坠物，骑车小心。")

    # ---------- 体感 ----------
    if humidity is not None and humidity >= 85 and (temp_now or 0) >= 26:
        advice.append("湿度高、体感闷热，注意补水，别长时间在户外。")
    if feels is not None and temp_now is not None and abs(feels - temp_now) >= 4:
        advice.append(f"体感温度约 {round(feels)}℃，和实际气温差别较大，以体感为准穿衣。")

    if not advice:
        advice.append("天气平稳，正常安排出行即可。")

    return advice


def rain_warning(weather: dict[str, Any]) -> bool:
    """是否需要在界面顶部做"带伞"高亮提示。"""
    current = weather.get("current") or {}
    daily = weather.get("daily") or []
    code = current.get("code")
    prob = (daily[0] or {}).get("precip_prob") if daily else None
    if code in RAIN_CODES or code in SNOW_CODES:
        return True
    return prob is not None and prob >= 40
