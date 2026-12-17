"""Read one selected Glodon source. No application, network, or writes by default."""
import argparse
import configparser
import collections
import ctypes as ct
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import subprocess
import sys
import zipfile

MAX_MEMBER = 768 * 1024**2


def require(condition, message):
    if not condition:
        raise ValueError(message)


def normalize(name):
    return name.replace("\\", "/")


def archive(data, select):
    """Yield (name, size, optional bytes) for the 7z containers inside GTJ/GQI."""
    if data.startswith(b"PK"):
        with zipfile.ZipFile(io.BytesIO(data), metadata_encoding="gb18030") as z:
            for obj in z.infolist():
                name = normalize(obj.filename)
                ok = select(name)
                if ok:
                    require(obj.file_size <= MAX_MEMBER, f"成员过大 {name}")
                yield name, obj.file_size, z.read(obj) if ok else None
        return
    require(data.startswith(b"7z\xbc\xaf\x27\x1c"), "未识别工程容器，请使用原软件导出报表")
    lib = ct.CDLL(os.path.join(os.environ["SystemRoot"], "System32", "archiveint.dll"))
    P, I = ct.c_void_p, ct.c_int

    def api(name, ret, *types):
        f = getattr(lib, "archive_" + name)
        f.argtypes, f.restype = types, ret
        return f

    ar = api("read_new", P)()
    free = api("read_free", I, P)
    try:
        api("read_support_format_all", I, P)(ar)
        api("read_support_filter_all", I, P)(ar)
        opened = api("read_open_memory", I, P, P, ct.c_size_t)(ar, data, len(data))
        require(opened == 0, "工程包无法打开")
        header = api("read_next_header", I, P, ct.POINTER(P))
        read = api("read_data", ct.c_ssize_t, P, P, ct.c_size_t)
        getname = api("entry_pathname_w", ct.c_wchar_p, P)
        getsize = api("entry_size", ct.c_int64, P)
        e = P()
        while True:
            status = header(ar, ct.byref(e))
            if status == 1:
                break
            require(status == 0 and e, f"损坏或不支持的归档条目，状态 {status}")
            name, size = normalize(getname(e)), getsize(e)
            raw = None
            if select(name):
                require(0 <= size <= MAX_MEMBER, f"成员长度异常或超过内存上限 {name}")
                buf = ct.create_string_buffer(size)
                require(read(ar, buf, size) == size, f"成员读取不完整 {name}")
                raw = buf.raw
                del buf
            yield name, size, raw
            del raw
    finally:
        free(ar)


