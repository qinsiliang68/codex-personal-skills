"""Bounded reader for the observed GGDB v5 layout only. Not a general GDB driver."""
import collections
import math
import re
import struct

PAGE = 4096


def require(ok, message):
    if not ok:
        raise ValueError(message)


class DB:
    def __init__(self, data):
        require(data[:16]==b"GGDB00000000005\0" and len(data)%PAGE==0,
                "GTJ 内部布局未支持，请导出构件工程量计算式或钢筋明细")
        self.b = data
        self.pages = {self.u(p):p for p in range(0,len(data),PAGE) if self.u(p)}

    def u(self,i):
        return struct.unpack_from("<I", self.b, i)[0]

    def real(self,i):
        x = struct.unpack_from("<d", self.b, i)[0]
        require(math.isfinite(x), "无效数值，请核实格式")
        return x

    def ref(self,i):
        page,off = struct.unpack_from("<II",self.b,i)
        return self.pages[page]+off if page in self.pages and off<PAGE else 0

    def rows(self,size=0,typ=None):
        for base in self.pages.values():
            width,n = self.u(base+4),self.u(base+16)
            if width<12 or width%4 or (size and width!=size) or not 0<n<=(PAGE-28)//width:
                continue
            for j in range(base+28,base+28+n*width,width):
                if typ is None or self.u(j)==typ:
                    yield j

    def pool(self):
        pool={}
        for j in self.rows(24):
            k,refs,p,off,nxt,noff=struct.unpack_from("<6I",self.b,j)
            if not (k and refs<2**31 and (noff<PAGE or nxt==0xffffffff)):
                continue
            pos=self.ref(j+8)
            if not pos:
                continue
            length=min(PAGE-off,self.u(self.pages[p]+4))
            s=self.b[pos:pos+length].decode("utf-16le","replace").split("\0")[0]
            pool[k]=s
        return pool

    def text(self,i):
        size=self.u(i)
        require(size<=PAGE and i+4+size<=len(self.b),"GGDB 变长字段越界")
        return self.b[i+4:i+4+size].decode("utf8"),i+4+size

    def floors(self,pool):
        levels={}
        for j in self.rows(116,22):
            name=pool.get(self.u(j+28))
            require(name and "�" not in name,"无法可靠还原楼层名称")
            key=self.u(j+12)
            require(key not in levels,"楼层 ID 重复，需按分区读取")
            levels[key]={"floor_id":key,"name":name,"base_m":round(self.real(j+56),5),
                         "height_m":round(self.real(j+36),5)}
        require(levels,"没有识别到楼层表")
        return levels

    def project(self, name):
        u=self.u
        pool=self.pool()
        floors=self.floors(pool)
        if name is None:
            return floors
        found=[k for k,r in floors.items() if r["name"]==name]
        require(len(found)==1, "楼层名不唯一或不存在，请先列目录核对楼层名称")
        floor=found[0]
        entities,instances,boxes={},{},{}
        for j in self.rows():
            kind=u(j)
            if kind>3999 or u(j//PAGE*PAGE+4)<180:
                continue
            if kind>=500:
                for offset, level_pos, is_type in [(64,56,True),(76,68,False)]:
                    if u(j+level_pos)!=floor:
                        continue
                    dest=self.ref(j+offset)
                    if not dest or u(dest)!=22 or u(dest+12)!=floor:
                        continue
                    if is_type:
                        entities[u(j+20)]=(u(j+44),pool.get(u(j+72)))
                    else:
                        instances[u(j+12)]=u(j+84)
            if 1<=kind<=36 and u(j+32)==0 and u(j+24)==0xffffffff:
                coords=struct.unpack_from("<6d", self.b, j+64)
                if all(math.isfinite(v) and abs(v)<1e10 for v in coords) and all(
                        coords[k]<=coords[k+3] for k in range(3)):
                    boxes[u(j+28)]=[round(v/1000,5) for v in coords]
        require(instances and entities,"未识别构件和图元关联")
        links={}
        for i,e in instances.items():
            if e not in entities:
                continue
            typ,desc=entities[e]
            links[i]={"edo_id":i,"element_id":e,"type":typ,"name":desc,"bbox_m":boxes.get(i)}
        require(links,"没有成功关联的图元")
        return floors[floor],links,len(instances)-len(links)

    def quantities(self,links,keys,diag):
        pool=self.pool()
        u=self.u
        for j in self.rows(60,51):
            edo=u(j+12)
            if edo not in links:
                continue
            v=self.ref(j+32)
            if not v and u(j+32)==0xffffffff:
                diag["norm_only" if self.ref(j+48) else "no_report"]+=1
                continue
            if not v or self.b[v]!=100:
                diag["invalid_reference"]+=1
                continue
            size=u(v+3)
            require(size==u(v+7) and 22<=size<=PAGE and v+11+size<=len(self.b),
                    "数量字段边界异常，请用导出表复核")
            code,h=self.text(v+15)
            label,h=self.text(h)
            unit,h=self.text(h+4)
            key=u(j+20)
            if keys and not {str(key),label,code}.intersection(keys):
                continue
            simple,detail=pool.get(u(j+24)),pool.get(u(j+28))
            if not simple or "�" in simple:
                diag["incomplete_expression"]+=1
            if links[edo]["element_id"]!=u(j+16):
                diag["mismatched_element"]+=1
                continue
            yield dict(links[edo],record=u(j+4),measure_id=key,measure=label,code=code,
                       unit=unit,value=self.real(v+size-5),expression=simple,detail=detail)

    def reinforcement(self,links,diag):
        u=self.u
        for j in self.rows(60,1):
            edo=u(j+12)
            if edo not in links:
                continue
            v=self.ref(j+44)
            if not v or self.b[v]!=100:
                diag["invalid_reference"]+=1
                continue
            name,h=self.text(v+11)
            diameter,grade=self.real(h),u(h+8)
            params,h=self.text(h+16)
            expr,h=self.text(h)
            desc,h=self.text(h)
            require(h+40<=v+11+u(v+3),"钢筋记录长度异常")
            mm,count,kg,total=u(h),u(h+4),self.real(h+24),self.real(h+32)
            if not math.isclose(count*kg,total,abs_tol=1e-6):
                diag["weight_difference"]+=1
            yield dict(links[edo],record=u(j+4),bar=name,diameter_mm=diameter,grade_id=grade,
                       params=params,expression=expr,description=desc,length_mm=mm,
                       count=count,each_kg=kg,weight_kg=total)


def drawing(raw, query, archive):
    # Candidate text coordinates only. This does not decode lines or table ownership.
    for name,_,r in archive(raw,lambda s:s.lower().endswith(".cadi2")):
        if not r:
            continue
        require(r.startswith(b"\x081.12.400"),"尚未验证此 CADI2 版本")
        for m in re.finditer(rb"\x00\x00\xf0\x3f[\x01-\xff]\x00\x00\x00",r):
            i=m.end()
            if i<36:
                continue
            s=r[i:i+r[i-4]*2].decode("utf-16le","replace").strip()
            if not s or not s.isprintable() or "�" in s or (query and query not in s):
                continue
            x,y=struct.unpack_from("<dd",r,i-36)
            if math.isfinite(x) and math.isfinite(y) and max(abs(x),abs(y))<1e9:
                yield {"drawing":name,"offset":i,"x":x,"y":y,"text":s}


def takeoff(data,a,archive):
    require(not (a.bars and a.measure or a.text and not a.drawing or
                 a.drawing and (a.floor or a.bars or a.measure)), "图纸、算量、钢筋请分开选择")
    require(not (a.bars or a.measure) or a.floor,"请指定 --floor 楼层名称")
    meta={"layout":"GGDB v5"}
    if a.drawing:
        blobs=[r for n,_,r in archive(data,lambda n:n==a.drawing) if r is not None]
        require(len(blobs)==1,"GAD 名称不唯一或不存在")
        rows=list(drawing(blobs[0],a.text,archive))
        return {"mode":"CADI2 text candidates","filter":a.text},rows
    def member(base):
        matches=[raw for n,_,raw in archive(data,lambda n:n.split("/")[-1]==base)
                 if raw is not None]
        require(len(matches)==1,f"工程包中没有唯一的 {base}")
        return matches[0]
    project=DB(member("ProjectData.GDB")).project(a.floor)
    if not a.floor:
        plans=[{"drawing":n} for n,_,_ in archive(data,lambda x:False) if n.lower().endswith(".gad")]
        meta.update(levels=len(project),drawings=len(plans))
        return meta, sorted(project.values(),key=lambda x:x["base_m"])+plans
    floor,links,miss=project
    diag=collections.Counter()
    if miss:
        diag["unlinked_instances"]=miss
    db=DB(member("BarInfoData.GDB" if a.bars else "Quantity.GDB"))
    rows=list(db.reinforcement(links,diag) if a.bars else db.quantities(links,set(a.measure or []),diag))
    require(rows,"该层没有符合条件的记录。核对量号、版本或汇总状态")
    if a.bars:
        meta["weight_kg"]=math.fsum(z["weight_kg"] for z in rows)
    elif a.measure:
        keys=collections.defaultdict(list)
        for r in rows:
            keys[f"{r['measure_id']} {r['measure']} ({r['unit']})"].append(r["value"])
        meta["amounts"]={k:math.fsum(v) for k,v in keys.items()}
    meta.update(floor=floor,linked_instances=len(links),diagnostics=dict(diag))
    return meta, rows
