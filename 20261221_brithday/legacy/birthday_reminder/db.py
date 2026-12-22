# -*- coding: utf-8 -*-
"""SQLite 数据访问层：员工档案、生日变更日志、月度生日名单计算。"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from .birthdays import (
    days_text,
    format_solar,
    solar_display,
    solar_occurrence,
    solar_to_md,
    weekday_cn,
)
from .lunar import LunarDate, lunar_to_solar_in_year, parse_lunar

SCHEMA = """
CREATE TABLE IF NOT EXISTS employees (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_no     TEXT NOT NULL DEFAULT '',
    name            TEXT NOT NULL,
    gender          TEXT NOT NULL DEFAULT '',
    department      TEXT NOT NULL DEFAULT '',
    position        TEXT NOT NULL DEFAULT '',
    birthday_type   TEXT CHECK (birthday_type IN ('solar', 'lunar') OR birthday_type IS NULL),
    solar_birthday  TEXT,              -- MM-DD，仅保留月日
    lunar_birthday  TEXT,              -- 规范农历文本，如 六月二十九 / 闰四月初八
    status          TEXT NOT NULL DEFAULT '在职' CHECK (status IN ('在职', '离职')),
    hire_date       TEXT,
    leave_date      TEXT,
    remark          TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    UNIQUE (employee_no, name)         -- 花名册存在同工号不同人，故用 工号+姓名 唯一
);

CREATE TABLE IF NOT EXISTS change_logs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id   INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    change_type   TEXT NOT NULL,       -- 入职 / 生日修改 / 离职 / 复职 / 信息修改
    field_name    TEXT NOT NULL DEFAULT '',
    old_value     TEXT NOT NULL DEFAULT '',
    new_value     TEXT NOT NULL DEFAULT '',
    reason        TEXT NOT NULL DEFAULT '',
    changed_at    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_employees_status ON employees(status);
CREATE INDEX IF NOT EXISTS idx_logs_employee ON change_logs(employee_id);
"""

PROFILE_FIELDS = {
    "name": ("姓名", "name"),
    "gender": ("性别", "gender"),
    "department": ("部门", "department"),
    "position": ("职务", "position"),
    "hire_date": ("入职日期", "hire_date"),
}


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def get_employee(conn: sqlite3.Connection, emp_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM employees WHERE id = ?", (emp_id,)).fetchone()


def require_employee(conn: sqlite3.Connection, emp_id: int) -> sqlite3.Row:
    row = get_employee(conn, emp_id)
    if row is None:
        raise ValueError(f"未找到编号为 {emp_id} 的员工")
    return row


def find_employee(
    conn: sqlite3.Connection, employee_no: str, name: str
) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM employees WHERE employee_no = ? AND name = ?",
        (employee_no, name),
    ).fetchone()


def employee_label(row: sqlite3.Row) -> str:
    no = row["employee_no"] or "无工号"
    return f"{row['name']}（{no}，ID={row['id']}）"


def describe_birthday(
    birthday_type: str | None, solar_birthday: str | None, lunar_birthday: str | None
) -> str:
    if birthday_type == "solar" and solar_birthday:
        return f"阳历 {solar_display(solar_birthday)}"
    if birthday_type == "lunar" and lunar_birthday:
        return f"农历 {lunar_birthday}"
    return "未填写"


def log_change(
    conn: sqlite3.Connection,
    employee_id: int,
    change_type: str,
    field_name: str = "",
    old_value: str = "",
    new_value: str = "",
    reason: str = "",
) -> None:
    conn.execute(
        """INSERT INTO change_logs
           (employee_id, change_type, field_name, old_value, new_value, reason, changed_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (employee_id, change_type, field_name, old_value or "", new_value or "", reason or "", now_str()),
    )


