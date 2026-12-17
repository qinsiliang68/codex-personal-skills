"""Glodon exported 表 04/08-1/09/11. Currency in yuan, quantities as printed."""
import io
import re
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP


def need(ok,msg):
    if not ok:
        raise ValueError(msg)


def trim(s):
    return re.sub(r"[\sㅤ]","",str(s or ""))


def value(s, optional=False):
    t=str(s if s is not None else "").replace(",","").replace("，","").strip(" ㅤ")
    if optional and t in ("","—","－","-"):
        return None
    need(re.fullmatch(r"[+-]?\d+(?:\.\d+)?",t),f"需要数值，实际为 {t!r}")
    return Decimal(t)


def money(v):
    return v.quantize(Decimal(".01"),rounding=ROUND_HALF_UP)


def plain(o):
    if isinstance(o,Decimal):
        return float(o)
    if isinstance(o,list):
        return [plain(v) for v in o]
    if isinstance(o,dict):
        return {k:plain(v) for k,v in o.items()}
    return o


CODE = re.compile(r"[0-9]{12,13}")
PAGE = re.compile(r"第\s*(\d+)\s*页\s*共\s*(\d+)\s*页")


def candidates(w, number, token, scope=""):
    return [s for s in w.sheetnames if re.search(r"表[-－]?"+number+r"(?![\d-])",trim(s))
            and token in trim(s) and "不带分部" not in s and (not scope or scope in s)]


def select(w,number,token,scope="",explicit=None):
    matches=candidates(w,number,token,scope)
    if explicit:
        need(explicit in matches, f"分部表不匹配，可选 {matches}")
        return explicit
    need(len(matches)==1, f"表 {number} 缺失或同名歧义，请按单位工程拆分或指定 --project，可选 {matches}")
    return matches[0]


def project_titles(lines):
    return {trim(r[0]) for r in lines if r and trim(r[0]).startswith(("工程名称：","工程名称:"))}


def read_analysis(w, scope):
    # Match a print sequence only inside one project. Sheet order and suffix are not page numbers.
    parts=candidates(w,"09","综合单价",scope)
    need(parts,"缺少表 09 综合单价分析")
    pieces=[]
    for name in parts:
        lines=rows(w[name])
        nums=[(int(m[1]),int(m[2])) for r in lines for s in r if (m:=PAGE.fullmatch(s))]
        if len(parts)>1:
            need(nums and len(project_titles(lines))==1, f"{name} 无明确表头或页码，无法确认续表")
        pieces.append((nums[0][0] if nums else 0,name,lines,nums))
    pieces.sort(key=lambda v:v[0])
    combined=[];locations=[];pages=[]
    for _,name,lines,nums in pieces:
        pages.extend(nums)
        combined.extend(lines)
        locations.extend((name,i) for i in range(1,len(lines)+1))
    need(len(project_titles(combined))<=1,"表 09 续表的单位工程不一致")
    if pages:
        need(all((idx,len(pages))==v for idx,v in enumerate(pages,1)),
             "表 09 页码断档、重复或总页数不符，需核对续表")
    return combined,locations,[piece[1] for piece in pieces]


def rows(sheet):
    return [["" if x is None else str(x).strip() for x in row] for row in sheet.values]


def read_prices(data,a):
    from openpyxl import load_workbook
    wb=load_workbook(io.BytesIO(data),read_only=True,data_only=True,keep_links=False)
    try:
        names=wb.sheetnames
        if not a.part and not a.project and not a.subcontract and getattr(a,"group_by","source")=="source":
            return {"type":"xlsx","sheets":len(names)},[{"sheet":name} for name in names]
        main=select(wb,"08[-－]1","分部分项",explicit=a.project)
        title=re.search(r"【[^】]+】",main)
        scope=title[0] if title else ""
        sh={"08":main}
        for n,token in (("04","单位工程"),("11","措施项目")):
            sh[n]=select(wb,n,token,scope)
        blocks={n:rows(wb[s]) for n,s in sh.items()}
        blocks["09"],locations,sheets=read_analysis(wb,scope)
        sh["09"]=sheets[0]
        titles=set().union(*(project_titles(v) for v in blocks.values()))
        need(len(titles)<=1, "计价表的工程名称不一致，不能跨工程拼接")
    finally:
        wb.close()
    meta,records=extract(blocks,sh,a.subcontract,a.part or "groups",locations,
                         getattr(a,"group_by","source"))
    meta["analysis_sheets"]=sheets
    return meta,records


