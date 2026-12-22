# -*- coding: utf-8 -*-
"""
员工生日花名册转换工具（单文件 GUI 版）
==========================================
流程：
    1. 点击“选择文件”，选择电脑上的《在职花名册-员工生日.xlsx》
    2. 输入要换算的年份（如 2026）
    3. 点击“开始转换”：把农历生日全部换算为当年公历日期，保留“农历生日”字段，
       并在花名册同目录输出《原文件名_2026年生日转换.xlsx》
    4. 转换完成后，选择月份，点击“导出当月名单”，输出该月生日员工名单 Excel

运行依赖：
    pip install openpyxl zhdate
运行：
    python birthday.py
"""
import math
import os
import re
import subprocess
import sys
import unicodedata
from datetime import date, datetime

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

from zhdate import ZhDate


# ===========================================================================
# 一、农历解析与“农历 -> 指定年份公历日期”换算
# ===========================================================================
_CN_DIGITS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

_MONTH_MAP = {
    "正": 1, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6,
    "七": 7, "八": 8, "九": 9, "十": 10, "十一": 11, "冬": 11, "十二": 12, "腊": 12,
}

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
_CN_LUNAR_RE = re.compile(rf"^(闰)?({_CN_MONTH})月({_CN_DAY})$")
_NUM_LUNAR_RE = re.compile(r"^(闰)?(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*[日号]?$")

WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _parse_cn_day(text):
    """解析中文农历日：初五 / 十一 / 二十 / 廿三 / 三十 / 卅。"""
    if text == "卅":
        return 30
    s = text[1:] if text.startswith("初") else text
    if s.startswith("廿"):
        if len(s) != 2 or s[1] not in _CN_DIGITS:
            raise ValueError("无法识别的农历日期")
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
            raise ValueError("无法识别的农历日期")
        return _CN_DIGITS[tens] * 10 + (_CN_DIGITS[ones] if ones else 0)
    if s in _CN_DIGITS:
        return _CN_DIGITS[s]
    raise ValueError("无法识别的农历日期")


