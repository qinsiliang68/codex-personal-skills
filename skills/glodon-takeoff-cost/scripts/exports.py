"""Probe only the selected package, workbook or quantity database. No extraction to disk."""
from collections import Counter
import io
import json
import configparser
from xml.etree import ElementTree
from pathlib import PurePosixPath
import re
import sqlite3
import subprocess
import zipfile

from pricing import need, plain, trim, value


ROLES = {".gtj":"civil_model", ".gqi4":"installation_model", ".gbq6":"pricing_project",
         ".xlsx":"workbook_candidate", ".xls":"legacy_workbook"}
PACKS={".zip",".rar",".7z"}
DETAIL=["项目名称","工程量名称","单位","工程计算式","工程量"]
LONG=["项目名称","工程量名称","单位","工程量"]


def scan(path, source):
    """List Glodon containers and identify exported workbooks from headers only."""
    need(path.exists(), "待盘点路径不存在")
    files=sorted(path.iterdir()) if path.is_dir() else [path]
    found=[];failures=[]
    for f in files:
        if not f.is_file() or f.name.startswith("~$") or f.is_symlink():
            continue
        ext=f.suffix.lower()
        if ext in PACKS:
            try:
                _,members=source(f,None)
            except (ValueError, OSError, RuntimeError, zipfile.BadZipFile, subprocess.SubprocessError) as err:
                failures.append({"package":f.name,"error":str(err)})
                continue
        else:
            members=[{"member":None,"bytes":f.stat().st_size}]
        for obj in members:
            name=PurePosixPath(obj["member"] or f.name)
            if name.name.startswith("~$"):
                continue
            role=ROLES.get(name.suffix.lower())
            if not role:
                continue
            entry={"file":f.name,**obj}
            if role=="workbook_candidate":
                try:
                    _,raw=source(f,obj["member"])
                    meta,_=workbook_schema(raw)
                    del raw
                except (ValueError, OSError, RuntimeError, KeyError, zipfile.BadZipFile, SyntaxError,
                        subprocess.SubprocessError) as err:
                    failures.append({**entry,"error":str(err)})
                    continue
                if meta["family"]=="unknown":
                    continue
                role=meta["family"]+"_export"
                entry["sheet_kinds"]=meta["by_kind"]
            found.append({**entry,"role":role})
    return {"by_role":dict(Counter(z["role"] for z in found)),"failures":failures},found


def sheet_kind(name,head):
    if re.match(r"表[-－]?\d",trim(name)):
        return "price"
    if "工程量明细" in name and len(head)==len(DETAIL) and set(head)==set(DETAIL):
        return "detail"
    if "汇总" in name and len(head)==len(LONG) and set(head)==set(LONG):
        return "summary"
    if ("系统汇总" in name and len(head)>1 and head[0]=="项目名称"
            and len(set(head))==len(head) and any(re.search(r"[（(]m[23²³]?[）)]",h) for h in head[1:])):
        return "matrix"
    return "unknown"


