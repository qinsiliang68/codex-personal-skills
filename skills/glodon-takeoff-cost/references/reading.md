# 按需读取与回归

## 启动

本机实测 Windows 64 位和 Python 3.11+。GQI4 需要 sqlite3.deserialize；XLSX 用 openpyxl；内部 7z 归档用系统的 archiveint.dll，外部 RAR 或 7z 用已有的 7-Zip。常规读取不启动桌面程序。优先从 load_workspace_dependencies 取得 Python 路径；没有该工具时选择已有且含 openpyxl 的解释器，先检查依赖，不自动安装。

```powershell
$homeDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$scripts = Join-Path $homeDir 'skills/glodon-takeoff-cost/scripts'
$reader = Join-Path $scripts 'glodon.py'
# 将 $py 设为已验证的 python.exe 绝对路径，$root 设为获准的项目目录。
& $py -B -X utf8 -c "import sqlite3,openpyxl;print(sqlite3.sqlite_version,hasattr(sqlite3.Connection,'deserialize'))"
& $py -B -X utf8 $reader --help
& $py -B -X utf8 $reader $root --scan --limit 20
```

也可以在 scripts 目录运行 python -B -X utf8 glodon.py。以下命令中的文件、工作表、层名、量号和分组名都是示意，必须先用当前目录返回的值替换。中文在管道中出现乱码时，将 PowerShell 的 $OutputEncoding 和 [Console]::OutputEncoding 设为 UTF8。

## 先盘点，再只读一个样本

- --scan 对项目根目录下的文件和每个交接包的第一层目录做清点，包内子路径保留。磁盘子目录单独指定。原生工程按扩展名列候选，XLSX 依据表式识别，忽略无关模板。检查 summary.failures，不能将失败误读成资料不存在。清点不等于工程内容已验证。
- 直接传压缩包可列全目录。XLSX 的 --schema 返回 header_rows，行号和列号都从 1 开始。识别时查看前 8 行、至多 128 列。--member 指定目录返回的完整路径，分隔符用 /。--schema 查看结构。--entry 看工程内部 XML、INI 或 JSON 的字段；--db 看 GQI4 内指定 SQLite 的真实表名及列。读字段无需解包到磁盘。
- count 是该次选择结果的记录数，rows 默认五条，--offset 从0开始，--limit 为0～50，--limit 0 只看摘要。--out 新文件.json 写入本次选择的完整结果，禁止覆盖。交互预览不应传遍整本。大文件反复翻页会重复解包，整批计算直接使用 Python 的 run 返回值。额外中间文件仅在跨进程确有需要时创建并清理。
- 单个归档成员上限 768 MiB，读取大工程前确认可用内存。超过保护上限或数据库版本未识别，改查同版本、同范围的导出表。数量为空要说明筛选条件和原因，不按零计。

## 查询示例

```powershell
# 包内工程和原始字段
& $py -B -X utf8 $reader '土建.zip'
& $py -B -X utf8 $reader '土建.zip' --member '子目录/工程.GTJ' --schema
& $py -B -X utf8 $reader '工程.GTJ' --schema --entry 'ProjectInfo.xml'
& $py -B -X utf8 $reader '工程.GTJ' --schema --entry 'MapInfo.xml'
& $py -B -X utf8 $reader '电气.GQI4' --schema --db GQIQty.DB --table EdoPropertyInfo
& $py -B -X utf8 $reader '安装.GQI4' --schema --db GQIReport.DB --limit 8
& $py -B -X utf8 $reader '工程.GBQ6'
& $py -B -X utf8 $reader '工程.GBQ6' --schema --entry 'Overview.ini'

# 土建工程实际层名、量名和原式
& $py -B -X utf8 $reader '工程.GTJ'
& $py -B -X utf8 $reader '工程.GTJ' --floor '实际层名' --measure '体积'
& $py -B -X utf8 $reader '工程.GTJ' --floor '实际层名' --measure 1 --measure 488
& $py -B -X utf8 $reader '工程.GTJ' --floor '实际层名' --bars
& $py -B -X utf8 $reader '工程.GTJ' --drawing '目录中的图名.gad' --text '建筑面积'

# 安装原生数量库。先看全系统或全箱，随后缩到一张表。
& $py -B -X utf8 $reader '电气.GQI4'
& $py -B -X utf8 $reader '电气.GQI4' --panel '完整箱名' --table properties
& $py -B -X utf8 $reader '电气.GQI4' --panel '完整箱名' --table ElectricCable
& $py -B -X utf8 $reader '给排水.GQI4' --system '系统名' --limit 1
& $py -B -X utf8 $reader '给排水.GQI4' --system '系统名' --network '管号'

# 导出报表。--loop 在安装明细 Excel 中是完整末级标签，在 GQI4 中是 CircuitNumber。
& $py -B -X utf8 $reader '专业.xlsx' --schema --limit 20
& $py -B -X utf8 $reader '专业.xlsx' --sheet '电气管线工程量明细表' --floor '实际层名' --system '系统名' --loop '回路-箱名' --measure '线/缆合计(m)'
& $py -B -X utf8 $reader '专业.xlsx' --sheet '给排水管道系统汇总表'
& $py -B -X utf8 $reader '计价.xlsx' --part groups
& $py -B -X utf8 $reader '计价.xlsx' --part items --group-by prefix
& $py -B -X utf8 $reader '计价.xlsx' --part quotas
& $py -B -X utf8 $reader '计价.xlsx' --part materials
```