def parse_lunar(value):
    """解析农历生日文本。

    支持：六月二十九、闰四月初八、十二月初五、冬月十五、6-29、农历06月29日 等。
    返回：(month, day, leap, canonical, display)
        canonical 为规范化文本（十二月 -> 腊月，廿九 -> 二十九）；
        display 为保留原录入习惯的文本（去掉“农历/阴历”前缀和首尾空格）。
    """
    if value is None:
        raise ValueError("农历生日为空")
    text = str(value).strip().replace(" ", "").replace("\u3000", "")
    for prefix in ("农历", "阴历", "旧历", "老历"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    if not text:
        raise ValueError("农历生日为空")

    display = text
    m = _CN_LUNAR_RE.match(text)
    if m:
        leap = m.group(1) == "闰"
        month = _MONTH_MAP[m.group(2)]
        day = _parse_cn_day(m.group(3))
    else:
        m = _NUM_LUNAR_RE.match(text)
        if not m:
            raise ValueError(f"无法识别的农历生日“{value}”")
        leap = m.group(1) == "闰"
        month = int(m.group(2))
        day = int(m.group(3))

    if not 1 <= month <= 12:
        raise ValueError(f"农历月份不合法（{value}）")
    if not 1 <= day <= 30:
        raise ValueError(f"农历日期不合法（{value}）")

    canonical = ("闰" if leap else "") + MONTH_NAMES[month] + DAY_NAMES[day]
    return month, day, leap, canonical, display


def _lunar_exists(lunar_year, month, day, leap):
    """判断某个农历年是否存在指定的农历日期。"""
    try:
        ZhDate(lunar_year, month, day, leap).to_datetime()
        return True
    except (TypeError, ValueError, KeyError):
        return False


def lunar_to_solar_in_year(month, day, leap, gregorian_year):
    """农历生日换算为指定公历年的阳历日期，返回 (date, 备注)。

    规则：
    1. 腊月生日落在次年 1~2 月：优先尝试上一农历年；其余月份优先当年农历年；
    2. 闰月生日：目标农历年没有该闰月时，按同名正常月份换算，并备注；
    3. 小月无三十：自动按二十九换算，并备注。
    """
    if not 1901 <= gregorian_year <= 2100:
        raise ValueError("农历换算仅支持 1901~2100 年")

    lunar_years = (gregorian_year - 1, gregorian_year) if month == 12 else (gregorian_year, gregorian_year - 1)
    month_name = MONTH_NAMES[month]

    for lunar_year in lunar_years:
        if not 1900 <= lunar_year <= 2100:
            continue

        notes = []
        use_leap = leap
        if use_leap and not _lunar_exists(lunar_year, month, 1, True):
            use_leap = False
            notes.append(f"农历{lunar_year}年无闰{month_name}，按{month_name}过")

        use_day = day
        while use_day > 1 and not _lunar_exists(lunar_year, month, use_day, use_leap):
            use_day -= 1
        if use_day != day:
            notes.append(f"农历{lunar_year}年{month_name}无{DAY_NAMES[day]}，按{DAY_NAMES[use_day]}过")

        try:
            solar = ZhDate(lunar_year, month, use_day, use_leap).to_datetime().date()
        except (TypeError, ValueError, KeyError):
            continue

        if solar.year == gregorian_year:
            return solar, "；".join(notes)

    raise ValueError(f"无法换算农历{month}月{day}日在 {gregorian_year} 年的公历日期")


# ===========================================================================
# 二、阳历生日解析与日期工具
# ===========================================================================
def parse_solar(value):
    """解析阳历生日为 (月, 日)。支持 datetime/date 以及常见文本格式。"""
    if isinstance(value, datetime):
        return value.month, value.day
    if isinstance(value, date):
        return value.month, value.day
    if value is None:
        raise ValueError("阳历生日为空")

    text = str(value).strip()
    for prefix in ("阳历", "公历", "新历"):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
            break
    if not text:
        raise ValueError("阳历生日为空")

    m = re.search(r"(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*[日号]?", text)
    if m:
        month, day = int(m.group(2)), int(m.group(3))
    else:
        m = re.search(r"(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*[日号]?", text)
        if not m:
            raise ValueError(f"无法识别的阳历生日“{value}”")
        month, day = int(m.group(1)), int(m.group(2))

    try:
        date(2024, month, day)  # 用闰年校验格式，允许 2 月 29 日
    except ValueError:
        raise ValueError(f"阳历日期不合法（{value}）")
    return month, day


def solar_date_in_year(year, month, day):
    """阳历生日在指定年份的日期，处理平年 2 月 29 日。返回 (date, 备注)。"""
    try:
        return date(year, month, day), ""
    except ValueError:
        if month == 2 and day == 29:
            return date(year, 2, 28), "平年无2月29日，按2月28日提醒"
        raise ValueError(f"日期不合法（{year}-{month}-{day}）")


def _raw_birthday_text(value):
    """把单元格原始生日转为适合展示的文本（不改动农历字段原有写法）。"""
    if isinstance(value, datetime):
        return f"{value.month}月{value.day}日"
    if isinstance(value, date):
        return f"{value.month}月{value.day}日"
    return str(value).strip()


# ===========================================================================
# 三、读取花名册并生成转换记录
# ===========================================================================
def _norm_header(text):
    s = "" if text is None else str(text)
    s = re.sub(r"\s+", "", s)
    return s.replace("（", "(").replace("）", ")").lower()


HEADER_ALIASES = {
    "seq": {"序号", "编号"},
    "employee_no": {"工号", "员工编号", "员工工号"},
    "name": {"姓名", "员工姓名", "名字"},
    "gender": {"性别"},
    "department": {"部门", "所属部门", "部门名称"},
    "position": {"职务", "岗位", "职位"},
    "solar": {"阳历生日", "公历生日", "新历生日", "阳历", "公历", "生日(阳历)", "生日(公历)", "出生日期(阳历)"},
    "lunar": {"农历生日", "阴历生日", "旧历生日", "农历", "阴历", "生日(农历)", "生日(阴历)", "出生日期(农历)"},
}
_ALIAS_LOOKUP = {}
for _key, _aliases in HEADER_ALIASES.items():
    for _alias in _aliases:
        _ALIAS_LOOKUP[_norm_header(_alias)] = _key


def _is_blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _cell_text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def load_roster(input_path):
    """读取花名册，返回 (工作表名, 数据行列表, 表头列映射)。"""
    wb = load_workbook(input_path, data_only=True, read_only=True)
    try:
        sheet_name = "员工数据" if "员工数据" in wb.sheetnames else wb.sheetnames[0]
        ws = wb[sheet_name]
        rows = [tuple(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()

    header_idx = -1
    mapping = {}
    for i, row in enumerate(rows[:20]):
        current = {}
        for j, cell in enumerate(row):
            key = _ALIAS_LOOKUP.get(_norm_header(cell))
            if key and key not in current:
                current[key] = j
        if "name" in current and ("solar" in current or "lunar" in current):
            header_idx, mapping = i, current
            break

    if header_idx < 0:
        raise ValueError("未找到表头行：花名册至少需要包含“姓名”和“阳历生日/农历生日”列")
    return sheet_name, rows[header_idx + 1:], mapping


def build_records(data_rows, mapping, year):
    """逐行解析花名册，生成统一记录并统计。

    记录字段：
        seq, employee_no, name, gender, department, position,
        birthday_type（阳历/农历/未填写/异常）, solar_birthday, lunar_birthday,
        birth_date（date 或 None）, weekday, remark
    """
    records = []
    stats = {"total": 0, "solar": 0, "lunar": 0, "missing": 0, "invalid": 0, "warnings": []}

    for ordinal, row in enumerate(data_rows, start=1):
        if all(_is_blank(v) for v in row):
            continue

        def cell(key):
            idx = mapping.get(key)
            return row[idx] if idx is not None and idx < len(row) else None

        seq_text = _cell_text(cell("seq"))
        if not seq_text:
            seq_text = str(len(records) + 1)
        seq = int(seq_text) if re.fullmatch(r"\d+", seq_text) else seq_text

        name = _cell_text(cell("name"))
        solar_raw, lunar_raw = cell("solar"), cell("lunar")
        has_solar, has_lunar = not _is_blank(solar_raw), not _is_blank(lunar_raw)

        birthday_type = "未填写"
        solar_text, lunar_text, birth_date, remark = "", "", None, ""

        if has_solar and has_lunar:
            birthday_type = "异常"
            solar_text = _raw_birthday_text(solar_raw)
            lunar_text = _raw_birthday_text(lunar_raw)
            remark = "阳历生日和农历生日同时填写，无法判断以哪个为准"
        elif has_solar:
            solar_text = _raw_birthday_text(solar_raw)
            try:
                month, day = parse_solar(solar_raw)
                birth_date, note = solar_date_in_year(year, month, day)
                solar_text = f"{month}月{day}日"
                birthday_type = "阳历"
                remark = note
            except ValueError as exc:
                birthday_type = "异常"
                remark = f"阳历生日无法识别：{exc}"
        elif has_lunar:
            lunar_text = _raw_birthday_text(lunar_raw)
            try:
                month, day, leap, _canonical, display = parse_lunar(lunar_raw)
                lunar_text = display  # 保留农历字段原文（如“十二月初五”“六月二十九”）
                try:
                    birth_date, note = lunar_to_solar_in_year(month, day, leap, year)
                    birthday_type = "农历"
                    remark = f"农历生日已换算为{year}年阳历"
                    if note:
                        remark += "；" + note
                except ValueError as exc:
                    birthday_type = "异常"
                    remark = f"农历生日换算失败：{exc}"
            except ValueError as exc:
                birthday_type = "异常"
                remark = f"农历生日无法识别：{exc}"
        else:
            birthday_type = "未填写"
            remark = "未填写生日，不参与月度提醒"

        weekday = WEEKDAY_NAMES[birth_date.weekday()] if birth_date else ""

        records.append({
            "seq": seq,
            "employee_no": _cell_text(cell("employee_no")),
            "name": name,
            "gender": _cell_text(cell("gender")),
            "department": _cell_text(cell("department")),
            "position": _cell_text(cell("position")),
            "birthday_type": birthday_type,
            "solar_birthday": solar_text,
            "lunar_birthday": lunar_text,
            "birth_date": birth_date,
            "weekday": weekday,
            "remark": remark,
        })

        stats["total"] += 1
        if birthday_type == "阳历":
            stats["solar"] += 1
        elif birthday_type == "农历":
            stats["lunar"] += 1
        elif birthday_type == "未填写":
            stats["missing"] += 1
        else:
            stats["invalid"] += 1
            stats["warnings"].append(f"第 {ordinal} 条数据（{name or '无姓名'}）：{remark}")

    return records, stats


# ===========================================================================
# 四、Excel 输出（openpyxl 样式）
# ===========================================================================
FONT_NAME = "微软雅黑"
THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
HEADER_FILL = PatternFill("solid", start_color="2E7D32", end_color="2E7D32")
HEADER_FONT = Font(name=FONT_NAME, size=11, bold=True, color="FFFFFF")


def _fill(hex_color):
    return PatternFill("solid", start_color=hex_color, end_color=hex_color)


def _setup_header(ws, headers, widths, height=32):
    ws.sheet_view.showGridLines = False
    for col, (text, width) in enumerate(zip(headers, widths), start=1):
        cell = ws.cell(row=1, column=col, value=text)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = CENTER
        cell.border = BORDER
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.row_dimensions[1].height = height
    ws.freeze_panes = "A2"


def _row_height_for(values_and_widths, base=22, line_height=15):
    """按单元格文本长度与列宽估算换行行数，避免长部门/长备注被行高截断。"""
    lines = 1
    for text, width in values_and_widths:
        if not text:
            continue
        display_width = sum(
            2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in str(text)
        )
        lines = max(lines, math.ceil(display_width / max(1, width - 2)))
    return max(base, lines * line_height + 7)


def _setup_print(ws):
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = "1:1"
    ws.print_options.horizontalCentered = True
    ws.page_margins.left = ws.page_margins.right = 0.3
    ws.page_margins.top = ws.page_margins.bottom = 0.5
    ws.oddFooter.center.text = "第 &P 页 / 共 &N 页"


def _write_info_sheet(wb, title_text, info_rows, notes):
    """在工作簿末尾添加“说明”工作表（转换总表与月度名单共用）。"""
    info = wb.create_sheet("说明")
    info.sheet_view.showGridLines = False
    info.column_dimensions["A"].width = 24
    info.column_dimensions["B"].width = 96
    info.merge_cells("A1:B1")
    title = info["A1"]
    title.value = title_text
    title.font = Font(name=FONT_NAME, size=13, bold=True, color="FFFFFF")
    title.fill = HEADER_FILL
    title.alignment = Alignment(horizontal="center", vertical="center")
    info.row_dimensions[1].height = 30

    for idx, (label, value) in enumerate(info_rows, start=2):
        c1 = info.cell(row=idx, column=1, value=label)
        c2 = info.cell(row=idx, column=2, value=value)
        c1.font = Font(name=FONT_NAME, size=10, bold=True, color="404040")
        c2.font = Font(name=FONT_NAME, size=10, color="262626")
        c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        c1.border = BORDER
        c2.border = BORDER
        info.row_dimensions[idx].height = 22

    note_row = 2 + len(info_rows) + 1
    for offset, text in enumerate(notes):
        r = note_row + offset
        info.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
        c = info.cell(row=r, column=1, value=text)
        if offset == 0:
            c.font = Font(name=FONT_NAME, size=10, bold=True, color="404040")
        else:
            c.font = Font(name=FONT_NAME, size=10, color="595959")
        c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
        info.row_dimensions[r].height = 24 if offset == 0 else 30


def write_converted_workbook(output_path, records, year, stats, source_name, source_sheet):
    """输出转换总表：保留原始农历字段 + 指定年份对应公历日期。"""
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    wb = Workbook()
    ws = wb.active
    ws.title = "生日转换总表"

    headers = [
        "序号", "工号", "姓名", "性别", "部门", "职务", "生日类型",
        "阳历生日", "农历生日", f"{year}年对应公历生日", "星期", "备注",
    ]
    widths = [6, 11, 12, 6, 38, 22, 10, 12, 16, 20, 8, 44]
    _setup_header(ws, headers, widths)

    left_cols = {5, 6, 9, 12}
    for i, rec in enumerate(records):
        r = i + 2
        values = [
            rec["seq"], rec["employee_no"], rec["name"], rec["gender"],
            rec["department"], rec["position"], rec["birthday_type"],
            rec["solar_birthday"], rec["lunar_birthday"], rec["birth_date"],
            rec["weekday"], rec["remark"],
        ]
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=r, column=col, value=value)
            cell.font = Font(name=FONT_NAME, size=10, color="262626")
            cell.border = BORDER
            cell.alignment = LEFT if col in left_cols else CENTER
            if i % 2 == 1:
                cell.fill = _fill("F7F9FC")

        ws.cell(row=r, column=10).number_format = "yyyy-mm-dd"

        type_cell = ws.cell(row=r, column=7)
        if rec["birthday_type"] == "农历":
            # 农历行浅黄色高亮，方便一眼识别
            for col in (7, 9):
                ws.cell(row=r, column=col).fill = _fill("FFF2CC")
            type_cell.font = Font(name=FONT_NAME, size=10, bold=True, color="9C6500")
            ws.cell(row=r, column=9).font = Font(name=FONT_NAME, size=10, color="9C6500")
        elif rec["birthday_type"] == "异常":
            type_cell.fill = _fill("FDE9E9")
            type_cell.font = Font(name=FONT_NAME, size=10, bold=True, color="C00000")
        elif rec["birthday_type"] == "未填写":
            type_cell.font = Font(name=FONT_NAME, size=10, color="808080")

        if rec["weekday"] in ("周六", "周日"):
            ws.cell(row=r, column=11).font = Font(name=FONT_NAME, size=10, color="C00000")
        ws.row_dimensions[r].height = _row_height_for([
            (rec["department"], widths[4]),
            (rec["position"], widths[5]),
            (rec["lunar_birthday"], widths[8]),
            (rec["remark"], widths[11]),
        ])

    last_row = max(1, len(records) + 1)
    ws.auto_filter.ref = f"A1:L{last_row}"
    _setup_print(ws)

    # 第二个工作表：统计与换算说明
    info_rows = [
        ("转换年份", f"{year} 年"),
        ("生成时间", generated_at),
        ("源文件", source_name),
        ("源工作表", source_sheet),
        ("花名册总人数", stats["total"]),
        ("阳历生日人数", stats["solar"]),
        ("农历生日人数（已换算）", stats["lunar"]),
        ("未填写生日人数", stats["missing"]),
        ("异常行数", stats["invalid"]),
    ]
    notes = [
        "换算规则：",
        "1. 本表按输入的年份，把农历生日统一换算为当年的公历日期，并保留“农历生日”字段原文。",
        "2. 腊月（十二月）生日会落在次年 1~2 月，程序已按目标公历年份自动匹配对应农历年。",
        "3. 闰月生日在目标年份无该闰月时，按正常月份换算；农历小月无三十时按二十九换算，均在备注列说明。",
        "4. 阳历 2 月 29 日生日在平年默认按 2 月 28 日提醒，并在备注列说明。",
        "5. 生日类型为“异常”或“未填写”的人员不进入月度生日名单，请修正花名册后重新转换。",
    ]
    _write_info_sheet(wb, "员工生日转换说明", info_rows, notes)

    wb.properties.title = f"{year}年员工生日转换总表"
    wb.properties.creator = "员工生日花名册转换工具"
    wb.save(output_path)


def write_month_workbook(output_path, items, year, month, source_name=""):
    """输出某月生日员工提醒名单（含“说明”工作表）。"""
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    wb = Workbook()
    ws = wb.active
    ws.title = f"{month}月生日名单"
    ws.sheet_view.showGridLines = False

    headers = ["序号", "工号", "姓名", "性别", "部门", "职务", "生日类型", "农历生日", "生日日期（公历）", "星期", "备注"]
    widths = [6, 11, 12, 6, 34, 22, 10, 16, 20, 8, 44]
    _setup_header(ws, headers, widths)

    if not items:
        ws.merge_cells("A2:K2")
        empty = ws["A2"]
        empty.value = f"{year}年{month}月没有员工过生日"
        empty.font = Font(name=FONT_NAME, size=11, color="808080", italic=True)
        empty.alignment = CENTER
        ws.row_dimensions[2].height = 34
        _setup_print(ws)
    else:
        left_cols = {5, 6, 8, 11}
        for i, rec in enumerate(items, start=1):
            r = i + 1
            values = [
                i, rec["employee_no"], rec["name"], rec["gender"],
                rec["department"], rec["position"], rec["birthday_type"],
                rec["lunar_birthday"], rec["birth_date"], rec["weekday"], rec["remark"],
            ]
            for col, value in enumerate(values, start=1):
                cell = ws.cell(row=r, column=col, value=value)
                cell.font = Font(name=FONT_NAME, size=10, color="262626")
                cell.border = BORDER
                cell.alignment = LEFT if col in left_cols else CENTER
                if i % 2 == 0:
                    cell.fill = _fill("F7F9FC")

            ws.cell(row=r, column=9).number_format = "yyyy-mm-dd"

            if rec["birthday_type"] == "农历":
                for col in (7, 8):
                    ws.cell(row=r, column=col).fill = _fill("FFF2CC")
                ws.cell(row=r, column=7).font = Font(name=FONT_NAME, size=10, bold=True, color="9C6500")
                ws.cell(row=r, column=8).font = Font(name=FONT_NAME, size=10, color="9C6500")

            if rec["weekday"] in ("周六", "周日"):
                ws.cell(row=r, column=10).font = Font(name=FONT_NAME, size=10, color="C00000")
            ws.row_dimensions[r].height = _row_height_for([
                (rec["department"], widths[4]),
                (rec["position"], widths[5]),
                (rec["lunar_birthday"], widths[7]),
                (rec["remark"], widths[10]),
            ])

        last_row = len(items) + 1
        ws.auto_filter.ref = f"A1:K{last_row}"

        note_row = last_row + 2
        ws.merge_cells(f"A{note_row}:K{note_row}")
        note = ws.cell(row=note_row, column=1)
        note.value = (
            f"说明：本名单为 {year}年{month}月在职员工生日提醒名单；农历生日已按 {year} 年换算为对应公历日期，"
            "详细换算规则见本工作簿的“说明”工作表，完整人员名单见转换总表。"
        )
        note.font = Font(name=FONT_NAME, size=9, color="7F7F7F")
        note.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
        ws.row_dimensions[note_row].height = 26

        _setup_print(ws)

    # 第二个工作表：月度统计与名单说明（与转换总表的“说明”保持一致风格）
    solar_count = sum(1 for rec in items if rec["birthday_type"] == "阳历")
    lunar_count = sum(1 for rec in items if rec["birthday_type"] == "农历")
    info_rows = [
        ("统计月份", f"{year}年{month}月"),
        ("生成时间", generated_at),
    ]
    if source_name:
        info_rows.append(("源文件", source_name))
    info_rows.extend([
        ("本月生日总人数", len(items)),
        ("阳历生日人数", solar_count),
        ("农历生日人数（已换算）", lunar_count),
    ])
    notes = [
        "名单说明：",
        f"1. 本名单为 {year}年{month}月生日提醒名单，按生日日期从早到晚排列，序号按名单顺序重新编号。",
        "2. 农历生日已按名单年份换算为对应公历日期，并保留“农历生日”原文，在“生日类型”“备注”列标明。",
        "3. 腊月生日落在次年 1~2 月、闰月无闰月按正常月、小月无三十按二十九、平年 2 月 29 日按 2 月 28 日，均在备注列说明。",
        "4. 未填写生日、生日异常或非在职人员不进入本名单；完整人员及换算明细见转换总表。",
    ]
    _write_info_sheet(wb, f"{year}年{month}月生日名单说明", info_rows, notes)

    wb.properties.title = f"{year}年{month}月员工生日提醒名单"
    wb.properties.creator = "员工生日花名册转换工具"
    wb.save(output_path)


# ===========================================================================
# 五、业务入口（GUI 调用的纯处理函数）
# ===========================================================================
def convert_roster(input_path, year, output_dir=None):
    """读取花名册并生成转换文件，返回结果字典。"""
    try:
        year = int(year)
    except (TypeError, ValueError):
        raise ValueError("年份必须是数字，例如 2026")
    if not 1901 <= year <= 2100:
        raise ValueError("年份需在 1901 ~ 2100 之间（农历换算库支持范围）")
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"花名册文件不存在：{input_path}")

    sheet_name, data_rows, mapping = load_roster(input_path)
    records, stats = build_records(data_rows, mapping, year)

    out_dir = output_dir or os.path.dirname(os.path.abspath(input_path))
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(input_path))[0]
    output_path = os.path.join(out_dir, f"{stem}_{year}年生日转换.xlsx")
    write_converted_workbook(output_path, records, year, stats, os.path.basename(input_path), sheet_name)

    return {
        "year": year,
        "records": records,
        "stats": stats,
        "output_path": output_path,
        "work_dir": out_dir,
    }