def workbook_schema(data):
    from openpyxl import load_workbook
    w=load_workbook(io.BytesIO(data),read_only=True,data_only=True,keep_links=False)
    try:
        result=[]
        for s in w:
            headers={}
            kind="unknown"
            for i,r in enumerate(s.iter_rows(min_row=1,max_row=8,max_col=128,values_only=True),1):
                cols={j:trim(v) for j,v in enumerate(r,1) if trim(v)}
                fields=list(cols.values())
                seen=sheet_kind(s.title,fields)
                if seen=="price":
                    kind=seen
                    if any(v in fields for v in ("序号","编号","项目编码","人工费","综合单价")):
                        # Only field labels. The project code row contains values in alternating columns.
                        if fields[0]=="项目编码":
                            cols={j:v for j,v in cols.items() if v in ("项目编码","项目名称","计量单位","工程量")}
                        headers[i]=cols
                elif seen!="unknown":
                    kind=seen
                    headers[i]=cols
                    break
            result.append({"sheet":s.title,"kind":kind,"header_rows":headers})
    finally:
        w.close()
    # A company spreadsheet called 表-01 alone is not evidence of a Glodon export.
    confirmed=any(r["kind"]=="price" and
                  any({"项目编码","工程量","计量单位"} <= set(c.values()) or
                      {"人工费","材料费","机械费","管理费","利润"} <= set(c.values())
                      for c in r["header_rows"].values()) for r in result)
    if confirmed:
        for r in result:
            if re.match(r"^(封|扉)[-－]?\d",trim(r["sheet"])):
                r["kind"]="front"
            elif "评审" in r["sheet"] and "材料" in r["sheet"]:
                r["kind"]="review_materials"
    else:
        for r in result:
            if r["kind"]=="price":
                r["kind"]="unknown"
    kinds=Counter(r["kind"] for r in result)
    family="pricing" if confirmed else ("quantity" if kinds["detail"] or kinds["summary"] or kinds["matrix"] else "unknown")
    return {"type":"xlsx","family":family,"by_kind":dict(kinds)},result


def member_text(raw, name):
    if raw.startswith((b"\xff\xfe",b"\xfe\xff")):
        return raw.decode("utf-16"),"utf-16"
    try:
        return raw.decode("utf-8-sig"),"utf-8"
    except UnicodeDecodeError:
        if not name.lower().endswith(".ini"):
            raise
        # The description in Chinese Overview.ini can be encoded with a local code page.
        return raw.decode("gb18030"),"gb18030"


def fields_from_member(data, member, archive):
    """List keys/tags, not user values, from the observed sidecar formats."""
    need(member.lower().endswith((".xml",".json",".ini")), "仅查看 XML、JSON 或 INI 字段")
    docs=[r for n,_,r in archive(data,lambda n:n==member) if r is not None]
    need(len(docs)==1 and len(docs[0])<=16*1024**2,"成员不存在、重名或过大")
    raw=docs[0]
    text,encoding=member_text(raw,member)
    text=text.strip()
    if text.startswith("{") or member.lower().endswith(".json"):
        obj=json.loads(text)
        need(isinstance(obj,dict),"未识别的 JSON 顶层")
        out=[{"key":k,"type":type(v).__name__} for k,v in obj.items()]
        if member.endswith("ProjectInfo.xml"):
            for rec,v in zip(out,obj.values()):
                if isinstance(v,str):
                    rec["label"]=re.split("[:： ]",v,1)[0]
        fmt="json"
    elif text.startswith("<"):
        need("<!DOCTYPE" not in text,"不支持带外部声明的 XML")
        tags={};counts=Counter()
        root=ElementTree.fromstring(raw)
        for e in root.iter():
            counts[e.tag]+=1
            tags.setdefault(e.tag,set()).update(e.attrib)
        out=[{"tag":k,"count":counts[k],"attributes":sorted(v)} for k,v in tags.items()]
        fmt="xml"
    else:
        need(member.lower().endswith(".ini"),"未识别的成员格式")
        ini=configparser.ConfigParser(interpolation=None)
        ini.optionxform=str
        ini.read_string(text)
        out=[{"section":sec,"fields":list(ini[sec])} for sec in ini.sections()]
        fmt="ini"
    return {"entry":member,"format":fmt,"encoding":encoding},out