计价参数 --part 可取 groups、items、quotas、materials、measures、all。多单位工程时 --project 指定带分部的表08-1完整名称。--group-by source 保留原分组，prefix 和 item 按编码分组。--subcontract 可重复传入当前分组的实际键，未传时仅作全自营计算基线。查原始数量、价格或构成时优先用原始字段，不把派生的成本归类当成广联达原始数据。

## 在内存里循环

在 scripts 目录使用含 openpyxl 的解释器，或只对当前 Python 进程把该目录加入 sys.path。先读输入再选取，避免一个特定工程的输出反过来成为下次模板。

```python
from pathlib import Path
import glodon as g

def read(path, *options):
    return g.run(g.args([str(path), *options]))

def bills(folder):
    inventory = read(folder, "--scan")
    if inventory["summary"]["failures"]:
        raise ValueError(inventory["summary"]["failures"])
    for f in inventory["rows"]:
        if f["role"] != "pricing_export":
            continue
        options = ["--member", f["member"]] if f["member"] else []
        result = read(Path(folder) / f["file"], *options, "--part", "all")
        yield f, result  # 逐册处理，避免同时持有全部工程

def quantity_details(workbook, member=None):
    options = ["--member", member] if member else []
    catalog = read(workbook, *options, "--schema")
    for sheet in catalog["rows"]:
        if sheet["kind"] == "detail":
            block = read(workbook, *options, "--sheet", sheet["sheet"])
            yield sheet["sheet"], block["rows"]

# 对 --scan 返回的 quantity_export 逐份传入 quantity_details(Path(folder) / f["file"], f["member"])。
```

通过 run 直接取数时不会分页，也不会写 --out 文件；分页与输出由 CLI 的 main 处理。循环单位为容器、工作表、数量表、量号，不能用已知的楼层数、表数或项目行数控制循环。多层批量汇总可在同一个进程将所需范围提取后分组统计。未知字段保留原名、来源和样例，在解释前核对总量。只对受支持的业务量求和。

## 何时停下来

- 某张表未能识别，先看 --schema 的 header_rows。若为空，只读原页的前几行确认标题与字段。外观相同但字段意义、计量单位或表号变了，先校准再继续；自制表按用户单独要求处理。
- 安装导出明细首组缺层级，不能靠填充最近文本补缺。原生库同名箱、未归属支管、复合键重号，不能自动平均分或消重。
- 计价分析会检查表04、08-1、09和11。缺表、列错位、工程混入、重复或缺失编码、单位或数量差异及未支持的其他费用结构会中止自动归集。若原件包含其他项目或甲供，先核表13、14和总额公式。不要用未经授权的调整消除差额。
- material_detail_difference 记录材料分项和小计的差异，qty_price_rounding 记录量价与合价的差异；从原记录核对。材料明细未显示的取位不能凭空回填。
- 查询定额次数用 summary.counts.quotas，查不同编号数用 summary.unique_quota_codes。按清单编码跟踪子目时用 --part quotas 的 code、sheet09 和 row09 回查原表。
- 若用户仅要求照录，保留原列价，不改变子目用量。若请求审价，分开说明原值、问题和拟调值。

## 自检

运行 python -B scripts/test_glodon.py。新项目用新进程执行目录盘点、版本识别、同范围一条原式比对、跨表金额核对和缺列反例。必要时对照新文件实测，发布时只保留脱敏用例。磁盘目录只读，唯一例外为明确要求的交付和运行 test_glodon.py 时自动回收的临时测试目录。
