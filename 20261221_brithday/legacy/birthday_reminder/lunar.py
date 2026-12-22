# -*- coding: utf-8 -*-
"""农历生日解析，以及“农历生日 -> 指定公历年份对应阳历日期”的换算。

规则说明：
1. 农历生日只保留“月、日、是否闰月”，不依赖录入时填写的年份；
2. 腊月（十二月）生日在公历年中会落到次年 1~2 月，因此计算目标公历年 G
   的生日时，需要同时尝试农历 G-1 年和 G 年，取结果落在公历 G 年的那个；
3. 闰月生日：若目标农历年没有该闰月，则退回同名的正常月份，并在备注中说明；
4. 小月没有三十：若目标农历月只有 29 天，则按廿九提醒，并在备注中说明。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from zhdate import ZhDate

_CN_DIGITS = {
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
}

_MONTH_MAP = {
    "正": 1, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6,
    "七": 7, "八": 8, "九": 9, "十": 10, "十一": 11, "冬": 11,
    "十二": 12, "腊": 12,
}

# 统一后的农历月名（十一月按传统称“冬月”，十二月称“腊月”）
MONTH_NAMES = ["", "正月", "二月", "三月", "四月", "五月", "六月",
               "七月", "八月", "九月", "十月", "冬月", "腊月"]

DAY_NAMES = [
    "", "初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八", "初九", "初十",
    "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "二十",
    "二十一", "二十二", "二十三", "二十四", "二十五", "二十六", "二十七", "二十八", "二十九", "三十",
]

_CN_MONTH = r"(?:十一|十二|正|冬|腊|一|二|三|四|五|六|七|八|九|十)"
_CN_DAY = (
    r"(?:初[一二三四五六七八九十]"
    r"|廿[一二三四五六七八九]"
    r"|[二三]十[一二三四五六七八九]?"
    r"|十[一二三四五六七八九]?"
    r"|[一二三四五六七八九]"
    r"|卅)"
)
_CN_RE = re.compile(rf"^(闰)?({_CN_MONTH})月({_CN_DAY})$")
_NUM_RE = re.compile(r"^(闰)?(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*[日号]?$")


@dataclass(frozen=True)
class LunarDate:
    """规范化后的农历月日。"""

    month: int
    day: int
    leap: bool = False

    @property
    def canonical(self) -> str:
        """统一文本，例如 '六月二十九'、'闰六月初五'。"""
        prefix = "闰" if self.leap else ""
        return f"{prefix}{MONTH_NAMES[self.month]}{DAY_NAMES[self.day]}"

    @property
    def display(self) -> str:
        return f"农历{self.canonical}"


@dataclass(frozen=True)
class LunarOccurrence:
    """农历生日在某个公历年的换算结果。"""

    solar_date: date
    remark: str = ""
    lunar_year: int = 0

    @property
    def weekday(self) -> int:
        return self.solar_date.weekday()


def _parse_cn_day(text: str) -> int:
    """解析中文农历日，如 初五 / 十一 / 二十 / 廿三 / 三十 / 卅。"""
    if text == "卅":
        return 30
    s = text[1:] if text.startswith("初") else text
    if s.startswith("廿"):
        if len(s) != 2 or s[1] not in _CN_DIGITS:
            raise ValueError(f"无法识别的农历日期：{text}")
        return 20 + _CN_DIGITS[s[1]]
    if s == "十":
        return 10
    if s == "二十":
        return 20
    if s == "三十":
        return 30
    if s.startswith("十"):
        return 10 + _CN_DIGITS[s[1]]
    if "十" in s:
        tens, ones = s.split("十", 1)
        if tens not in _CN_DIGITS or (ones and ones not in _CN_DIGITS):
            raise ValueError(f"无法识别的农历日期：{text}")
        return _CN_DIGITS[tens] * 10 + (_CN_DIGITS[ones] if ones else 0)
    if s in _CN_DIGITS:
        return _CN_DIGITS[s]
    raise ValueError(f"无法识别的农历日期：{text}")


def parse_lunar(value: object) -> LunarDate:
    """把录入的农历生日解析为 LunarDate。

    支持：
    - 中文：'六月二十九'、'闰四月初八'、'十二月初五'、'冬月十五'
    - 阿拉伯数字：'6-29'、'06月29日'、'闰4月8'、'12/5'
    - 可带前缀：'农历六月二十九'、'阴历六月初五'
    - 自动忽略首尾及中间空白
    """
    if value is None:
        raise ValueError("农历生日不能为空")
    text = str(value).strip().replace(" ", "").replace("\u3000", "")
    for prefix in ("农历", "阴历", "旧历", "老历"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    if not text:
        raise ValueError("农历生日不能为空")

    m = _CN_RE.match(text)
    if m:
        leap = m.group(1) == "闰"
        month = _MONTH_MAP[m.group(2)]
        day = _parse_cn_day(m.group(3))
    else:
        m = _NUM_RE.match(text)
        if not m:
            raise ValueError(
                f"无法识别的农历生日 '{value}'，示例：六月二十九、闰四月初八、6-29"
            )
        leap = m.group(1) == "闰"
        month = int(m.group(2))
        day = int(m.group(3))

    if not 1 <= month <= 12:
        raise ValueError(f"农历月份不合法：{value}（应为 1~12 月）")
    if not 1 <= day <= 30:
        raise ValueError(f"农历日期不合法：{value}（应为初一~三十）")
    return LunarDate(month=month, day=day, leap=leap)


def _exists(lunar_year: int, month: int, day: int, leap: bool) -> bool:
    """判断某个农历年是否存在指定农历日期。"""
    try:
        ZhDate(lunar_year, month, day, leap).to_datetime()
        return True
    except (TypeError, ValueError, KeyError):
        return False


def lunar_to_solar_in_year(lunar: LunarDate, gregorian_year: int) -> LunarOccurrence:
    """计算农历生日在指定公历年的对应阳历日期。

    腊月优先取上一农历年（腊月落在次年 1~2 月），其余月份优先取当年农历年。
    """
    if not 1901 <= gregorian_year <= 2100:
        raise ValueError("农历换算仅支持 1901~2100 年")

    lunar_years = (
        (gregorian_year - 1, gregorian_year)
        if lunar.month == 12
        else (gregorian_year, gregorian_year - 1)
    )

    for lunar_year in lunar_years:
        if not 1900 <= lunar_year <= 2100:
            continue
        notes: list[str] = []
        month_name = MONTH_NAMES[lunar.month]

        use_leap = lunar.leap
        if use_leap and not _exists(lunar_year, lunar.month, 1, True):
            use_leap = False
            notes.append(
                f"农历{lunar_year}年无闰{month_name}，按{month_name}过"
            )

        day = lunar.day
        while day > 1 and not _exists(lunar_year, lunar.month, day, use_leap):
            day -= 1
        if day != lunar.day:
            notes.append(
                f"农历{lunar_year}年{month_name}无{DAY_NAMES[lunar.day]}，"
                f"按{DAY_NAMES[day]}过"
            )

        try:
            solar = ZhDate(lunar_year, lunar.month, day, use_leap).to_datetime().date()
        except (TypeError, ValueError, KeyError):
            continue

        if solar.year == gregorian_year:
            return LunarOccurrence(
                solar_date=solar, remark="；".join(notes), lunar_year=lunar_year
            )

    raise ValueError(
        f"无法换算农历{lunar.canonical}在 {gregorian_year} 年的阳历日期，请检查日期"
    )