def schema(kind,data,a,archive):
    if a.entry:
        need(kind in {".gtj",".gqi4",".gbq6"},"只读原生工程内的字段")
        return fields_from_member(data,a.entry,archive)
    if kind==".xlsx":
        need(not a.db,"--db 仅用于 GQI4 内的 SQLite 数据库")
        return workbook_schema(data)
    need(kind in {".gtj",".gqi4",".gbq6"},"结构查询支持 GTJ / GQI4 / GBQ6 / XLSX")
    if not a.db:
        listing=[]
        for name,size,_ in archive(data,lambda _:False):
            suffix=PurePosixPath(name).suffix.lower()
            listing.append({"member":name,"bytes":size,"extension":suffix})
        return {"type":kind,"members":dict(Counter(r["extension"] for r in listing))},listing
    need(kind==".gqi4" and a.db.lower().endswith(".db"),"只允许读取 GQI4 内的 SQLite .DB")
    blobs=[r for n,_,r in archive(data,lambda name:name==a.db) if r is not None]
    need(len(blobs)==1 and blobs[0].startswith(b"SQLite format 3\0"),"请选择唯一且格式为 SQLite 的成员")
    db=sqlite3.connect(":memory:")
    try:
        db.deserialize(blobs.pop())
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        out=[]
        for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
            if table.startswith("sqlite_") or a.table and table!=a.table:
                continue
            cols={r[1]:r[2] for r in db.execute("SELECT * FROM pragma_table_info(?)",(table,))}
            out.append({"table":table,"fields":cols})
        need(out,"未找到指定表")
        return {"db":a.db,"tables":len(out)},out
    finally:
        db.close()


def read_export(data,a):
    """Decode the observed GQI exports. Treat changes in dimension rows as suffixes."""
    from openpyxl import load_workbook
    w=load_workbook(io.BytesIO(data),read_only=True,data_only=True,keep_links=False)
    try:
        need(a.sheet in w.sheetnames,"工作表名不匹配，请先 --schema")
        sheet=w[a.sheet]
        it=enumerate(sheet.values,1)
        def clean(row):
            values=list(row)
            while values and values[-1] is None:
                values.pop()
            return values
        for hr,r in it:
            header=[trim(v) for v in clean(r)]
            kind=sheet_kind(sheet.title,header)
            if kind in ("detail","summary","matrix"):
                break
            need(hr<8,"找不到安装导出表头，请用 --schema 核对格式")
        else:
            raise ValueError("工作表为空或不属于安装导出表")
        detail=kind=="detail"
        need(detail or not (a.floor or a.system or a.loop),"汇总表的分组顺序不固定，请按 groups 检索或改查明细")
        rows=[];pending=[];context=[];depth=None
        for line,raw in it:
            r=clean(raw)
            if not r:
                continue
            need(len(r)<=len(header),f"第 {line} 行出现表头以外数据")
            r+=[None]*(len(header)-len(r))
            if [trim(v) for v in r]==header:
                continue
            if r[0] is not None and len(set(r))==1:
                pending.append(str(r[0]).strip())
                continue
            if pending:
                if depth is None:
                    depth=4 if detail else len(pending)
                    need(len(pending)==depth,f"第 {line} 行前缺少完整分组")
                need(len(pending)<=depth,f"第 {line} 行前分组层数异常")
                context=context[:depth-len(pending)]+pending
                pending=[]
            need(context, f"第 {line} 行缺少上级分组，不能推断归属")
            src={"sheet":sheet.title,"row":line}
            if detail:
                category,floor,system,branch=context
                if (a.floor and floor!=a.floor or a.system and system!=a.system or
                        a.loop and branch!=a.loop):
                    continue
                src.update(category=category,floor=floor,system=system,branch=branch)
            else:
                src.update(groups=context)
            m=dict(zip(header,r))
            need(m["项目名称"] is not None,f"第 {line} 行缺少项目名称")
            src["name"]=str(m["项目名称"]).strip()
            if kind=="matrix":
                for label in header[1:]:
                    if m[label] is None or (a.measure and label not in a.measure):
                        continue
                    rows.append(dict(src,measure=label,value=plain(value(m[label]))))
            else:
                label=m["工程量名称"]
                if a.measure and label not in a.measure:
                    continue
                need(label is not None and m["单位"] is not None, f"第 {line} 行缺少量名或单位")
                row=dict(src,measure=label,unit=m["单位"],value=plain(value(m["工程量"])))
                if detail:
                    row["expression"]=m["工程计算式"]
                rows.append(row)
        need(not pending,"末尾有未关联分组，请核对导出表")
        return {"kind":kind,"header_row":hr,"group_depth":depth},rows
    finally:
        w.close()
