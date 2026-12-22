# -*- coding: utf-8 -*-
"""月度员工生日提醒名单导出为 Excel（带样式，可直接下发/打印）。"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

from .db import BirthdayItem

FONT_NAME = "微软雅黑"
HEADERS = [
    "序号", "工号", "姓名", "性别", "部门", "职务", "状态",
    "生日类型", "生日（录入）", "对应阳历生日", "星期", "提醒状态", "备注",
]
WIDTHS = [6, 11, 12, 6, 30, 20, 8, 10, 18, 16, 8, 12, 42]

THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)


def _fill(hex_color: str) -> PatternFill:
    return PatternFill("solid", start_color=hex_color, end_color=hex_color)


def export_month_roster(
    items: list[BirthdayItem],
    year: int,
    month: int,
    output_path: str | Path,
    *,
    include_left: bool = False,
    generated_at: datetime | None = None,
) -> Path:
    """导出指定年月生日名单，返回输出文件路径。"""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    generated_at = generated_at or datetime.now()
    last_col = get_column_letter(len(HEADERS))

    wb = Workbook()
    ws = wb.active
    ws.title = f"{year}年{month}月生日名单"
    ws.sheet_view.showGridLines = False

    # 列宽
    for idx, width in enumerate(WIDTHS, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width

    # 标题
    ws.merge_cells(f"A1:{last_col}1")
    title = ws["A1"]
    title.value = f"{year}年{month}月 员工生日提醒名单"
    title.font = Font(name=FONT_NAME, size=16, bold=True, color="FFFFFF")
    title.fill = _fill("1F4E79")
    title.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 36

    # 统计信息行
    n_solar = sum(1 for it in items if it.birthday_type == "solar")
    n_lunar = sum(1 for it in items if it.birthday_type == "lunar")
    scope = "全部员工（含离职）" if include_left else "在职员工"
    ws.merge_cells(f"A2:{last_col}2")
    meta = ws["A2"]
    meta.value = (
        f"统计月份：{year}年{month}月　|　范围：{scope}　|　"
        f"共 {len(items)} 人（阳历 {n_solar} 人、农历 {n_lunar} 人）　|　"
        f"生成时间：{generated_at:%Y-%m-%d %H:%M}"
    )
    meta.font = Font(name=FONT_NAME, size=10, color="404040")
    meta.fill = _fill("EAF1F8")
    meta.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 24

    # 表头
    header_fill = _fill("2E75B6")
    for col, text in enumerate(HEADERS, start=1):
        cell = ws.cell(row=3, column=col, value=text)
        if text == "对应阳历生日":
            cell.value = f"{year}年对应阳历生日"
        cell.font = Font(name=FONT_NAME, size=11, bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = CENTER
        cell.border = BORDER
    ws.row_dimensions[3].height = 30

    data_start = 4
    if not items:
        ws.merge_cells(f"A{data_start}:{last_col}{data_start}")
        empty = ws.cell(row=data_start, column=1, value="本月无符合条件的员工过生日")
        empty.font = Font(name=FONT_NAME, size=11, color="808080", italic=True)
        empty.alignment = CENTER
        last_data_row = data_start
        ws.row_dimensions[data_start].height = 34
    else:
        for offset, item in enumerate(items):
            r = data_start + offset
            is_lunar = item.birthday_type == "lunar"
            values = [
                offset + 1, item.employee_no, item.name, item.gender,
                item.department, item.position, item.status, item.type_label,
                item.entered_text, item.solar_date, item.weekday,
                item.days_text, item.remark,
            ]
            for col, value in enumerate(values, start=1):
                cell = ws.cell(row=r, column=col, value=value)
                cell.font = Font(name=FONT_NAME, size=10, color="262626")
                cell.border = BORDER
                cell.alignment = LEFT if col in (5, 6, 9, 13) else CENTER
                if offset % 2 == 1:
                    cell.fill = _fill("F7F9FC")

            # 对应阳历生日列按日期格式展示
            date_cell = ws.cell(row=r, column=10)
            date_cell.number_format = "yyyy-mm-dd"

            # 农历生日高亮，便于区分
            if is_lunar:
                type_cell = ws.cell(row=r, column=8)
                type_cell.fill = _fill("FFF2CC")
                type_cell.font = Font(name=FONT_NAME, size=10, bold=True, color="9C6500")
                entered_cell = ws.cell(row=r, column=9)
                entered_cell.fill = _fill("FFFBEF")
                entered_cell.font = Font(name=FONT_NAME, size=10, color="9C6500")
            else:
                type_cell = ws.cell(row=r, column=8)
                type_cell.font = Font(name=FONT_NAME, size=10, color="1F4E79")

            # 周末日期红字标记，当天生日加粗提醒
            if item.weekday in ("周六", "周日"):
                ws.cell(row=r, column=11).font = Font(name=FONT_NAME, size=10, color="C00000")
            if item.days_text == "今天生日":
                ws.cell(row=r, column=12).font = Font(name=FONT_NAME, size=10, bold=True, color="C00000")
            ws.row_dimensions[r].height = 24

        last_data_row = data_start + len(items) - 1
        ws.auto_filter.ref = f"A3:{last_col}{last_data_row}"

    # 底部说明
    note_row = last_data_row + 2
    ws.merge_cells(f"A{note_row}:{last_col}{note_row}")
    note = ws.cell(row=note_row, column=1)
    note.value = (
        "说明：1. 农历生日按当年农历日期换算为对应阳历日期；腊月生日会落在次年 1~2 月，已按目标年份自动匹配。"
        "2. 闰月生日在无闰月的年份按同名正常月提醒；农历小月无三十时按廿九提醒，均在备注列标明。"
        "3. 平年 2 月 29 日阳历生日默认按 2 月 28 日提醒。"
    )
    note.font = Font(name=FONT_NAME, size=9, color="7F7F7F")
    note.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws.row_dimensions[note_row].height = 34

    # 冻结与打印设置
    ws.freeze_panes = "A4"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = "1:3"
    ws.print_options.horizontalCentered = True
    ws.page_margins.left = ws.page_margins.right = 0.3
    ws.page_margins.top = ws.page_margins.bottom = 0.5
    ws.oddFooter.center.text = "第 &P 页 / 共 &N 页"

    wb.properties.title = f"{year}年{month}月员工生日提醒名单"
    wb.properties.creator = "员工生日提醒系统"
    wb.save(str(output_path))
    return output_path
