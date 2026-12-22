# -*- coding: utf-8 -*-
"""
fangdi.com.cn 二手房源 —— 批量翻页抓取（落地 JSON / CSV）
================================================================
基于 fangdi_api.FangdiRuishu 签名器：每翻一页都现签一个瑞数后缀，
解析 selectOldHouse.action 返回的 htmlView 表格，汇总为结构化记录。

用法示例：
    python fangdi_batch.py                          # 默认：全量前 3 页
    python fangdi_batch.py --district 黄浦区 --pages 5
    python fangdi_batch.py --district 徐汇区 --pages 0   # 0 = 抓完该区县所有页
    python fangdi_batch.py --pages 10 --delay 0.8 --json out.json --csv out.csv
    python fangdi_batch.py --param houseType=xxx --param area=yyy --pages 3
"""
import console_fix
import re
import csv
import json
import time
import argparse

from fangdi_api import FangdiRuishu, BASE

# htmlView 表格 7 列 -> 字段名
COLUMNS = ["district", "location", "house_type", "orientation", "total_floor", "area"]


def parse_house_table(html_view):
    """从 htmlView 的 <table> 解析房源记录（跳过表头行）。"""
    records = []
    # 数据行带 onclick，表头行没有，用此区分
    for row in re.findall(r"<tr[^>]*onclick=[^>]*>(.*?)</tr>", html_view, re.S):
        cells = [re.sub(r"<[^>]+>", "", td).strip()
                 for td in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) < len(COLUMNS):
            continue
        rec = {col: cells[i] for i, col in enumerate(COLUMNS)}
        idm = re.search(r"detail\.html\?id=([A-Za-z0-9]+)", row)
        rec["detail_id"] = idm.group(1) if idm else ""
        rec["detail_url"] = (f"{BASE}/old_house/old_house_list_detail.html?id={rec['detail_id']}"
                             if rec["detail_id"] else "")
        records.append(rec)
    return records


def parse_paging(html_view):
    """解析总记录数 / 总页数。"""
    rc = re.search(r'id="RecordCount"[^>]*value="(\d+)"', html_view)
    pc = re.search(r'id="PageCount"[^>]*value="(\d+)"', html_view)
    return (int(rc.group(1)) if rc else None,
            int(pc.group(1)) if pc else None)


def fetch_page(fd, page, filters, retries=3):
    """抓单页，带重试（应对偶发 412/413 风控）。返回 (records, total_records, total_pages)。"""
    for attempt in range(1, retries + 1):
        resp, _signed = fd.select_old_house(page=page, **filters)
        if resp.status_code == 200:
            try:
                html_view = resp.json().get("htmlView", "")
            except Exception:
                html_view = resp.text
            recs = parse_house_table(html_view)
            total_rc, total_pc = parse_paging(html_view)
            return recs, total_rc, total_pc
        # 非 200：退避后重试
        wait = 1.5 * attempt
        print(f"    [warn] page {page} 返回 {resp.status_code}，{wait:.1f}s 后重试({attempt}/{retries})")
        time.sleep(wait)
    raise RuntimeError(f"page {page} 连续 {retries} 次失败")


def batch_scrape(district=None, extra_params=None, max_pages=3,
                 out_json="house_data.json", out_csv="house_data.csv", delay=0.5):
    extra_params = extra_params or {}
    all_records = []
    with FangdiRuishu() as fd:
        filters = dict(extra_params)
        if district:
            districts = fd.get_districts()
            if district not in districts:
                raise SystemExit(f"未知区县 '{district}'，可选: {list(districts.keys())}")
            filters["district"] = districts[district]
            print(f"[filter] 区县 {district} -> code {filters['district']}")

        page, total_pages, total_records = 1, None, None
        while True:
            if max_pages and page > max_pages:
                print(f"[stop] 达到最大页数限制 max_pages={max_pages}")
                break
            if total_pages and page > total_pages:
                print(f"[stop] 已抓完全部 {total_pages} 页")
                break

            recs, total_records, total_pages = fetch_page(fd, page, filters)
            if not recs:
                print(f"[stop] page {page} 无数据，结束")
                break
            for r in recs:
                r["page"] = page
            all_records.extend(recs)
            print(f"[page {page}] +{len(recs)} 条 (累计 {len(all_records)})"
                  f"{'，总页数 ' + str(total_pages) + '，总记录 ' + str(total_records) if total_pages else ''}")

            page += 1
            if delay:
                time.sleep(delay)

    # 落地 JSON
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(all_records, f, ensure_ascii=False, indent=2)
    # 落地 CSV（utf-8-sig 便于 Excel 打开中文）
    if all_records:
        fieldnames = COLUMNS + ["detail_id", "detail_url", "page"]
        with open(out_csv, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(all_records)
    print(f"\n[DONE] 共抓取 {len(all_records)} 条 -> {out_json} / {out_csv}")
    if total_records:
        print(f"       服务端总计: {total_records} 条 / {total_pages} 页")
    return all_records


def main():
    ap = argparse.ArgumentParser(description="fangdi 二手房源批量翻页抓取")
    ap.add_argument("--district", default=None, help="区县名称，如 黄浦区（不填=全量）")
    ap.add_argument("--pages", type=int, default=3, help="最多抓取页数，0=抓完所有页（默认 3）")
    ap.add_argument("--delay", type=float, default=0.5, help="每页间隔秒数（默认 0.5）")
    ap.add_argument("--json", default="house_data.json", help="JSON 输出路径")
    ap.add_argument("--csv", default="house_data.csv", help="CSV 输出路径")
    ap.add_argument("--param", action="append", default=[], metavar="K=V",
                    help="附加过滤参数，可重复，如 --param area=xx --param houseType=yy")
    args = ap.parse_args()

    extra = {}
    for kv in args.param:
        if "=" in kv:
            k, v = kv.split("=", 1)
            extra[k] = v

    batch_scrape(district=args.district, extra_params=extra, max_pages=args.pages,
                 out_json=args.json, out_csv=args.csv, delay=args.delay)


if __name__ == "__main__":
    main()
