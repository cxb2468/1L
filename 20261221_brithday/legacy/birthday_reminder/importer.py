# -*- coding: utf-8 -*-
"""花名册 Excel 导入：支持阳历/农历生日、状态、入职离职日期，并记录生日修改。"""
from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

from .birthdays import format_solar, parse_solar
from .db import (
    create_employee,
    find_employee,
    leave_employee,
    rehire_employee,
    update_birthday,
    update_profile,
)
from .lunar import parse_lunar

# 表头别名（均按“去空白、全角括号转半角、转小写”后匹配）
HEADER_ALIASES: dict[str, set[str]] = {
    "employee_no": {"工号", "员工编号", "员工工号", "编号", "工号/编号"},
    "name": {"姓名", "员工姓名", "名字"},
    "gender": {"性别"},
    "department": {"部门", "所属部门", "部门名称"},
    "position": {"职务", "岗位", "职位"},
    "solar": {
        "阳历生日", "公历生日", "新历生日", "生日(阳历)", "生日(公历)",
        "阳历", "公历", "出生日期(阳历)",
    },
    "lunar": {
        "农历生日", "阴历生日", "旧历生日", "生日(农历)", "生日(阴历)",
        "农历", "阴历", "出生日期(农历)",
    },
    "status": {"状态", "在职状态", "员工状态", "任职状态"},
    "hire_date": {"入职日期", "入职时间", "入司日期"},
    "leave_date": {"离职日期", "离职时间"},
}


@dataclass
class ImportReport:
    path: str = ""
    sheet: str = ""
    total_rows: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    no_birthday: list[str] = field(default_factory=list)
    duplicate_nos: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _norm(text: object) -> str:
    s = "" if text is None else str(text)
    s = re.sub(r"\s+", "", s)
    return s.replace("（", "(").replace("）", ")").lower()


_ALIAS_LOOKUP: dict[str, str] = {}
for _key, _aliases in HEADER_ALIASES.items():
    for _alias in _aliases:
        _ALIAS_LOOKUP[_norm(_alias)] = _key


def _map_header(row: tuple) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for idx, cell in enumerate(row):
        key = _ALIAS_LOOKUP.get(_norm(cell))
        if key and key not in mapping:
            mapping[key] = idx
    return mapping


def _is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _cell_date(value: object) -> str | None:
    """把单元格解析为 YYYY-MM-DD，空值返回 None。"""
    if _is_blank(value):
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    m = re.search(r"(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*[日号]?", text)
    if not m:
        raise ValueError(f"日期格式无法识别：{value}")
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError as exc:
        raise ValueError(f"日期不合法：{value}") from exc


def _normalize_status(raw: str, leave_date: str | None) -> str | None:
    """把花名册中的状态文本规范为 在职/离职；无法识别返回 None。"""
    text = (raw or "").strip()
    if not text:
        return "离职" if leave_date else "在职"
    if any(k in text for k in ("离职", "辞职", "离岗", "退休", "解除")):
        return "离职"
    if any(k in text for k in ("在职", "正式", "试用", "返聘")):
        return "在职"
    return None


