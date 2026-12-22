# -*- coding: utf-8 -*-
"""命令行入口：录入、修改、离职/复职、导入、查询、导出。"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import unicodedata
from datetime import date
from pathlib import Path

from .birthdays import format_solar, parse_solar
from .db import (
    BirthdayItem,
    build_month_roster,
    connect,
    create_employee,
    describe_birthday,
    employee_label,
    find_employee,
    get_history,
    leave_employee,
    list_employees,
    rehire_employee,
    require_employee,
    update_birthday,
    update_profile,
)
from .exporter import export_month_roster
from .importer import import_roster
from .lunar import parse_lunar

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def default_db() -> Path:
    return Path(os.environ.get("BIRTHDAY_DB") or (PROJECT_ROOT / "data" / "birthday.db"))


def _display_width(text: object) -> int:
    s = str(text)
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in s)


def _clip(text: object, max_width: int) -> str:
    s = str(text)
    if _display_width(s) <= max_width:
        return s
    out, width = "", 0
    for ch in s:
        w = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if width + w > max_width - 1:
            break
        out += ch
        width += w
    return out + "…"


def _pad(text: object, width: int, align: str = "left") -> str:
    s = str(text)
    gap = max(0, width - _display_width(s))
    if align == "right":
        return " " * gap + s
    if align == "center":
        left = gap // 2
        return " " * left + s + " " * (gap - left)
    return s + " " * gap


def _render_table(headers: list[str], rows: list[list[object]], right_cols: set[int] | None = None) -> str:
    right_cols = right_cols or set()
    str_rows = [[str(c) for c in row] for row in rows]
    widths = []
    for i, h in enumerate(headers):
        col = [h] + [r[i] for r in str_rows]
        widths.append(max(_display_width(c) for c in col))

    def line(cells: list[str]) -> str:
        parts = []
        for i, c in enumerate(cells):
            align = "right" if i in right_cols else "left"
            parts.append(_pad(c, widths[i], align))
        return "  ".join(parts).rstrip()

    out = [line(headers), "  ".join("-" * w for w in widths)]
    out.extend(line(r) for r in str_rows)
    return "\n".join(out)


def _parse_date_arg(value: str, label: str = "日期") -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise ValueError(f"{label}格式应为 YYYY-MM-DD，例如 2026-12-31") from exc


def _fail(message: str) -> None:
    print(f"[错误] {message}", file=sys.stderr)
    raise SystemExit(1)


# --------------------------------------------------------------------------- #
# 子命令实现
# --------------------------------------------------------------------------- #
def cmd_init(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    emp_count = conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
    conn.close()
    print(f"数据库已就绪：{args.db}")
    print(f"当前员工档案：{emp_count} 人")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    try:
        report = import_roster(conn, args.file, args.sheet)
    finally:
        conn.close()

    print(f"导入完成：{report.path}")
    print(f"工作表：{report.sheet}")
    print(
        f"数据行：{report.total_rows}　新增：{report.inserted}　"
        f"更新：{report.updated}　无变化：{report.unchanged}　"
        f"跳过/错误行：{len(report.errors)}"
    )
    if report.warnings:
        print("\n提示：")
        for w in report.warnings:
            print(f"  - {w}")
    if report.errors:
        print("\n错误行（未导入）：")
        for e in report.errors:
            print(f"  - {e}")
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    if args.solar and args.lunar:
        _fail("阳历生日和农历生日只能填写一个（过阳历只填 --solar，过农历只填 --lunar）")
    if not args.solar and not args.lunar:
        _fail("必须填写 --solar（阳历生日）或 --lunar（农历生日）之一")

    hire_date = _parse_date_arg(args.hire_date, "入职日期") if args.hire_date else date.today().isoformat()
    btype = bvalue = None
    if args.solar:
        month, day = parse_solar(args.solar)
        btype, bvalue = "solar", format_solar(month, day)
    else:
        btype, bvalue = "lunar", parse_lunar(args.lunar).canonical

    conn = connect(args.db)
    try:
        existing = find_employee(conn, args.employee_no or "", args.name)
        if existing is not None:
            _fail(f"已存在相同工号和姓名的员工：{employee_label(existing)}，如需修改请使用 update 命令")
        try:
            emp_id = create_employee(
                conn,
                employee_no=args.employee_no or "",
                name=args.name,
                gender=args.gender or "",
                department=args.department or "",
                position=args.position or "",
                birthday_type=btype,
                solar_birthday=bvalue if btype == "solar" else None,
                lunar_birthday=bvalue if btype == "lunar" else None,
                remark=args.remark or "",
                hire_date=hire_date,
                reason="手工录入",
            )
        except sqlite3.IntegrityError as exc:
            _fail(f"录入失败：工号和姓名组合重复（{exc}）")
        conn.commit()
        row = require_employee(conn, emp_id)
        print(f"[成功] 已新增员工：{employee_label(row)}")
        print(f"生日：{describe_birthday(row['birthday_type'], row['solar_birthday'], row['lunar_birthday'])}　入职日期：{row['hire_date']}")
    finally:
        conn.close()
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    if args.solar and args.lunar:
        _fail("一次只能修改为一种生日（--solar 或 --lunar）")
    fields: dict[str, str] = {}
    for key in ("name", "gender", "department", "position"):
        val = getattr(args, key)
        if val is not None:
            fields[key] = val
    if not args.solar and not args.lunar and not fields:
        _fail("请至少指定一个要修改的字段，例如 --solar 06-20 或 --lunar 六月初一")

    conn = connect(args.db)
    try:
        row = require_employee(conn, args.emp_id)
        changes = 0
        if args.solar:
            month, day = parse_solar(args.solar)
            if update_birthday(conn, args.emp_id, "solar", format_solar(month, day), args.reason):
                changes += 1
        if args.lunar:
            lunar = parse_lunar(args.lunar)
            if update_birthday(conn, args.emp_id, "lunar", lunar.canonical, args.reason):
                changes += 1
        if fields:
            changes += update_profile(conn, args.emp_id, fields, args.reason)
        conn.commit()
        row = require_employee(conn, args.emp_id)
        if changes:
            print(f"[成功] 已更新 {employee_label(row)}，共 {changes} 项变更")
            print(f"当前生日：{describe_birthday(row['birthday_type'], row['solar_birthday'], row['lunar_birthday'])}")
        else:
            print(f"[提示] {employee_label(row)} 信息没有变化")
    finally:
        conn.close()
    return 0


def cmd_leave(args: argparse.Namespace) -> int:
    leave_date = _parse_date_arg(args.date, "离职日期") if args.date else date.today().isoformat()
    conn = connect(args.db)
    try:
        leave_employee(conn, args.emp_id, leave_date, args.reason)
        conn.commit()
        row = require_employee(conn, args.emp_id)
        print(f"[成功] {employee_label(row)} 已标记为离职，离职日期：{row['leave_date']}，后续生日名单不再包含")
    finally:
        conn.close()
    return 0


def cmd_rehire(args: argparse.Namespace) -> int:
    hire_date = _parse_date_arg(args.date, "入职日期") if args.date else date.today().isoformat()
    conn = connect(args.db)
    try:
        rehire_employee(conn, args.emp_id, hire_date, args.reason)
        conn.commit()
        row = require_employee(conn, args.emp_id)
        print(f"[成功] {employee_label(row)} 已恢复在职，入职日期：{row['hire_date']}，将重新纳入生日提醒")
    finally:
        conn.close()
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    try:
        row = require_employee(conn, args.emp_id)
        logs = get_history(conn, args.emp_id)
    finally:
        conn.close()
    print(f"员工：{employee_label(row)}　状态：{row['status']}")
    print(
        f"生日：{describe_birthday(row['birthday_type'], row['solar_birthday'], row['lunar_birthday'])}"
        f"　入职：{row['hire_date'] or '-'}　离职：{row['leave_date'] or '-'}"
    )
    if not logs:
        print("暂无变更记录")
        return 0
    table_rows = [
        [log["changed_at"], log["change_type"], log["field_name"], log["old_value"] or "-", log["new_value"] or "-", log["reason"] or "-"]
        for log in logs
    ]
    print()
    print(_render_table(["变更时间", "类型", "字段", "原值", "新值", "原因"], table_rows))
    return 0


def _item_table(items: list[BirthdayItem]) -> str:
    rows = []
    for it in items:
        rows.append([
            it.emp_id, it.employee_no or "-", it.name,
            _clip(it.department, 24), it.type_label, it.entered_text,
            it.solar_date.isoformat(), it.weekday, it.days_text, _clip(it.remark, 44) if it.remark else "-",
        ])
    return _render_table(
        ["ID", "工号", "姓名", "部门", "类型", "生日（录入）", "对应阳历", "星期", "提醒状态", "备注"],
        rows,
        right_cols={0},
    )


def cmd_list(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    try:
        today = date.today()
        year = args.year or today.year
        month_arg = args.month
        if month_arg is not None and str(month_arg).lower() == "all":
            rows = list_employees(
                conn,
                status=None if args.all_status else "在职",
                birthday_type=args.type,
                department=args.dept,
                keyword=args.keyword,
            )
            table_rows = []
            missing = 0
            for r in rows:
                btype = r["birthday_type"]
                if btype == "solar":
                    bday = f"阳历 {format_solar(*parse_solar(r['solar_birthday']))}"
                elif btype == "lunar":
                    bday = f"农历 {r['lunar_birthday']}"
                else:
                    bday = "未填写"
                    missing += 1
                table_rows.append([
                    r["id"], r["employee_no"] or "-", r["name"], r["gender"] or "-",
                    _clip(r["department"] or "-", 26), _clip(r["position"] or "-", 18),
                    "阳历" if btype == "solar" else ("农历" if btype == "lunar" else "-"),
                    bday, r["status"],
                ])
            scope = "全部员工" if args.all_status else "在职员工"
            print(_render_table(
                ["ID", "工号", "姓名", "性别", "部门", "职务", "类型", "生日", "状态"],
                table_rows, right_cols={0},
            ))
            print(f"\n共 {len(rows)} 人（{scope}）；其中 {missing} 人未填写生日。" if rows else f"没有符合条件的员工（{scope}）。")
            return 0

        month = int(month_arg) if month_arg is not None else today.month
        items = build_month_roster(
            conn, year, month,
            include_left=args.all_status,
            leap_policy=args.leap_day_policy,
            birthday_type=args.type,
            department=args.dept,
            keyword=args.keyword,
        )
        if not items:
            print(f"{year}年{month}月 没有符合条件的员工过生日。")
            return 0
        print(_item_table(items))
        n_lunar = sum(1 for it in items if it.birthday_type == "lunar")
        scope = "含离职" if args.all_status else "在职"
        print(
            f"\n{year}年{month}月 共 {len(items)} 人生日（{scope}）："
            f"阳历 {len(items) - n_lunar} 人，农历 {n_lunar} 人。"
        )
    finally:
        conn.close()
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    try:
        today = date.today()
        year = args.year or today.year
        month = args.month or today.month
        items = build_month_roster(
            conn, year, month,
            include_left=args.all_status,
            leap_policy=args.leap_day_policy,
            birthday_type=args.type,
            department=args.dept,
            keyword=args.keyword,
        )
    finally:
        conn.close()

    if args.out:
        out_path = Path(args.out)
        if out_path.is_dir():
            out_path = out_path / f"{year}年{month:02d}月员工生日提醒名单.xlsx"
    else:
        out_path = PROJECT_ROOT / "output" / f"{year}年{month:02d}月员工生日提醒名单.xlsx"

    path = export_month_roster(items, year, month, out_path, include_left=args.all_status)
    scope = "含离职" if args.all_status else "在职"
    print(f"[成功] 已导出 {year}年{month}月生日名单（{scope}，共 {len(items)} 人）：{path}")
    if items:
        lunar_count = sum(1 for it in items if it.birthday_type == "lunar")
        print(f"阳历 {len(items) - lunar_count} 人，农历 {lunar_count} 人：")
        for it in items:
            tag = it.entered_text if it.birthday_type == "lunar" else f"阳历 {it.entered_text}"
            print(f"  - {it.solar_date.isoformat()}（{it.weekday}） {it.name}  {tag}  {it.department}")
    return 0


# --------------------------------------------------------------------------- #
# 参数解析
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--db", default=str(default_db()), help="SQLite 数据库路径（默认 data/birthday.db）")

    parser = argparse.ArgumentParser(
        prog="birthday",
        description="员工月度生日提醒工具：阳历/农历生日录入、农历换算、查询与 Excel 导出",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", parents=[common], help="初始化数据库")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("import", parents=[common], help="从花名册 Excel 导入/更新员工")
    p.add_argument("file", help="花名册 .xlsx 路径")
    p.add_argument("--sheet", help="工作表名称（默认第一个工作表）")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("add", parents=[common], help="新增员工（阳历、农历二选一）")
    p.add_argument("--no", dest="employee_no", default="", help="工号，如 J0001")
    p.add_argument("--name", required=True, help="姓名")
    p.add_argument("--gender", help="性别")
    p.add_argument("--dept", dest="department", help="部门")
    p.add_argument("--position", help="职务")
    p.add_argument("--solar", help="阳历生日，如 1990-06-19 或 06-19")
    p.add_argument("--lunar", help="农历生日，如 六月二十九、闰四月初八、6-29")
    p.add_argument("--hire-date", help="入职日期 YYYY-MM-DD（默认今天）")
    p.add_argument("--remark", help="备注")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("update", parents=[common], help="修改员工信息或生日（生日修改会留痕）")
    p.add_argument("emp_id", type=int, help="员工 ID（可用 list 命令查看）")
    p.add_argument("--solar", help="改为阳历生日")
    p.add_argument("--lunar", help="改为农历生日")
    p.add_argument("--name", help="姓名")
    p.add_argument("--gender", help="性别")
    p.add_argument("--dept", dest="department", help="部门")
    p.add_argument("--position", help="职务")
    p.add_argument("--reason", default="手工修改", help="修改原因，默认“手工修改”")
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("leave", parents=[common], help="办理离职（离职后不再出现在月度提醒中）")
    p.add_argument("emp_id", type=int, help="员工 ID")
    p.add_argument("--date", help="离职日期 YYYY-MM-DD（默认今天）")
    p.add_argument("--reason", default="员工离职", help="原因")
    p.set_defaults(func=cmd_leave)

    p = sub.add_parser("rehire", parents=[common], help="离职员工复职")
    p.add_argument("emp_id", type=int, help="员工 ID")
    p.add_argument("--date", help="复职入职日期 YYYY-MM-DD（默认今天）")
    p.add_argument("--reason", default="员工复职", help="原因")
    p.set_defaults(func=cmd_rehire)

    p = sub.add_parser("history", parents=[common], help="查看员工档案与变更记录")
    p.add_argument("emp_id", type=int, help="员工 ID")
    p.set_defaults(func=cmd_history)

    p = sub.add_parser("list", parents=[common], help="查询生日名单（默认当年当月在职员工）")
    p.add_argument("--year", type=int, help="公历年份（默认今年）")
    p.add_argument("--month", help="月份 1~12（默认本月）；传 all 查看全部员工档案")
    p.add_argument("--all-status", action="store_true", help="包含离职员工")
    p.add_argument("--type", choices=["solar", "lunar"], help="只查看阳历或农历生日")
    p.add_argument("--dept", help="部门关键字筛选")
    p.add_argument("--keyword", help="姓名或工号关键字筛选")
    p.add_argument(
        "--leap-day-policy", choices=["feb28", "mar01"], default="feb28",
        help="平年 2 月 29 日生日的处理（默认按 2 月 28 日）",
    )
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("export", parents=[common], help="导出当月生日提醒名单 Excel")
    p.add_argument("--year", type=int, help="公历年份（默认今年）")
    p.add_argument("--month", type=int, help="月份 1~12（默认本月）")
    p.add_argument("--out", help="输出文件路径或目录（默认 output/）")
    p.add_argument("--all-status", action="store_true", help="包含离职员工")
    p.add_argument("--type", choices=["solar", "lunar"], help="只导出阳历或农历生日")
    p.add_argument("--dept", help="部门关键字筛选")
    p.add_argument("--keyword", help="姓名或工号关键字筛选")
    p.add_argument(
        "--leap-day-policy", choices=["feb28", "mar01"], default="feb28",
        help="平年 2 月 29 日生日的处理（默认按 2 月 28 日）",
    )
    p.set_defaults(func=cmd_export)

    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError, sqlite3.Error) as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