def extract(blocks,sh,outsourced,part,locations=None,group_by="source"):
    def loc(i):
        return locations[i] if locations else (sh.get("09"),i+1)
    def at(i):
        s,r=loc(i)
        return {"sheet09":s,"row09":r}
    need(group_by in ("source","prefix","item"),"不支持的分组口径")
    lines=blocks["08"]
    def header(key, expected):
        need(any(len(r)>max(expected) and all(trim(r[c])==label for c,label in expected.items())
                 for r in blocks[key]), f"表 {key} 列布局不同，按原表头核对后再读取")
    header("08",{1:"项目编码",2:"项目名称",6:"计量单位",7:"工程量"})
    header("09",{9:"人工费",11:"材料费",12:"机械费",13:"管理费",14:"利润"})
    header("11",{6:"人工费",7:"材料费",8:"机械费",10:"管理费",11:"利润"})
    header("04",{1:"汇总内容",2:"金额（元）"})
    need(any(len(r)>10 and r[9]=="综合单价" and r[10]=="合价" for r in lines),"表 08-1 量价列变更")
    items={};division=None
    for j,r in enumerate(lines,1):
        if not any(r):
            continue
        need(len(r)>=11,"表 08-1 缺列")
        if r[2] and not r[0] and not r[10] and r[2]!="分部小计":
            division=r[2]
        if r[2]=="分部小计":
            division=None
        if not CODE.fullmatch(r[1]):
            need(not(r[0].isdigit() and r[10]),f"未识别清单编码，表 08-1 行 {j}")
            continue
        need(r[1] not in items,f"清单编码重复，行 {j}")
        key={"source":division or "未分部","prefix":r[1][:4],"item":r[1][:9]}[group_by]
        items[r[1]]=dict(code=r[1],name=r[2],feature=r[4],unit=r[6],qty=value(r[7]),
                         price=value(r[9]),amount=value(r[10]),row08=j,sheet08=sh.get("08"),sequence=r[0],source_group=division,group=key)
    need(items,"无清单行")
    need(group_by!="source" or "未分部" not in outsourced,
         "原表无分部，需按编码选择专业范围")
    groups=defaultdict(lambda:defaultdict(Decimal))
    missing=set(outsourced)-{v["group"] for v in items.values()}
    need(not missing,f"分部名称不匹配 {sorted(missing)}")
    b=blocks["09"];starts=[j for j,r in enumerate(b) if r and r[0]=="项目编码"]
    quotas=[];materials=[];seen=set();notes=Counter()
    fields=["labor","material","machine","management","profit"]
    for i,end in zip(starts,starts[1:]+[len(b)]):
        k=b[i][1]
        need(k in items and k not in seen, f"表 09 多余或重复编码 {k}")
        seen.add(k); it=items[k]
        need(len(b[i])>=16 and it["qty"]==value(b[i][15]) and trim(it["unit"])==trim(b[i][12]),
             f"清单量或单位不一致 {k}")
        sums=[j for j in range(i,end) if b[j] and trim(b[j][0])=="小计"]
        need(len(sums)==1,"缺少唯一费用小计 "+k)
        j=sums[0]
        rates=[value(b[j][c]) for c in (9,11,12,13,14)]
        prices=[value(r[9]) for r in b[i:end] if r and trim(r[0])=="清单项目综合单价"]
        need(prices==[it["price"]],"综合单价不一致 "+k)
        if money(it["qty"]*it["price"])!=it["amount"]:
            notes["qty_price_rounding"]+=1
        for n in range(i+1,j):
            r=b[n]
            if not r or not r[0] or r[0].startswith(("编号","工程名称","注","分部分项","表-","清单")):
                continue
            if len(r)>15 and r[3] and r[9]:
                quotas.append(dict(code=k,**at(n),quota=r[0],name=r[1],unit=r[2],
                                    consumption=value(r[3]),basis=r[15] or None,
                                    amounts=dict(zip(fields,[value(r[c]) for c in (9,11,12,13,14)]))))
        aux=Decimal(0); material_sum=Decimal(0)
        for n in range(j+1,end):
            r=b[n]
            if not r or r[0] or not r[1] or r[1] in ("材料费小计","暂估金额小计") or not r[13]:
                continue
            amount=value(r[13])
            if r[1]=="其他材料费" and not amount:
                continue
            is_aux=r[1] in ("材料费","其他材料费")
            if is_aux:
                aux+=amount
            material_sum+=amount
            materials.append(dict(code=k,**at(n),name=r[1],unit=r[7],qty=value(r[8],True),
                                  price=value(r[9],True),amount=amount,auxiliary=is_aux))
        if material_sum!=rates[1]:
            notes["material_detail_difference"]+=1
        v={c:money(x*it["qty"]) for c,x in zip(fields,rates)}
        v["aux"]=money(aux*it["qty"])
        v["supply"]=v["material"]-v["aux"]
        v["cost"]=sum(v[c] for c in fields[:4])
        v["amount"]=it["amount"]
        v["rounding"]=it["amount"]-v["cost"]-v["profit"]
        it.update(**at(i),subtotal_sheet09=loc(j)[0],subtotal09=loc(j)[1],rates=dict(zip(fields,rates)),split=v)
        for key,amount in v.items():
            groups[it["group"]][key]+=amount
    need(set(items)==seen,"表 09 缺少对应清单项")
    measures=[]
    for i,r in enumerate(blocks["11"],1):
        if len(r)<12 or not CODE.fullmatch(r[1]):
            continue
        amount=value(r[5]);profit=value(r[11],True)
        measures.append(dict(row11=i,sheet11=sh.get("11"),code=r[1],name=r[2],base=value(r[3],True),rate_pct=value(r[4],True),
                             amount=amount,profit=profit,cost=amount-(profit or 0),
                             breakdown=dict(zip(fields,[value(r[c],True) for c in (6,7,8,10,11)]))))
    source={}
    labels={"分部分项工程项目":"items","措施项目":"measures","其他项目":"others","其中：暂列金额":"provisional",
            "税前建安工程造价":"before_tax","增值税":"vat"}
    for r in blocks["04"]:
        if len(r)<3:
            continue
        key=labels.get(trim(r[1]))
        if "总价合计" in trim(r[0]):
            key="total"
        if key:
            need(key not in source,"表 04 重复小计 "+key)
            source[key]=value(r[2],key in ("others","provisional"))
    need(set(source)==set(labels.values())|{"total"}, "表 04 字段不完整或列名变更")
    need(sum(v["amount"] for v in groups.values())==source["items"],"清单合计与表 04 不一致")
    need(sum(m["amount"] for m in measures)==source["measures"],"措施合计与表 04 不一致")
    others=source["others"] or 0
    need(source["items"]+source["measures"]+others==source["before_tax"],"表 04 税前金额不平")
    need(source["before_tax"]+source["vat"]==source["total"],"核对发包人供材及原含税口径")
    need(others==(source["provisional"] or 0),"另有其他项目金额，先逐项核对表 13，不能自动计入成本")
    own=[v for g,v in groups.items() if g not in outsourced]
    split=dict(labor_supply=sum(v["labor"]+v["material"] for v in own),
               machine=sum(v["machine"] for v in own),
               subcontract=sum(groups[g]["cost"] for g in set(outsourced)),
               measures=sum(m["cost"] for m in measures),
               management=sum(v["management"] for v in own),other=0)
    cost=sum(split.values())
    profit=sum(v["profit"] for v in groups.values())+sum(m["profit"] or 0 for m in measures)
    delta=sum(v["rounding"] for v in groups.values())
    need(cost+profit+delta+others+source["vat"]==source["total"],"六项归集未闭合")
    tables={"groups":[dict(group=g,subcontract=g in outsourced,**v) for g,v in groups.items()],
            "items":list(items.values()),"quotas":quotas,"materials":materials,"measures":measures}
    meta=dict(source=source,sheets=sh,group_by=group_by,
              unique_quota_codes=len({q["quota"] for q in quotas}),
              source_groups=len({x["source_group"] for x in items.values() if x["source_group"]}),
              code_lengths=dict(Counter(len(k) for k in items)),counts={k:len(v) for k,v in tables.items()},diagnostics=dict(notes),
              split=split,cost=cost,profit=profit,rounding=delta,subcontract=outsourced)
    records=([dict(part=k,**row) for k,lst in tables.items() for row in lst] if part=="all" else tables[part])
    return plain(meta),plain(records)