def export_month_list(records, year, month, output_dir, source_name=""):
    """从转换结果中筛选指定月份，生成当月生日名单文件。返回 (路径, 名单记录列表)。"""
    try:
        month = int(month)
    except (TypeError, ValueError):
        raise ValueError("月份必须是 1~12 的数字")
    if not 1 <= month <= 12:
        raise ValueError("月份必须是 1~12 的数字")
    if not output_dir:
        raise ValueError("未指定输出目录，请先完成转换")
    os.makedirs(output_dir, exist_ok=True)

    items = [
        rec for rec in records
        if rec.get("birth_date") is not None and rec["birth_date"].month == month
    ]
    items.sort(key=lambda rec: (rec["birth_date"], rec["employee_no"], rec["name"]))
    output_path = os.path.join(output_dir, f"{year}年{month:02d}月员工生日提醒名单.xlsx")
    write_month_workbook(output_path, items, year, month, source_name)
    return output_path, items


# ===========================================================================
# 六、GUI 界面（tkinter，风格参考 excel2YiDongT）
# ===========================================================================
BG = "#F0F0F0"
GREEN = "#4CAF50"
GREEN_ACTIVE = "#45a049"
BLUE = "#2196F3"
BLUE_ACTIVE = "#1976D2"
RED = "#f44336"
RED_ACTIVE = "#d32f2f"
FONT_LABEL = ("微软雅黑", 11)
FONT_BOLD = ("微软雅黑", 11, "bold")
FONT_BUTTON = ("微软雅黑", 11)
FONT_ENTRY = ("微软雅黑", 11)