def seven(path, member=None):
    app = Path(os.environ.get("ProgramFiles", "")) / "7-Zip" / "7z.exe"
    exe = str(app) if app.is_file() else shutil.which("7z")
    require(exe, "RAR 需要现有 7-Zip，或提供已解包的单个工程")
    args = ["x", "-so", "-spd", "-bd", "-y"] if member else ["l", "-slt", "-ba", "-sccUTF-8"]
    result = subprocess.run([exe, *args, "-p-", "--", str(path), *([member] if member else [])],
                            capture_output=True, timeout=120, check=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if member:
        return result.stdout
    text = result.stdout.decode("utf-8")
    entries = []
    for block in re.split(r"\r?\n\r?\n", text.strip()):
        fields = dict(line.split(" = ",1) for line in block.splitlines() if " = " in line)
        if "Path" in fields and "Size" in fields and fields.get("Folder")!="+":
            entries.append((fields["Path"], int(fields["Size"])))
    require(entries, "7-Zip 未返回可识别的目录")
    return entries


def source(path, member):
    ext = path.suffix.lower()
    require(path.is_file(), "输入文件不存在")
    if ext not in (".rar", ".zip", ".7z"):
        require(not member, "--member 只用于外层压缩包")
        require(path.stat().st_size <= MAX_MEMBER, "文件过大，请改用导出的分部报表")
        return ext, path.read_bytes()
    if ext == ".zip":
        with zipfile.ZipFile(path, metadata_encoding="gb18030") as z:
            inventory = [(x.filename, x.file_size) for x in z.infolist() if not x.is_dir()]
    else:
        inventory = seven(path)
    if not member:
        return "index", [{"member": normalize(n), "bytes": s} for n, s in inventory if s]
    matches = [(n, s) for n, s in inventory if normalize(n) == normalize(member)]
    require(len(matches) == 1, "归档成员不存在或重名，请用目录给出的完整路径")
    name, size = matches[0]
    require(0 < size <= MAX_MEMBER and not name.startswith("@"), "归档成员无效或过大")
    if ext == ".zip":
        with zipfile.ZipFile(path, metadata_encoding="gb18030") as z:
            data = z.read(name)
    else:
        data = seven(path, name)
    require(len(data) == size, "归档成员长度不符")
    return Path(name).suffix.lower(), data


def mep(data, a):
    db = sqlite3.connect(":memory:")
    try:
        blobs = [r for _, _, r in archive(data, lambda n: n.split("/")[-1]=="GQIQty.DB")
                 if r is not None]
        require(len(blobs) == 1 and blobs[0].startswith(b"SQLite format 3"), "缺少唯一 GQIQty.DB")
        db.deserialize(blobs.pop())
        for stmt in ("trusted_schema=OFF", "query_only=ON", "temp_store=MEMORY"):
            db.execute("PRAGMA " + stmt)
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
                  if re.fullmatch(r"[A-Za-z_]\w*", r[0])]
        require("EdoPropertyInfo" in tables, "未识别安装属性表")
        cols = {n:{r[1].lower() for r in db.execute(f'PRAGMA table_info("{n}")')} for n in tables}
        key = {"floorid","elementid","edoid"}
        require(key <= cols["EdoPropertyInfo"], "缺图元联合键")
        candidates = [n for n in tables if n not in ("EdoPropertyInfo","ParseLineStanderInfo","IPCStanderInfo") and key <= cols[n]
                      and db.execute(f'SELECT 1 FROM "{n}" LIMIT 1').fetchone()]
        if not a.panel and not a.system:
            records = []
            for field, kind in [("DistributionInfo","panel"),("SystemType","system"),("FloorName","floor")]:
                if field.lower() in cols["EdoPropertyInfo"]:
                    rows = db.execute(f"SELECT {field}, COUNT(*) FROM EdoPropertyInfo "
                                      f"WHERE {field} IS NOT NULL AND {field} NOT IN ('','<空>') "
                                      f"GROUP BY {field} ORDER BY 2 DESC,1")
                    records.extend({"type":kind,"value":v,"property_rows":n} for v,n in rows)
            return {"tables":candidates}, records
        if a.panel:
            where = "(p.DistributionInfo=? OR p.ElementName=?)"
            params = [a.panel, a.panel]
        else:
            where = "p.SystemType=?"
            params = [a.system]
        for field, val in (("SystemNumber",a.network),("FloorName",a.floor),("CircuitNumber",a.loop)):
            if val is not None:
                where += f" AND p.{field}=?"
                params.append(val)
        props = ["FloorID","ElementID","EdoID","FloorName","ElementName","Class","SystemType",
                 "SystemNumber","DistributionInfo","CircuitNumber","Multiple","Diameter",
                 "Stander","Material","LineStander","LayType","ErectingLocation","SummaryMessage"]
        props = [x for x in props if x.lower() in cols["EdoPropertyInfo"]]
        sql = "SELECT "+",".join("p."+x for x in props)+" FROM EdoPropertyInfo p WHERE "+where
        group = list(db.execute(sql,params))
        require(group, "未找到匹配属性，请按目录精确选择")
        keys = collections.Counter(row[:3] for row in group)
        require(max(keys.values()) == 1, "属性表联合键重复，须用原报表或更细的子项键区分")
        points = [dict(zip(props,r)) for r in group]
        meta = {"properties":len(group)}
        if a.network:
            extra = " AND p.FloorName=?" if a.floor else ""
            missing=db.execute("SELECT count(*) FROM EdoPropertyInfo p WHERE p.SystemType=? "
                               "AND (p.SystemNumber IS NULL OR p.SystemNumber IN ('','<空>'))"+extra,
                               [a.system]+([a.floor] if a.floor else [])).fetchone()[0]
            if missing:
                meta.update(unassigned_in_system=missing,warning="同系统存在无管号对象。去掉 --network 看全系统，勿按管号强行分摊")
        if a.panel:
            panels = [r for r in points if r["ElementName"] == a.panel]
            loops = sorted({r.get("CircuitNumber") for r in points if r.get("DistributionInfo")==a.panel
                            and r.get("CircuitNumber") not in ("<空>", "", None)}, key=str)
            meta.update(panel_instances=len(panels), circuits=loops)
            if len(panels)!=1:
                meta["warning"]="未锁定唯一箱体，禁止直接合并同名箱或声称全回路"
        if a.table=="properties":
            return meta,points
        require(not a.table or a.table in candidates, f"未知或空表，可选 {candidates}")
        rows=[]; counts={}; linked=set()
        propdict={r[:3]:dict(zip(props,r)) for r in group}
        for tab in ([a.table] if a.table else candidates):
            cur=db.execute(f'SELECT q.* FROM "{tab}" q JOIN EdoPropertyInfo p '
                           'ON q.FloorID=p.FloorID AND q.ElementID=p.ElementID AND q.EdoID=p.EdoID '
                           'WHERE '+where,params)
            names=[v[0] for v in cur.description]
            ids=[[c.lower() for c in names].index(x) for x in ("floorid","elementid","edoid")]
            before=len(rows)
            for r in cur:
                k=tuple(r[i] for i in ids)
                linked.add(k)
                values={nm:v for nm,v in zip(names,r) if v is not None and not isinstance(v,bytes)}
                rows.append({"table":tab,"property":propdict[k],"quantity":values})
            if len(rows)>before:
                counts[tab]=len(rows)-before
        require(rows, "有属性但没有对应算量明细，请检查所选数量表或模型汇总状态")
        meta.update(rows_by_table=counts,unmatched_properties=len(keys)-len(linked))
        return meta,rows
    finally:
        db.close()