def create_employee(
    conn: sqlite3.Connection,
    *,
    employee_no: str = "",
    name: str,
    gender: str = "",
    department: str = "",
    position: str = "",
    birthday_type: str | None = None,
    solar_birthday: str | None = None,
    lunar_birthday: str | None = None,
    status: str = "在职",
    hire_date: str | None = None,
    leave_date: str | None = None,
    remark: str = "",
    reason: str = "新员工入职",
) -> int:
    """新增员工。生日允许为空（如花名册中未填写生日的人员），但两者不能同时填写。"""
    name = (name or "").strip()
    if not name:
        raise ValueError("姓名不能为空")
    if status not in ("在职", "离职"):
        raise ValueError("状态只能为 在职 / 离职")
    if birthday_type == "solar":
        if not solar_birthday:
            raise ValueError("阳历生日不能为空")
        if lunar_birthday:
            raise ValueError("阳历生日和农历生日只能填写一个")
        lunar_birthday = None
    elif birthday_type == "lunar":
        if not lunar_birthday:
            raise ValueError("农历生日不能为空")
        if solar_birthday:
            raise ValueError("阳历生日和农历生日只能填写一个")
        solar_birthday = None
    else:
        if solar_birthday or lunar_birthday:
            raise ValueError("填写了生日却未指定生日类型")
        birthday_type = None

    now = now_str()
    hire_date = hire_date or date.today().isoformat()
    if status == "在职":
        leave_date = None
    elif not leave_date:
        leave_date = date.today().isoformat()

    try:
        cur = conn.execute(
            """INSERT INTO employees
               (employee_no, name, gender, department, position, birthday_type,
                solar_birthday, lunar_birthday, status, hire_date, leave_date,
                remark, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                (employee_no or "").strip(), name, (gender or "").strip(),
                (department or "").strip(), (position or "").strip(), birthday_type,
                solar_birthday, lunar_birthday, status, hire_date, leave_date,
                (remark or "").strip(), now, now,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"已存在相同工号和姓名的员工：{name}（{employee_no or '无工号'}）") from exc
    emp_id = int(cur.lastrowid)
    log_change(conn, emp_id, "入职", "状态", "", status, reason)
    return emp_id


def update_birthday(
    conn: sqlite3.Connection,
    emp_id: int,
    birthday_type: str,
    value: str,
    reason: str = "手工修改",
) -> bool:
    """修改生日；只允许保留阳历或农历中的一种。返回是否发生变化。"""
    row = require_employee(conn, emp_id)
    if birthday_type == "solar":
        month, day = solar_to_md(value)
        new_solar, new_lunar, new_val = format_solar(month, day), None, format_solar(month, day)
        new_desc = f"阳历 {solar_display(new_val)}"
    elif birthday_type == "lunar":
        lunar = parse_lunar(value)
        new_solar, new_lunar, new_val = None, lunar.canonical, lunar.canonical
        new_desc = f"农历 {new_lunar}"
    else:
        raise ValueError("生日类型只能为 solar 或 lunar")

    old_desc = describe_birthday(row["birthday_type"], row["solar_birthday"], row["lunar_birthday"])
    old_val = row["solar_birthday"] if birthday_type == "solar" else row["lunar_birthday"]
    if row["birthday_type"] == birthday_type and old_val == new_val:
        return False

    conn.execute(
        """UPDATE employees
           SET birthday_type = ?, solar_birthday = ?, lunar_birthday = ?, updated_at = ?
           WHERE id = ?""",
        (birthday_type, new_solar, new_lunar, now_str(), emp_id),
    )
    log_change(conn, emp_id, "生日修改", "生日", old_desc, new_desc, reason)
    return True


def update_profile(
    conn: sqlite3.Connection,
    emp_id: int,
    fields: dict[str, str],
    reason: str = "手工修改",
) -> int:
    """更新基础信息（不允许修改生日与状态）。返回变更字段数。"""
    row = require_employee(conn, emp_id)
    changed = 0
    for key, value in fields.items():
        if key not in PROFILE_FIELDS or value is None:
            continue
        label, column = PROFILE_FIELDS[key]
        new_value = str(value).strip()
        old_value = (row[column] or "").strip()
        if new_value == old_value:
            continue
        try:
            conn.execute(
                f"UPDATE employees SET {column} = ?, updated_at = ? WHERE id = ?",
                (new_value, now_str(), emp_id),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"更新失败：工号与姓名组合已存在（{new_value}）") from exc
        log_change(conn, emp_id, "信息修改", label, old_value, new_value, reason)
        changed += 1
    return changed


def leave_employee(
    conn: sqlite3.Connection, emp_id: int, leave_date: str, reason: str = "员工离职"
) -> None:
    row = require_employee(conn, emp_id)
    if row["status"] == "离职":
        raise ValueError(f"{employee_label(row)} 已经是离职状态")
    conn.execute(
        """UPDATE employees
           SET status = '离职', leave_date = ?, updated_at = ?
           WHERE id = ?""",
        (leave_date, now_str(), emp_id),
    )
    log_change(conn, emp_id, "离职", "状态", "在职", f"离职（离职日期 {leave_date}）", reason)


def rehire_employee(
    conn: sqlite3.Connection, emp_id: int, hire_date: str, reason: str = "员工复职"
) -> None:
    row = require_employee(conn, emp_id)
    if row["status"] == "在职":
        raise ValueError(f"{employee_label(row)} 已是在职状态")
    conn.execute(
        """UPDATE employees
           SET status = '在职', leave_date = NULL, hire_date = ?, updated_at = ?
           WHERE id = ?""",
        (hire_date, now_str(), emp_id),
    )
    log_change(conn, emp_id, "复职", "状态", "离职", f"在职（入职日期 {hire_date}）", reason)


def get_history(conn: sqlite3.Connection, emp_id: int) -> list[sqlite3.Row]:
    require_employee(conn, emp_id)
    return conn.execute(
        "SELECT * FROM change_logs WHERE employee_id = ? ORDER BY id",
        (emp_id,),
    ).fetchall()


@dataclass
class BirthdayItem:
    """月度生日名单中的一行。"""

    emp_id: int
    employee_no: str
    name: str
    gender: str
    department: str
    position: str
    status: str
    birthday_type: str            # solar / lunar
    type_label: str               # 阳历 / 农历
    entered_text: str             # 生日（录入）
    solar_date: date              # 对应阳历日期
    weekday: str
    days_text: str
    remark: str


def build_month_roster(
    conn: sqlite3.Connection,
    year: int,
    month: int,
    *,
    include_left: bool = False,
    leap_policy: str = "feb28",
    birthday_type: str | None = None,
    department: str | None = None,
    keyword: str | None = None,
    today: date | None = None,
) -> list[BirthdayItem]:
    """生成指定公历年月的生日名单（默认仅在职）。"""
    if not 1 <= month <= 12:
        raise ValueError("月份必须在 1~12 之间")
    if leap_policy not in ("feb28", "mar01"):
        raise ValueError("leap_policy 只能为 feb28 或 mar01")

    sql = "SELECT * FROM employees"
    params: list[object] = []
    if not include_left:
        sql += " WHERE status = '在职'"
    if birthday_type:
        sql += (" AND " if " WHERE " in sql else " WHERE ") + "birthday_type = ?"
        params.append(birthday_type)
    rows = conn.execute(sql + " ORDER BY id", params).fetchall()

    today = today or date.today()
    items: list[BirthdayItem] = []
    kw = (keyword or "").strip().lower()
    dept_kw = (department or "").strip()

    for row in rows:
        if dept_kw and dept_kw not in (row["department"] or ""):
            continue
        if kw and kw not in (row["name"] or "").lower() and kw not in (row["employee_no"] or "").lower():
            continue

        btype = row["birthday_type"]
        if btype == "solar" and row["solar_birthday"]:
            m, d = solar_to_md(row["solar_birthday"])
            if m != month:
                continue
            occ = solar_occurrence(m, d, year, leap_policy)
            entered_text = f"{m}月{d}日"
            remark = occ.remark
            type_label = "阳历"
        elif btype == "lunar" and row["lunar_birthday"]:
            lunar = parse_lunar(row["lunar_birthday"])
            try:
                occ = lunar_to_solar_in_year(lunar, year)
            except ValueError as exc:
                raise ValueError(
                    f"员工 {row['name']}（{row['employee_no'] or '无工号'}）农历生日换算失败：{exc}"
                ) from exc
            if occ.solar_date.month != month:
                continue
            entered_text = lunar.display
            remark = f"农历生日已换算为{year}年阳历"
            if occ.remark:
                remark += f"；{occ.remark}"
            type_label = "农历"
        else:
            continue

        items.append(
            BirthdayItem(
                emp_id=row["id"],
                employee_no=row["employee_no"] or "",
                name=row["name"],
                gender=row["gender"] or "",
                department=row["department"] or "",
                position=row["position"] or "",
                status=row["status"],
                birthday_type=btype,
                type_label=type_label,
                entered_text=entered_text,
                solar_date=occ.solar_date,
                weekday=weekday_cn(occ.solar_date),
                days_text=days_text(occ.solar_date, today),
                remark=remark,
            )
        )

    items.sort(key=lambda it: (it.solar_date, it.employee_no, it.name))
    return items


def list_employees(
    conn: sqlite3.Connection,
    *,
    status: str | None = "在职",
    birthday_type: str | None = None,
    department: str | None = None,
    keyword: str | None = None,
) -> list[sqlite3.Row]:
    sql = "SELECT * FROM employees"
    where: list[str] = []
    params: list[object] = []
    if status:
        where.append("status = ?")
        params.append(status)
    if birthday_type:
        where.append("birthday_type = ?")
        params.append(birthday_type)
    if where:
        sql += " WHERE " + " AND ".join(where)
    rows = conn.execute(sql + " ORDER BY id", params).fetchall()
    kw = (keyword or "").strip().lower()
    dept_kw = (department or "").strip()
    result = []
    for row in rows:
        if dept_kw and dept_kw not in (row["department"] or ""):
            continue
        if kw and kw not in (row["name"] or "").lower() and kw not in (row["employee_no"] or "").lower():
            continue
        result.append(row)
    return result