root = None
file_entry = None
year_entry = None
year_var = None
month_combo = None
month_button = None
convert_button = None
open_folder_button = None
open_folder_frame = None
log_text = None
status_var = None

records_state = []
converted_year = None
work_dir = ""


def make_button(parent, text, command, bg, active_bg, state=tk.NORMAL):
    return tk.Button(
        parent, text=text, command=command, font=FONT_BUTTON, bg=bg, fg="white",
        activebackground=active_bg, activeforeground="white", disabledforeground="#EEEEEE",
        relief=tk.FLAT, cursor="hand2", padx=12, pady=5, state=state,
    )


def log(message):
    log_text.config(state=tk.NORMAL)
    log_text.insert(tk.END, message + "\n")
    log_text.see(tk.END)
    log_text.config(state=tk.DISABLED)


def clear_log():
    log_text.config(state=tk.NORMAL)
    log_text.delete("1.0", tk.END)
    log_text.config(state=tk.DISABLED)


def set_status(text):
    status_var.set(text)


def set_month_enabled(enabled):
    if enabled:
        month_combo.config(state="readonly")
        month_button.config(state=tk.NORMAL)
    else:
        month_combo.config(state="disabled")
        month_button.config(state=tk.DISABLED)


def clear_converted_state():
    global records_state, converted_year, work_dir
    records_state = []
    converted_year = None
    work_dir = ""
    month_combo.set("")
    set_month_enabled(False)
    if open_folder_button is not None:
        open_folder_button.pack_forget()