def run(a):
    from exports import scan, schema, read_export, member_text
    path=a.file.resolve()
    price=bool(a.part or a.project or a.subcontract or a.group_by!="source")
    drawing=bool(a.drawing or a.text or a.bars)
    filters=bool(a.measure or a.floor or a.system or a.loop)
    install=bool(a.panel or a.network)
    require(not (a.db or a.entry) or a.schema,"--db / --entry 需要 --schema")
    if a.scan:
        require(not (a.member or price or drawing or filters or install or a.table),
                "--scan 仅用于目录或压缩包盘点，取数请另选成员")
        meta,rows=scan(path,source)
        return {"file":path.name,"summary":meta,"count":len(rows),"rows":rows}
    kind,data=source(path,a.member)
    require(not drawing or kind==".gtj","图纸和钢筋参数仅供 GTJ 使用")
    require(not install or kind==".gqi4","--panel 和 --network 仅供 GQI4 使用")
    require(not a.table or (kind==".gqi4" and (not a.schema or a.db)),
            "查表结构需 --schema --db，查算量需选择 GQI4 系统或箱体")
    require(not price or kind==".xlsx","计价参数仅供 XLSX 使用")
    if a.schema:
        require(not (price or drawing or filters or install),"结构查询与业务取数分开使用")
        meta,rows=schema(kind,data,a,archive)
    elif a.sheet:
        require(kind==".xlsx" and not price,"--sheet 选择安装工程量 Excel，不与计价选项混用")
        meta,rows=read_export(data,a)
    elif filters and kind not in (".gqi4",".gtj"):
        raise ValueError("筛选安装报表时需用 --sheet 指定明细页")
    elif kind=="index":
        meta,rows={"type":"archive"},data
    elif kind==".gtj":
        require(not (a.system or a.loop),"GTJ 不支持安装系统或回路参数")
        from gtj import takeoff
        meta,rows=takeoff(data,a,archive)
    elif kind==".gqi4":
        require(not a.measure,"GQI4 请用 --table 选数量表，--measure 用于报表或 GTJ")
        require(not (a.loop and not a.panel or a.network and not a.system),"回路需选箱，管号需选系统")
        require(a.panel or a.system or not (a.floor or a.table), "选择箱或系统后再限定楼层或表")
        meta,rows=mep(data,a)
    elif kind==".gbq6":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            header,encoding=member_text(z.read("Overview.ini"),"Overview.ini")
            meta={"source":"Overview.ini","encoding":encoding,"note":"计价明细请读同工程导出的 XLSX"}
            rows=[{k:v} for k,v in re.findall(r"(?m)^(Version|SP|Region|ProjectAmount|TaxMethod|RegionProjType|GBQFileType|normPkgType)=([^\r\n]+)",header)]
    elif kind==".xlsx":
        from pricing import read_prices
        meta,rows=read_prices(data,a)
    else:
        raise ValueError("支持 ZIP / RAR / 7z、GTJ、GQI4、GBQ6、XLSX")
    return {"file":a.file.name,"member":a.member,"summary":meta,"count":len(rows),"rows":rows}