def import_roster(
    conn: sqlite3.Connection, path: str | Path, sheet: str | None = None
) -> ImportReport:
    """导入花名册。按 (工号, 姓名) 匹配已有员工，不存在则新增，存在则更新。

    注意：
    - 工号可能重复（同一工号对应不同人），所以不能只用工号匹配；
    - 花名册中某行未填生日时，不会清空系统中已有的生日；
    - 文件里没有出现的老员工不会被自动标记离职，离职必须在花名册状态列体现
      或通过 leave 命令处理，避免误删。
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"花名册文件不存在：{path}")

    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        if sheet:
            if sheet not in wb.sheetnames:
                raise ValueError(f"工作表 '{sheet}' 不存在，可选：{', '.join(wb.sheetnames)}")
            ws = wb[sheet]
        else:
            ws = wb.worksheets[0]
        rows = [tuple(r) for r in ws.iter_rows(values_only=True)]
        sheet_name = ws.title
    finally:
        wb.close()

    header_idx = -1
    mapping: dict[str, int] = {}
    for i, row in enumerate(rows[:15]):
        m = _map_header(row)
        if "name" in m and ("employee_no" in m or "solar" in m or "lunar" in m):
            header_idx, mapping = i, m
            break
    if header_idx < 0:
        raise ValueError("未找到表头行：至少需要包含“姓名”，以及“工号/阳历生日/农历生日”之一")

    report = ImportReport(path=str(path), sheet=sheet_name)
    seen_nos: dict[str, set[str]] = defaultdict(set)
    today_iso = date.today().isoformat()

    for excel_row, row in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        def cell(key: str) -> object:
            idx = mapping.get(key)
            if idx is None or idx >= len(row):
                return None
            return row[idx]

        if all(_is_blank(v) for v in row):
            continue
        no = _cell_text(cell("employee_no"))
        name = _cell_text(cell("name"))
        if not name:
            if no:
                report.total_rows += 1
                report.errors.append(f"第 {excel_row} 行：工号 {no} 缺少姓名，已跳过")
            continue

        report.total_rows += 1
        seen_nos[no].add(name)

        conn.execute("SAVEPOINT import_row")
        try:
            # 1) 解析生日（阳历、农历只能填一个）
            solar_raw, lunar_raw = cell("solar"), cell("lunar")
            has_solar, has_lunar = not _is_blank(solar_raw), not _is_blank(lunar_raw)
            if has_solar and has_lunar:
                raise ValueError("阳历生日和农历生日同时填写，无法判断以哪个为准，已跳过")
            bday_type: str | None = None
            bday_value: str | None = None
            if has_solar:
                month, day = parse_solar(solar_raw)
                bday_type, bday_value = "solar", format_solar(month, day)
            elif has_lunar:
                lunar = parse_lunar(lunar_raw)
                bday_type, bday_value = "lunar", lunar.canonical

            # 2) 解析状态与入职/离职日期（仅当花名册存在相关列时才处理状态）
            status_col_present = "status" in mapping or "leave_date" in mapping
            raw_status = _cell_text(cell("status"))
            hire_date = _cell_date(cell("hire_date"))
            leave_date = _cell_date(cell("leave_date"))
            desired_status: str | None = None
            if status_col_present and not (_is_blank(raw_status) and not leave_date):
                # 状态列和离职日期都为空时视为“未提供状态”，不改变已有员工状态；
                # 新员工最终会默认按在职录入
                desired_status = _normalize_status(raw_status, leave_date)
                if desired_status is None:
                    report.warnings.append(
                        f"第 {excel_row} 行 {name}：无法识别状态“{raw_status}”，已保持原状态"
                    )

            profile: dict[str, str] = {}
            for key in ("gender", "department", "position"):
                val = _cell_text(cell(key))
                if val:
                    profile[key] = val
            if hire_date:
                profile["hire_date"] = hire_date

            # 3) 新增或更新
            existing = find_employee(conn, no, name)
            if existing is None:
                emp_id = create_employee(
                    conn,
                    employee_no=no,
                    name=name,
                    gender=profile.get("gender", ""),
                    department=profile.get("department", ""),
                    position=profile.get("position", ""),
                    birthday_type=bday_type,
                    solar_birthday=bday_value if bday_type == "solar" else None,
                    lunar_birthday=bday_value if bday_type == "lunar" else None,
                    status=desired_status or "在职",
                    hire_date=hire_date or today_iso,
                    leave_date=leave_date,
                    reason="花名册导入",
                )
                report.inserted += 1
                if bday_type is None:
                    report.no_birthday.append(f"{name}（{no or '无工号'}）")
            else:
                emp_id = int(existing["id"])
                changed = False
                if bday_type is not None:
                    if update_birthday(conn, emp_id, bday_type, bday_value, "花名册导入变更"):
                        changed = True
                if profile and update_profile(conn, emp_id, profile, "花名册导入") > 0:
                    changed = True

                if desired_status and desired_status != existing["status"]:
                    if desired_status == "离职":
                        leave_employee(
                            conn, emp_id, leave_date or today_iso, "花名册导入"
                        )
                    else:
                        rehire_employee(
                            conn, emp_id, hire_date or today_iso, "花名册导入"
                        )
                    changed = True

                if changed:
                    report.updated += 1
                else:
                    report.unchanged += 1

            conn.execute("RELEASE SAVEPOINT import_row")
        except Exception as exc:  # 单行失败不影响其他行
            conn.execute("ROLLBACK TO SAVEPOINT import_row")
            conn.execute("RELEASE SAVEPOINT import_row")
            report.errors.append(f"第 {excel_row} 行 {name}：{exc}")

    conn.commit()

    for no, names in seen_nos.items():
        if no and len(names) > 1:
            report.duplicate_nos.append(f"{no}（{'、'.join(sorted(names))}）")
    if report.no_birthday:
        report.warnings.append(
            f"以下 {len(report.no_birthday)} 人未填写生日，已录入档案但不参与生日提醒："
            + "、".join(report.no_birthday)
        )
    if report.duplicate_nos:
        report.warnings.append(
            "检测到同一工号对应多名员工，已按“工号+姓名”分别录入："
            + "；".join(report.duplicate_nos)
        )
    return report