def parse_year_input():
    text = year_entry.get().strip()
    if not re.fullmatch(r"\d{4}", text):
        raise ValueError("请输入 4 位年份，例如 2026")
    year = int(text)
    if not 1901 <= year <= 2100:
        raise ValueError("年份需在 1901 ~ 2100 之间（农历换算库支持范围）")
    return year


def on_select_file():
    path = filedialog.askopenfilename(
        title="选择在职花名册-员工生日.xlsx",
        filetypes=[("Excel 工作簿", "*.xlsx *.xlsm"), ("所有文件", "*.*")],
    )
    if not path:
        return
    file_entry.delete(0, tk.END)
    file_entry.insert(0, path)
    clear_converted_state()
    clear_log()
    log(f"已选择文件：{path}")
    set_status("已选择花名册，请输入年份并点击“开始转换”")


def on_convert():
    global records_state, converted_year, work_dir

    path = file_entry.get().strip().strip('"')
    if not path:
        messagebox.showwarning("提示", "请先点击“选择文件”，选择在职花名册-员工生日.xlsx")
        return
    if not os.path.isfile(path):
        messagebox.showerror("文件不存在", f"找不到花名册文件：\n{path}")
        return
    if not path.lower().endswith((".xlsx", ".xlsm")):
        messagebox.showwarning("文件格式", "请选择 .xlsx 或 .xlsm 格式的 Excel 花名册")
        return
    try:
        year = parse_year_input()
    except ValueError as exc:
        messagebox.showwarning("年份有误", str(exc))
        return

    convert_button.config(state=tk.DISABLED, text="正在转换...")
    set_status("正在读取花名册并换算农历生日，请稍候...")
    log(f"\n开始转换：{os.path.basename(path)}，目标年份 {year} 年")
    root.update_idletasks()

    try:
        result = convert_roster(path, year)
    except PermissionError:
        messagebox.showerror("保存失败", "文件无法读写，可能正被 Excel 占用。\n请关闭已打开的花名册或输出文件后重试。")
        set_status("转换失败：文件被占用")
        log("转换失败：文件可能正被 Excel 占用，请关闭后重试。")
        return
    except Exception as exc:
        messagebox.showerror("转换失败", str(exc))
        set_status("转换失败")
        log(f"转换失败：{exc}")
        return
    finally:
        convert_button.config(state=tk.NORMAL, text="开始转换")

    records_state = result["records"]
    converted_year = result["year"]
    work_dir = result["work_dir"]
    stats = result["stats"]

    log(f"工作表：{os.path.basename(path)} / 已读取 {stats['total']} 条人员数据")
    log(
        f"统计：阳历 {stats['solar']} 人，农历 {stats['lunar']} 人（已换算），"
        f"未填写生日 {stats['missing']} 人，异常 {stats['invalid']} 行"
    )
    for warning in stats["warnings"]:
        log(f"  [异常] {warning}")
    log(f"转换文件已输出：{result['output_path']}")

    # 转换成功后启用月份选择
    set_month_enabled(True)
    today = date.today()
    default_month = today.month if year == today.year else 1
    month_combo.set(f"{default_month}月")
    if not open_folder_button.winfo_ismapped():
        open_folder_button.pack()

    set_status(f"转换完成：共 {stats['total']} 人，其中农历 {stats['lunar']} 人已换算；请选择月份导出名单")
    messagebox.showinfo(
        "转换完成",
        f"已生成转换文件：\n{result['output_path']}\n\n"
        f"总人数 {stats['total']} 人：阳历 {stats['solar']}、农历 {stats['lunar']}、"
        f"未填写 {stats['missing']}、异常 {stats['invalid']}。\n\n"
        "下一步：选择月份并点击“导出当月名单”。",
    )