def args(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("file",type=Path)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--scan",action="store_true",help="inventory a project folder or archive, one level")
    mode.add_argument("--schema",action="store_true",help="list workbook fields, archive internals or DB tables")
    mode.add_argument("--sheet",help="read a GQI exported XLSX sheet by exact name")
    target=p.add_mutually_exclusive_group()
    target.add_argument("--db",help="exact SQLite member inside GQI4, with --schema")
    target.add_argument("--entry",help="JSON/XML/INI member keys only, with --schema")
    p.add_argument("--group-by",choices=["source","prefix","item"],default="source",
                   help="pricing groups: original heading, first 4 or 9 code characters")
    p.add_argument("--member",help="exact archive path, use /")
    p.add_argument("--floor",help="exact floor name, not numeric internal ID")
    p.add_argument("--measure",action="append",help="GTJ quantity name/key or XLSX quantity name, repeatable")
    p.add_argument("--bars",action="store_true")
    p.add_argument("--drawing",help="GTJ embedded GAD member")
    p.add_argument("--text",help="CAD literal substring")
    sel=p.add_mutually_exclusive_group()
    sel.add_argument("--panel")
    sel.add_argument("--system")
    p.add_argument("--network",help="GQI SystemNumber")
    p.add_argument("--loop",help="exact GQI circuit or XLSX branch label, including any box suffix")
    p.add_argument("--table",help="one GQI quantity table, or properties")
    p.add_argument("--project",help="exact title of the grouped 表08-1 sheet")
    p.add_argument("--subcontract",action="append",default=[],help="exact division, repeatable")
    p.add_argument("--part",choices=["items","materials","quotas","measures","groups","all"])
    p.add_argument("--out",type=Path,help="create new JSON only, no overwrite")
    p.add_argument("--limit",type=int,default=5)
    p.add_argument("--offset",type=int,default=0)
    return p.parse_args(argv)


def main():
    a=args()
    require(0<=a.limit<=50 and a.offset>=0,"limit 取 0～50，offset 非负")
    result=run(a)
    if a.out:
        require(a.out.suffix.lower()==".json", "完整输出限 .json")
        payload=json.dumps(result,ensure_ascii=False,separators=(",",":"),allow_nan=False)
        with a.out.open("x",encoding="utf-8") as f:
            f.write(payload)
    result["rows"]=result["rows"][a.offset:a.offset+a.limit]
    result["offset"]=a.offset
    result["more"]=a.offset+len(result["rows"])<result["count"]
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))


if __name__=="__main__":
    try:
        main()
    except (ValueError,KeyError,OSError,zipfile.BadZipFile,sqlite3.Error,subprocess.SubprocessError,
            SyntaxError,configparser.Error) as e:
        sys.exit(f"读取中止：{e}")
