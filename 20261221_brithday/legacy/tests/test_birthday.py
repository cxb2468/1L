# -*- coding: utf-8 -*-
"""核心逻辑测试：农历解析/换算、阳历解析、导入、变更留痕、离职过滤、导出与 CLI。"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpyxl import Workbook, load_workbook

from birthday_reminder.birthdays import (
    format_solar,
    parse_solar,
    solar_occurrence,
)
from birthday_reminder.db import (
    build_month_roster,
    connect,
    create_employee,
    find_employee,
    get_history,
    leave_employee,
    rehire_employee,
    require_employee,
    update_birthday,
    update_profile,
)
from birthday_reminder.exporter import export_month_roster
from birthday_reminder.importer import import_roster
from birthday_reminder.lunar import lunar_to_solar_in_year, parse_lunar


class LunarParsingTests(unittest.TestCase):
    def test_canonical_forms(self):
        self.assertEqual(parse_lunar("六月二十九").canonical, "六月二十九")
        self.assertEqual(parse_lunar(" 十月初九 ").canonical, "十月初九")
        self.assertEqual(parse_lunar("十二月初五").canonical, "腊月初五")
        self.assertEqual(parse_lunar("十一月十五").canonical, "冬月十五")
        self.assertEqual(parse_lunar("正月初一").canonical, "正月初一")
        self.assertEqual(parse_lunar("农历闰四月初八").canonical, "闰四月初八")
        self.assertEqual(parse_lunar("6-29").canonical, "六月二十九")
        self.assertEqual(parse_lunar("农历06月29日").canonical, "六月二十九")
        self.assertEqual(parse_lunar("闰4月8").canonical, "闰四月初八")
        self.assertEqual(parse_lunar("6-29").day, 29)

    def test_invalid_forms(self):
        for bad in ("十三月初一", "六月三十一", "六月", "abc", "0-10", "6-0", "闰", "", None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_lunar(bad)


class LunarConversionTests(unittest.TestCase):
    def test_basic_conversion(self):
        self.assertEqual(lunar_to_solar_in_year(parse_lunar("正月初一"), 2026).solar_date, date(2026, 2, 17))
        self.assertEqual(lunar_to_solar_in_year(parse_lunar("六月二十九"), 2026).solar_date, date(2026, 8, 11))

    def test_layue_crosses_gregorian_year(self):
        ld = parse_lunar("腊月二十二")
        self.assertEqual(lunar_to_solar_in_year(ld, 2026).solar_date, date(2026, 2, 9))
        self.assertEqual(lunar_to_solar_in_year(ld, 2027).solar_date, date(2027, 1, 29))

    def test_leap_month_exists_in_target_year(self):
        occ = lunar_to_solar_in_year(parse_lunar("闰六月初一"), 2025)
        self.assertEqual(occ.solar_date, date(2025, 7, 25))
        self.assertEqual(occ.remark, "")

    def test_leap_month_falls_back_when_missing(self):
        occ = lunar_to_solar_in_year(parse_lunar("闰六月初一"), 2026)
        self.assertEqual(occ.solar_date, date(2026, 7, 14))
        self.assertIn("无闰六月", occ.remark)

    def test_lunar_day_30_falls_back_to_29(self):
        occ = lunar_to_solar_in_year(parse_lunar("腊月三十"), 2027)
        self.assertEqual(occ.solar_date, date(2027, 2, 5))
        self.assertIn("无三十", occ.remark)
        self.assertIn("二十九", occ.remark)

    def test_out_of_range_year(self):
        with self.assertRaises(ValueError):
            lunar_to_solar_in_year(parse_lunar("六月初一"), 2200)


class SolarParsingTests(unittest.TestCase):
    def test_parse_variants(self):
        self.assertEqual(parse_solar(datetime(2022, 6, 19)), (6, 19))
        self.assertEqual(parse_solar("2022-06-19"), (6, 19))
        self.assertEqual(parse_solar("1990/6/9"), (6, 9))
        self.assertEqual(parse_solar("01月28日"), (1, 28))
        self.assertEqual(parse_solar("07月13日"), (7, 13))
        self.assertEqual(parse_solar("06-19"), (6, 19))
        self.assertEqual(parse_solar("阳历 1990.6.19"), (6, 19))
        self.assertEqual(format_solar(6, 9), "06-09")

    def test_invalid(self):
        for bad in ("13-01", "02-30", "abc", "", None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_solar(bad)

    def test_feb29_policy(self):
        occ = solar_occurrence(2, 29, 2026)
        self.assertEqual(occ.solar_date, date(2026, 2, 28))
        self.assertIn("2月29", occ.remark)
        self.assertEqual(solar_occurrence(2, 29, 2028).solar_date, date(2028, 2, 29))
        self.assertEqual(solar_occurrence(2, 29, 2026, "mar01").solar_date, date(2026, 3, 1))


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.conn = connect(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.conn.close()

    def test_add_and_query_month(self):
        lunar_id = create_employee(
            self.conn, employee_no="A001", name="李四", gender="女",
            birthday_type="lunar", lunar_birthday="六月二十九",
        )
        create_employee(
            self.conn, employee_no="A002", name="张三",
            birthday_type="solar", solar_birthday="06-19",
        )
        create_employee(
            self.conn, employee_no="A003", name="王五",
            birthday_type="solar", solar_birthday="02-29",
        )
        aug = build_month_roster(self.conn, 2026, 8, today=date(2026, 8, 1))
        names = [it.name for it in aug]
        self.assertIn("李四", names)
        self.assertNotIn("张三", names)
        item = next(it for it in aug if it.name == "李四")
        self.assertEqual(item.solar_date, date(2026, 8, 11))
        self.assertEqual(item.type_label, "农历")
        self.assertEqual(item.entered_text, "农历六月二十九")
        self.assertIn("农历生日已换算为2026年阳历", item.remark)
        self.assertEqual(item.emp_id, lunar_id)

        # 平年 2 月 29 日按 2 月 28 日，闰年按 2 月 29 日
        feb26 = build_month_roster(self.conn, 2026, 2)
        self.assertEqual([it.solar_date for it in feb26 if it.name == "王五"], [date(2026, 2, 28)])
        feb28 = build_month_roster(self.conn, 2028, 2)
        self.assertEqual([it.solar_date for it in feb28 if it.name == "王五"], [date(2028, 2, 29)])

        # 关键词/部门/类型筛选
        self.assertEqual(len(build_month_roster(self.conn, 2026, 8, keyword="李四")), 1)
        self.assertEqual(len(build_month_roster(self.conn, 2026, 8, birthday_type="solar")), 0)

    def test_birthday_update_keeps_single_type_and_logs(self):
        emp_id = create_employee(
            self.conn, employee_no="B001", name="赵六",
            birthday_type="lunar", lunar_birthday="六月初一",
        )
        changed = update_birthday(self.conn, emp_id, "solar", "06-20", "员工更正")
        self.assertTrue(changed)
        row = require_employee(self.conn, emp_id)
        self.assertEqual(row["birthday_type"], "solar")
        self.assertEqual(row["solar_birthday"], "06-20")
        self.assertIsNone(row["lunar_birthday"])
        # 重复设置相同生日不产生日志
        self.assertFalse(update_birthday(self.conn, emp_id, "solar", "06-20", "重复"))
        logs = get_history(self.conn, emp_id)
        birthday_logs = [l for l in logs if l["change_type"] == "生日修改"]
        self.assertEqual(len(birthday_logs), 1)
        self.assertIn("农历 六月初一", birthday_logs[0]["old_value"])
        self.assertEqual(birthday_logs[0]["new_value"], "阳历 6月20日")
        self.assertEqual(birthday_logs[0]["reason"], "员工更正")

    def test_leave_and_rehire_filter(self):
        emp_id = create_employee(
            self.conn, employee_no="C001", name="孙七",
            birthday_type="solar", solar_birthday="08-11",
        )
        self.assertEqual(len(build_month_roster(self.conn, 2026, 8)), 1)
        leave_employee(self.conn, emp_id, "2026-08-01", "正常离职")
        row = require_employee(self.conn, emp_id)
        self.assertEqual(row["status"], "离职")
        self.assertEqual(row["leave_date"], "2026-08-01")
        self.assertEqual(len(build_month_roster(self.conn, 2026, 8)), 0)
        self.assertEqual(len(build_month_roster(self.conn, 2026, 8, include_left=True)), 1)

        with self.assertRaises(ValueError):
            leave_employee(self.conn, emp_id, "2026-08-02")

        rehire_employee(self.conn, emp_id, "2026-09-01", "返聘")
        row = require_employee(self.conn, emp_id)
        self.assertEqual(row["status"], "在职")
        self.assertIsNone(row["leave_date"])
        self.assertEqual(row["hire_date"], "2026-09-01")
        self.assertEqual(len(build_month_roster(self.conn, 2026, 8)), 1)
        types = [l["change_type"] for l in get_history(self.conn, emp_id)]
        self.assertEqual(types, ["入职", "离职", "复职"])

    def test_profile_update_and_duplicate_no(self):
        create_employee(
            self.conn, employee_no="D001", name="同名工号甲",
            birthday_type="solar", solar_birthday="01-01",
        )
        second = create_employee(
            self.conn, employee_no="D001", name="同名工号乙",
            birthday_type="solar", solar_birthday="01-02",
        )
        self.assertIsNotNone(find_employee(self.conn, "D001", "同名工号甲"))
        self.assertIsNotNone(find_employee(self.conn, "D001", "同名工号乙"))
        self.assertEqual(update_profile(self.conn, second, {"department": "新部门"}, "调岗"), 1)
        self.assertEqual(require_employee(self.conn, second)["department"], "新部门")
        with self.assertRaises(ValueError):
            create_employee(
                self.conn, employee_no="D001", name="同名工号甲",
                birthday_type="solar", solar_birthday="01-01",
            )


def _create_roster_xlsx(path: Path, rows: list[list[object]]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "员工数据"
    ws.append(["工号", "姓名", "性别", "阳历生日", "农历生日", "部门", "职务", "状态", "入职日期", "离职日期"])
    for row in rows:
        ws.append(row)
    wb.save(str(path))


class ImportExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tmp_path = Path(self.tmp.name)
        self.conn = connect(self.tmp_path / "test.db")
        self.xlsx = self.tmp_path / "roster.xlsx"
        _create_roster_xlsx(
            self.xlsx,
            [
                ["A001", "张三", "男", datetime(2023, 6, 19), None, "生产部", "作业员", "在职", "2023-01-01", None],
                ["A002", "李四", "女", None, "六月初五", "财务部", "会计", "在职", "2022-05-01", None],
                ["A003", "王五", "男", "07月13日", None, "生产部", "操作工", "离职", "2021-01-01", "2026-11-30"],
                ["A004", "赵六", "男", None, None, "生产部", "外包", "在职", "2025-01-01", None],
                ["A004", "钱七", "女", datetime(2023, 1, 20), None, "总务部", "文员", "在职", "2024-02-01", None],
                ["A005", "错误一", "男", "06-01", "五月初一", "生产部", "", "在职", "2024-01-01", None],
                ["A006", "错误二", "女", None, "六月三十二", "生产部", "", "在职", "2024-01-01", None],
            ],
        )

    def tearDown(self):
        self.conn.close()

    def test_import_then_update_and_export(self):
        report = import_roster(self.conn, self.xlsx)
        self.assertEqual(report.total_rows, 7)
        self.assertEqual(report.inserted, 5)
        self.assertEqual(report.updated, 0)
        self.assertEqual(len(report.errors), 2)
        self.assertEqual(len(report.no_birthday), 1)
        self.assertIn("赵六", report.no_birthday[0])
        self.assertEqual(len(report.duplicate_nos), 1)
        self.assertIn("A004", report.duplicate_nos[0])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0], 5)

        # 7 月：李四（六月初五 -> 2026-07-18）在职；王五已离职不出现
        july = build_month_roster(self.conn, 2026, 7)
        self.assertEqual([it.name for it in july], ["李四"])
        self.assertEqual(july[0].solar_date, date(2026, 7, 18))
        self.assertEqual(july[0].entered_text, "农历六月初五")
        july_all = build_month_roster(self.conn, 2026, 7, include_left=True)
        self.assertEqual({it.name for it in july_all}, {"王五", "李四"})

        # 导出并校验内容
        out = self.tmp_path / "2026年07月生日名单.xlsx"
        export_month_roster(july, 2026, 7, out)
        wb = load_workbook(out)
        ws = wb.active
        self.assertEqual(ws["A1"].value, "2026年7月 员工生日提醒名单")
        self.assertIn("共 1 人", ws["A2"].value)
        self.assertEqual(ws["I3"].value, "生日（录入）")
        self.assertEqual(ws["J3"].value, "2026年对应阳历生日")
        self.assertEqual(ws["C4"].value, "李四")
        self.assertEqual(ws["H4"].value, "农历")
        self.assertEqual(ws["I4"].value, "农历六月初五")
        self.assertEqual(ws["J4"].value.date(), date(2026, 7, 18))
        self.assertIn("农历生日已换算为2026年阳历", ws["M4"].value)
        wb.close()

        # 再次导入：张三改为离职、李四生日改为七月初五；其余无变化
        _create_roster_xlsx(
            self.xlsx,
            [
                ["A001", "张三", "男", datetime(2023, 6, 19), None, "生产部", "作业员", "离职", "2023-01-01", "2026-07-01"],
                ["A002", "李四", "女", None, "七月初五", "财务部", "会计", "在职", "2022-05-01", None],
                ["A003", "王五", "男", "07月13日", None, "生产部", "操作工", "离职", "2021-01-01", "2026-11-30"],
                ["A004", "赵六", "男", None, None, "生产部", "外包", "在职", "2025-01-01", None],
                ["A004", "钱七", "女", datetime(2023, 1, 20), None, "总务部", "文员", "在职", "2024-02-01", None],
            ],
        )
        report2 = import_roster(self.conn, self.xlsx)
        self.assertEqual(report2.inserted, 0)
        self.assertEqual(report2.updated, 2)
        self.assertEqual(report2.unchanged, 3)

        july2 = build_month_roster(self.conn, 2026, 7)
        self.assertEqual(july2, [])
        aug = build_month_roster(self.conn, 2026, 8)
        self.assertEqual([it.name for it in aug], ["李四"])
        self.assertEqual(aug[0].solar_date, date(2026, 8, 17))

        rows = self.conn.execute(
            "SELECT e.name, l.change_type, l.old_value, l.new_value, l.reason "
            "FROM change_logs l JOIN employees e ON e.id = l.employee_id "
            "ORDER BY l.id"
        ).fetchall()
        zhang_leave = [r for r in rows if r["name"] == "张三" and r["change_type"] == "离职"]
        li_change = [r for r in rows if r["name"] == "李四" and r["change_type"] == "生日修改"]
        self.assertEqual(len(zhang_leave), 1)
        self.assertEqual(li_change[0]["new_value"], "农历 七月初五")
        self.assertEqual(li_change[0]["reason"], "花名册导入变更")

        # 未提供生日时再次导入不应清空已有生日
        _create_roster_xlsx(
            self.xlsx,
            [["A002", "李四", "女", None, None, "财务部", "会计", "在职", "2022-05-01", None]],
        )
        report3 = import_roster(self.conn, self.xlsx)
        self.assertEqual(report3.updated, 0)
        li = find_employee(self.conn, "A002", "李四")
        self.assertEqual(li["lunar_birthday"], "七月初五")


class CliTests(unittest.TestCase):
    def test_cli_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db = str(tmp_path / "cli.db")
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            env["BIRTHDAY_DB"] = db

            def run(*args: str) -> subprocess.CompletedProcess:
                return subprocess.run(
                    [sys.executable, str(ROOT / "birthday.py"), *args],
                    capture_output=True, text=True, encoding="utf-8", env=env, cwd=str(ROOT),
                )

            p = run("add", "--no", "T001", "--name", "测试员工", "--lunar", "六月二十九",
                    "--dept", "测试部", "--position", "工程师", "--hire-date", "2024-01-01")
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("已新增员工", p.stdout)

            p = run("list", "--year", "2026", "--month", "8")
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("测试员工", p.stdout)
            self.assertIn("2026-08-11", p.stdout)
            self.assertIn("农历六月二十九", p.stdout)

            # 同时填写阳历和农历应被拒绝
            p = run("add", "--no", "T002", "--name", "非法", "--solar", "06-01", "--lunar", "五月初一")
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("只能填写一个", p.stderr)

            # 修改生日会留痕
            p = run("update", "1", "--solar", "06-19", "--reason", "员工更正")
            self.assertEqual(p.returncode, 0, p.stderr)
            p = run("history", "1")
            self.assertIn("生日修改", p.stdout)
            self.assertIn("农历 六月二十九", p.stdout)
            self.assertIn("阳历 6月19日", p.stdout)

            # 离职后当月名单不再出现，导出仍可用
            p = run("leave", "1", "--date", "2026-08-01", "--reason", "测试离职")
            self.assertEqual(p.returncode, 0, p.stderr)
            p = run("list", "--year", "2026", "--month", "8")
            self.assertNotIn("测试员工", p.stdout)

            p = run("add", "--no", "T003", "--name", "导出测试", "--solar", "08-15")
            self.assertEqual(p.returncode, 0, p.stderr)
            out = tmp_path / "out.xlsx"
            p = run("export", "--year", "2026", "--month", "8", "--out", str(out))
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertTrue(out.exists())
            self.assertIn("导出测试", p.stdout)

            p = run("list", "--month", "all", "--all-status")
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("共 2 人", p.stdout)
            self.assertIn("离职", p.stdout)


@unittest.skipUnless(
    Path(r"D:\OneDrive\Desktop\在职花名册-员工生日.xlsx").exists(),
    "真实花名册不在本机",
)
class RealRosterTests(unittest.TestCase):
    def test_import_real_roster(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn = connect(Path(tmp) / "real.db")
            try:
                report = import_roster(conn, r"D:\OneDrive\Desktop\在职花名册-员工生日.xlsx")
                self.assertEqual(report.total_rows, 202)
                self.assertEqual(report.inserted, 202)
                self.assertEqual(len(report.errors), 0)
                self.assertEqual(len(report.no_birthday), 4)
                self.assertEqual(len(report.duplicate_nos), 1)
                counts = dict(conn.execute(
                    "SELECT birthday_type, COUNT(*) FROM employees GROUP BY birthday_type"
                ).fetchall())
                self.assertEqual(counts, {"solar": 134, "lunar": 64, None: 4})
                zhang = find_employee(conn, "Z0492", "张守林")
                self.assertEqual(zhang["solar_birthday"], "01-28")
                ding = find_employee(conn, "Z0003临", "丁荷玉")
                self.assertEqual(ding["lunar_birthday"], "六月二十九")
                dup = conn.execute("SELECT COUNT(*) FROM employees WHERE employee_no = 'Z0457'").fetchone()[0]
                self.assertEqual(dup, 2)
                aug = build_month_roster(conn, 2026, 8)
                self.assertEqual(len(aug), 23)
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