def on_export_month():
    if not records_state or converted_year is None:
        messagebox.showwarning("提示", "请先完成“开始转换”，再导出当月生日名单")
        return

    path = file_entry.get().strip().strip('"')
    try:
        input_year = parse_year_input()
    except ValueError as exc:
        messagebox.showwarning("年份有误", str(exc))
        return
    if input_year != converted_year:
        messagebox.showwarning(
            "年份已修改",
            f"当前输入的年份为 {input_year} 年，但已转换的文件是 {converted_year} 年。\n"
            "请重新点击“开始转换”生成对应年份的数据。",
        )
        return

    selected = month_combo.get().strip()
    m = re.match(r"(\d{1,2})", selected)
    if not m or not 1 <= int(m.group(1)) <= 12:
        messagebox.showwarning("提示", "请选择要导出的月份（1月 ~ 12月）")
        return
    month = int(m.group(1))

    try:
        output_path, items = export_month_list(
            records_state, converted_year, month, work_dir, os.path.basename(path)
        )
    except PermissionError:
        messagebox.showerror("保存失败", "输出文件无法写入，可能正被 Excel 占用。\n请关闭已打开的名单文件后重试。")
        set_status("导出失败：文件被占用")
        log("导出失败：输出文件可能正被 Excel 占用，请关闭后重试。")
        return
    except Exception as exc:
        messagebox.showerror("导出失败", str(exc))
        set_status("导出失败")
        log(f"导出失败：{exc}")
        return

    log(f"\n已导出 {converted_year}年{month}月生日名单（{len(items)} 人）：{output_path}")
    for idx, rec in enumerate(items, start=1):
        tag = f"农历 {rec['lunar_birthday']}" if rec["birthday_type"] == "农历" else f"阳历 {rec['solar_birthday']}"
        log(f"  {idx}. {rec['birth_date'].isoformat()}（{rec['weekday']}） {rec['name']}  {tag}  {rec['department']}")

    set_status(f"已导出 {converted_year}年{month}月生日名单：{len(items)} 人")
    if not open_folder_button.winfo_ismapped():
        open_folder_button.pack()

    if not items:
        messagebox.showinfo(
            "导出完成",
            f"{converted_year}年{month}月没有员工过生日，已生成空名单文件：\n{output_path}",
        )
    else:
        messagebox.showinfo(
            "导出完成",
            f"已导出 {converted_year}年{month}月生日名单，共 {len(items)} 人：\n{output_path}",
        )


