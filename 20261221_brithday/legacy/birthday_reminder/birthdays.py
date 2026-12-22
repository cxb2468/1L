# -*- coding: utf-8 -*-
"""阳历生日解析、某年生日日期计算及通用日期工具。"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


@dataclass(frozen=True)
class SolarOccurrence:
    """阳历生日在某个公历年的日期（处理 2 月 29 日）。"""

    solar_date: date
    remark: str = ""


def parse_solar(value: object) -> tuple[int, int]:
    """把录入的阳历生日解析为 (月, 日)。

    支持 datetime/date，以及 '2022-06-19'、'1990/6/9'、'06-19'、
    '01月28日'、'6月19日'、'阳历 6-19' 等文本。年份仅作展示，不参与计算
    （花名册中的年份不一定是真实出生年份）。
    """
    if isinstance(value, datetime):
        return value.month, value.day
    if isinstance(value, date):
        return value.month, value.day
    if value is None:
        raise ValueError("阳历生日不能为空")

    text = str(value).strip()
    for prefix in ("阳历", "公历", "新历"):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
            break
    if not text:
        raise ValueError("阳历生日不能为空")

    m = re.search(
        r"(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*[日号]?", text
    )
    if m:
        month, day = int(m.group(2)), int(m.group(3))
    else:
        m = re.search(r"(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*[日号]?", text)
        if not m:
            raise ValueError(
                f"无法识别的阳历生日 '{value}'，示例：1990-06-19、06-19、6月19日"
            )
        month, day = int(m.group(1)), int(m.group(2))

    try:
        # 用闰年校验，允许 2 月 29 日
        date(2024, month, day)
    except ValueError as exc:
        raise ValueError(f"阳历日期不合法：{value}") from exc
    return month, day


def format_solar(month: int, day: int) -> str:
    """数据库存储格式：MM-DD。"""
    return f"{month:02d}-{day:02d}"


def solar_to_md(solar_birthday: str) -> tuple[int, int]:
    """把数据库中的 'MM-DD' 还原为 (月, 日)。"""
    month_s, day_s = solar_birthday.split("-")
    return int(month_s), int(day_s)


def solar_display(solar_birthday: str) -> str:
    month, day = solar_to_md(solar_birthday)
    return f"{month}月{day}日"


def solar_occurrence(
    month: int, day: int, gregorian_year: int, leap_day_policy: str = "feb28"
) -> SolarOccurrence:
    """计算阳历生日在指定年份的日期；平年 2 月 29 日按策略调整并备注。"""
    try:
        return SolarOccurrence(date(gregorian_year, month, day))
    except ValueError:
        if month == 2 and day == 29:
            if leap_day_policy == "mar01":
                return SolarOccurrence(
                    date(gregorian_year, 3, 1),
                    "平年无2月29日，按3月1日提醒",
                )
            return SolarOccurrence(
                date(gregorian_year, 2, 28),
                "平年无2月29日，按2月28日提醒",
            )
        raise ValueError(f"日期不合法：{gregorian_year}-{month}-{day}")


def weekday_cn(d: date) -> str:
    return WEEKDAY_NAMES[d.weekday()]


def days_text(target: date, today: date | None = None) -> str:
    """相对今天的提醒状态文案。"""
    today = today or date.today()
    delta = (target - today).days
    if delta == 0:
        return "今天生日"
    if delta > 0:
        return f"还有{delta}天"
    return f"已过{-delta}天"
