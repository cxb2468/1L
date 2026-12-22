#  Fangdi 二手房源采集说明

基于 **iv8 补环境** 破解 [网上房地产（fangdi.com.cn）](https://www.fangdi.com.cn) 的**瑞数（Rivers）反爬**，采集上海市**二手房源挂牌数据**，并支持批量翻页、结构化落地 JSON / CSV。

---

## 一、采集的是什么

| 项目 | 说明 |
|------|------|
| **数据来源** | 网上房地产 `https://www.fangdi.com.cn`（上海市官方房地产交易平台） |
| **采集对象** | 二手房源挂牌列表 |
| **数据接口** | `POST https://www.fangdi.com.cn/oldhouse/selectOldHouse.action` |
| **数据规模** | 全量约 **284,845 条 / 28,485 页**（按区县拆分，如黄浦区 7,305 条 / 731 页） |

### 采集字段

每条房源记录包含以下字段（来自接口返回的 `htmlView` 表格）：

| 字段 | 含义 | 示例 |
|------|------|------|
| `district` | 所在区域 | 黄浦区 |
| `location` | 房屋坐落 | 人民路777弄 |
| `house_type` | 房型 | 三室二厅 |
| `orientation` | 朝向 | 南 |
| `total_floor` | 总楼层 | 33 |
| `area` | 面积（㎡） | 114.8500 |
| `detail_id` | 房源详情 ID | 52c0c980077ec59d7e4078db07b89507 |
| `detail_url` | 详情页完整链接 | https://www.fangdi.com.cn/old_house/old_house_list_detail.html?id=... |
| `page` | 来源页码 | 1 |

---

## 二、反爬机制（瑞数两阶段）

目标站使用**瑞数动态防护**，分两个阶段，本项目用 iv8（V8 引擎补环境）逐一绕过：

```
第一阶段：拿页面
  GET old_house.html  ──412──►  拦截页(含 $_ts + 外联JS 8WwVutQAyu6q...)
        │  iv8 执行反爬 JS
        ▼
  生成动态 cookie (UA1L1zGonajvO)  ──携带重试──►  200 真实页面

第二阶段：拿接口数据
  200 页面里藏着【第二套瑞数挑战】(新的 $_ts + 外联JS jNafbsZdWo4R...)
        │  iv8 执行第二套 JS → hook 住 XMLHttpRequest
        ▼
  new XHR 打 selectOldHouse.action 时，瑞数重写请求，追加：
        • 瑞数后缀(URL)：?XJlCTRRM=<动态签名>
        • 请求头后缀：新生成的动态 cookie (UA1L1zGonajvP)
        │  提取后缀 + cookie，Python 立即重放
        ▼
  200 + 真实房源 JSON 数据
```

**关键点**：瑞数后缀 `XJlCTRRM` 是**时间/会话绑定**的，每次请求都需在 iv8 里现生成、瞬时重放，不能缓存复用。签名只与请求路径有关，与 POST body 无关，因此同一套逻辑适配所有 `.action` 接口。

---

## 三、文件结构

| 文件 | 作用 |
|------|------|
| **`fangdi_api.py`** | ⭐ **核心库**：可复用签名器 `FangdiRuishu`，封装两阶段补环境 + 任意接口签名 |
| **`fangdi_batch.py`** | ⭐ **批量采集**：自动翻页、解析表格、落地 JSON/CSV（日常使用入口） |
| `fangdi_iv8.py` | 第一阶段演示：412 → 生成 cookie → 200 页面 |
| `fangdi_stage2.py` | 第二阶段演示：单次签名验证 `selectOldHouse.action` |
| `skill.md` | iv8 补环境教程（参考） |
| `house_data.json` / `house_data.csv` | 采集结果样例 |

---

## 四、环境准备

```bash
# 依赖：Python 3.8–3.14，安装 iv8 与 requests
pip install iv8 requests
```

> ⚠️ **多解释器注意**：若终端报 `No module named 'iv8'`，说明当前 `python` 不是装了 iv8 的那个解释器。请确认 `python -c "import iv8"` 能成功，或直接用已装好 iv8 的解释器运行。

验证环境：

```bash
python -c "import iv8, requests; print('ok')"
```

---

## 五、使用方法

### 5.1 批量采集（推荐入口）

```bash
# 默认：全量前 3 页
python fangdi_batch.py

# 指定区县 + 页数
python fangdi_batch.py --district 黄浦区 --pages 5

# 抓完某个区县的所有页（如黄浦区 731 页）
python fangdi_batch.py --district 黄浦区 --pages 0

# 自定义输出路径、翻页间隔
python fangdi_batch.py --district 徐汇区 --pages 10 --delay 0.8 --json out.json --csv out.csv

# 附加过滤条件（可重复 --param）
python fangdi_batch.py --district 黄浦区 --param houseType=xxx --param area=yyy --pages 3
```

**命令行参数**

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--district` | 区县名称（自动经 `getDic.action` 换成 code），不填=全量 | 无 |
| `--pages` | 最多抓取页数，`0` = 抓完所有页 | 3 |
| `--delay` | 每页之间的间隔秒数（降低风控概率） | 0.5 |
| `--json` | JSON 输出路径 | house_data.json |
| `--csv` | CSV 输出路径（utf-8-sig，Excel 中文不乱码） | house_data.csv |
| `--param K=V` | 附加过滤参数，可重复 | 无 |

### 5.2 作为库调用（自定义逻辑）

```python
from fangdi_api import FangdiRuishu

with FangdiRuishu() as fd:
    # 获取区县字典 {名称: code}
    districts = fd.get_districts()          # {'黄浦区': '27d3af3bd45acf5e', ...}

    # 查询房源（返回 requests.Response + 签名URL）
    resp, signed_url = fd.select_old_house(page=1, district=districts['黄浦区'])
    html_view = resp.json()['htmlView']     # 房源表格 HTML

    # 也可签名任意其它 .action 接口
    resp, _ = fd.call('POST', '/oldhouse/getSaleHouse.action')
```

`FangdiRuishu` 主要方法：

| 方法 | 说明 |
|------|------|
| `bootstrap()` | 完成两阶段补环境，常驻一个已 hook XHR 的 iv8 上下文（`with` 会自动调用） |
| `sign(method, path, body)` | 在 iv8 里 new XHR，返回瑞数重写后的签名请求信息 |
| `call(method, path, data)` | 签名 + 同步动态 cookie + 立即用 Python 重放，返回 `(response, signed_url)` |
| `get_districts()` | 获取区县字典 `{名称: code}` |
| `select_old_house(page, **filters)` | 查询二手房源，支持分页与过滤 |

---

## 六、数据格式样例

### JSON（`house_data.json`）

```json
[
  {
    "district": "黄浦区",
    "location": "人民路777弄",
    "house_type": "",
    "orientation": "南",
    "total_floor": "33",
    "area": "114.8500",
    "detail_id": "52c0c980077ec59d7e4078db07b89507",
    "detail_url": "https://www.fangdi.com.cn/old_house/old_house_list_detail.html?id=52c0c980077ec59d7e4078db07b89507",
    "page": 1
  }
]
```

### CSV（`house_data.csv`）

```csv
district,location,house_type,orientation,total_floor,area,detail_id,detail_url,page
黄浦区,人民路777弄,,南,33,114.8500,52c0c980077ec59d7e4078db07b89507,https://www.fangdi.com.cn/old_house/old_house_list_detail.html?id=52c0c980077ec59d7e4078db07b89507,1
```

---

## 七、区县代码表

`--district` 传中文名称即可，脚本会自动解析为对应 code（下表为参考，实际以运行时 `get_districts()` 为准）：

| 区县 | code | 区县 | code |
|------|------|------|------|
| 黄浦区 | 27d3af3bd45acf5e | 闵行区 | e5cf885d0ef25e94 |
| 徐汇区 | 53c7b05ea45cf006 | 嘉定区 | d095fa89de83a452 |
| 长宁区 | c25cb8e534080b41 | 浦东新区 | 5391be55e75e5506 |
| 静安区 | 3e9d0ed5cf865b9b | 奉贤区 | 45c69c52e212e98d |
| 普陀区 | 9999a061b2bf2968 | 松江区 | c3a04b33d3238385 |
| 虹口区 | e153da3d0ca1946e | 金山区 | 1c1f50e015c71814 |
| 杨浦区 | 5560708b21685990 | 青浦区 | ef8c008816798859 |
| 宝山区 | 2385fa574f10a564 | 崇明区 | d6ff877c62587d67 |

---

## 八、查询过滤参数

`select_old_house()` / `--param` 支持的过滤字段（对应站点搜索表单）：

| 参数 | 含义 |
|------|------|
| `district` | 所在区域（区县 code） |
| `region` | 板块/区域细分 |
| `area` | 面积范围 |
| `price` | 房屋总价范围 |
| `time` | 挂牌时间 |
| `houseType` | 房屋类型 |
| `location` | 房屋坐落（关键字） |
| `blockName` | 小区名称 |
| `listingNo` | 挂牌编号 |
| `verifyNo` | 核验编号 |
| `currentPage` | 页码（由 `page` 参数控制） |

---

## 九、注意事项

1. **签名时效**：瑞数后缀与时间/会话绑定，脚本已做到「生成即重放」，请勿手动缓存复用旧后缀。
2. **风控与频率**：全量数据近 28 万条，建议**按区县分批**采集并设置 `--delay`（如 0.5~1s）。若出现 412/413，脚本会自动退避重试；持续失败请降低频率或更换 IP。
3. **解释器一致性**：确保运行脚本的 Python 解释器已安装 `iv8`（见第四节）。
4. **合规使用**：本项目仅用于技术研究与学习，请遵守目标网站的服务条款及相关法律法规，合理控制采集频率，勿用于商业用途或造成服务端压力。

---

## 十、快速验证

```bash
# 跑一遍最小示例，确认能拿到 200 与数据
python fangdi_batch.py --district 黄浦区 --pages 1
```

预期输出：

```
[2] 第二阶段页面 status=200
[3] 第二阶段环境就绪（XHR 已被瑞数 hook）
    POST /oldhouse/getDic.action -> 200 ...
[filter] 区县 黄浦区 -> code 27d3af3bd45acf5e
    POST /oldhouse/selectOldHouse.action -> 200 ...
[page 1] +10 条 (累计 10)，总页数 731，总记录 7305
[DONE] 共抓取 10 条 -> house_data.json / house_data.csv
```