def on_reset():
    file_entry.delete(0, tk.END)
    year_var.set(str(date.today().year))
    clear_converted_state()
    clear_log()
    log("请选择《在职花名册-员工生日.xlsx》，输入年份后点击“开始转换”。")
    set_status("就绪：请选择花名册文件")


def open_output_folder():
    folder = work_dir
    if not folder:
        path = file_entry.get().strip().strip('"')
        folder = os.path.dirname(path) if path else ""
    if folder and os.path.isdir(folder):
        if sys.platform == "win32":
            os.startfile(folder)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", folder])
        else:
            subprocess.Popen(["xdg-open", folder])
    else:
        messagebox.showinfo("提示", "还没有输出文件夹，请先完成转换")


def setup_gui():
    global root, file_entry, year_entry, year_var, month_combo, month_button
    global convert_button, open_folder_button, open_folder_frame, log_text, status_var

    root = tk.Tk()
    root.title("员工生日花名册转换工具")
    root.geometry("560x760")
    root.minsize(520, 700)
    root.configure(bg=BG)

    # ---- ① 选择文件 ----
    tk.Label(root, text="① 选择在职花名册-员工生日.xlsx", font=FONT_BOLD, bg=BG).pack(pady=(18, 6))
    file_row = tk.Frame(root, bg=BG)
    file_row.pack(fill=tk.X, padx=14)
    file_entry = tk.Entry(file_row, font=FONT_ENTRY, relief=tk.FLAT, bg="white")
    file_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=5)
    make_button(file_row, "选择文件", on_select_file, GREEN, GREEN_ACTIVE).pack(side=tk.LEFT, padx=(8, 0))

    # ---- ② 输入年份 ----
    tk.Label(root, text="② 输入要转换的年份（如 2026）", font=FONT_BOLD, bg=BG).pack(pady=(16, 4))
    year_var = tk.StringVar(value=str(date.today().year))
    year_entry = tk.Entry(
        root, textvariable=year_var, font=("微软雅黑", 13, "bold"), relief=tk.FLAT,
        bg="white", justify="center", width=10,
    )
    year_entry.pack(ipady=5, pady=4)

    # ---- 转换 / 重置按钮 ----
    action_row = tk.Frame(root, bg=BG)
    action_row.pack(pady=(12, 8))
    convert_button = make_button(action_row, "开始转换", on_convert, GREEN, GREEN_ACTIVE)
    convert_button.pack(side=tk.LEFT, padx=6)
    make_button(action_row, "重置", on_reset, RED, RED_ACTIVE).pack(side=tk.LEFT, padx=6)

    # ---- 处理日志 ----
    tk.Label(root, text="处理日志", font=FONT_BOLD, bg=BG).pack(pady=(4, 4))
    log_frame = tk.Frame(root, bg=BG)
    log_frame.pack(fill=tk.X, padx=14)
    log_text = tk.Text(
        log_frame, height=9, font=("微软雅黑", 10), bg="white", relief=tk.FLAT,
        wrap=tk.WORD, state=tk.DISABLED, padx=6, pady=6,
    )
    log_text.pack(side=tk.LEFT, fill=tk.X, expand=True)
    scrollbar = tk.Scrollbar(log_frame, command=log_text.yview)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    log_text.config(yscrollcommand=scrollbar.set)

    # ---- ③ 选择月份导出 ----
    ttk.Separator(root, orient="horizontal").pack(fill=tk.X, padx=14, pady=(14, 6))
    tk.Label(root, text="③ 选择月份，导出当月生日名单", font=FONT_BOLD, bg=BG).pack(pady=(2, 6))
    month_row = tk.Frame(root, bg=BG)
    month_row.pack()
    month_combo = ttk.Combobox(
        month_row, values=[f"{i}月" for i in range(1, 13)],
        state="disabled", width=8, font=FONT_LABEL, justify="center",
    )
    month_combo.pack(side=tk.LEFT, ipady=2)
    month_button = make_button(month_row, "导出当月名单", on_export_month, BLUE, BLUE_ACTIVE, state=tk.DISABLED)
    month_button.pack(side=tk.LEFT, padx=(10, 0))

    # ---- 打开输出文件夹（有输出后显示）----
    open_folder_frame = tk.Frame(root, bg=BG)
    open_folder_frame.pack(pady=(12, 0))
    open_folder_button = make_button(open_folder_frame, "打开输出文件夹", open_output_folder, BLUE, BLUE_ACTIVE)

    # ---- 底部状态栏 ----
    tk.Frame(root, bg=BG, height=8).pack()
    status_var = tk.StringVar(value="就绪：请选择花名册文件")
    tk.Label(
        root, textvariable=status_var, font=("微软雅黑", 10), bg=BG, fg="#555555",
        anchor="w", justify="left", wraplength=520,
    ).pack(fill=tk.X, padx=14, pady=(6, 12))

    log("请选择《在职花名册-员工生日.xlsx》，输入年份后点击“开始转换”。")
    root.mainloop()


def _run_selftest(argv):
    """打包后自检用：不打开界面，执行一次转换+月度导出并把结果写入报告文件。
    用法：birthday.exe --selftest 花名册.xlsx 年份 月份 输出目录 报告.json
    """
    import json

    report_path = argv[5] if len(argv) > 5 else os.path.join(os.path.dirname(os.path.abspath(argv[1])), "selftest_report.json")
    try:
        input_path, year, month, out_dir = argv[1], int(argv[2]), int(argv[3]), argv[4]
        result = convert_roster(input_path, year, out_dir)
        month_path, items = export_month_list(
            result["records"], year, month, out_dir, os.path.basename(input_path)
        )
        payload = {
            "ok": True,
            "stats": result["stats"],
            "converted_file": result["output_path"],
            "month_file": month_path,
            "month_count": len(items),
        }
        code = 0
    except Exception as exc:
        payload = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        code = 1

    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return code


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        raise SystemExit(_run_selftest(sys.argv[1:]))
    setup_gui()
