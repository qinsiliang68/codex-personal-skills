"""Small in-memory regressions. No project data or application required."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile
import glodon
import io
from types import SimpleNamespace
from openpyxl import Workbook
from pricing import read_prices
from copy import deepcopy
from pricing import extract
from gtj import DB


def sample():
    def col(n,*fields):
        return list(fields)+[""]*(n-len(fields))
    def q(code):
        start=col(16,"项目编码",code)
        start[12]="m";start[15]="0.125"
        labels=col(16);labels[9:]=["人工费","","材料费","机械费","管理费","利润",""]
        fees=col(16,"小 计");fees[9:]=["1.00","","0","0","0","0",""]
        price=col(16,"清单项目综合单价");price[9]="1.00"
        return [start,labels,fees,price]
    ids=["000000000001","000000000002"]
    return {"04":[["序号","汇总内容","金额（元）"],["1","分部分项工程项目","0.26"],
                  ["2","措施项目","1"],["3","其他项目","2"],["3.1","其中：暂列金额","2"],
                  ["4","税前建安工程造价","3.26"],["5","增值税","0.29"],["总价合计","","3.55"]],
            "08":[col(11,"序号","项目编码","项目名称","","","","计量单位","工程量"),
                  [""]*9+["综合单价","合价"],col(11,"","","专业甲")]+[
                  [str(i),k,"管","","","","m","0.125","","1","0.13"] for i,k in enumerate(ids,1)],
            "09":q(ids[1])+q(ids[0]),"11":[[""]*6+["人工费","材料费","机械费","","管理费","利润"],
                 ["","000000000003","脚手架","","","1","0","0","0","","0","0.2"]]}


class Tests(unittest.TestCase):
    def test_positions_and_scope(self):
        a=sample()
        full,items=extract(a,{},[],"items")
        self.assertEqual([x["row09"] for x in items],[5,1])
        self.assertEqual(full["cost"],1.06)
        self.assertEqual(full["split"]["labor_supply"],0.26)
        sub,_=extract(a,{},["专业甲"],"groups")
        self.assertEqual(sub["cost"],full["cost"])
        self.assertEqual(sub["split"]["subcontract"],0.26)

    def test_quota_occurrences_and_codes(self):
        b=sample()
        row=["Q01","子目","m","1"]+[""]*5+["1","","0","0","0","0","同一依据"]
        for index in (6,2):
            b["09"].insert(index,row)
        meta,result=extract(b,{},[],"quotas")
        self.assertEqual(meta["counts"]["quotas"],2)
        self.assertEqual(meta["unique_quota_codes"],1)
        self.assertEqual(len({r["code"] for r in result}),2)

    def test_fail_closed(self):
        for issue in ("missing","duplicate","unit","cost","other"):
            b=deepcopy(sample())
            if issue=="missing": b["09"]=b["09"][4:]
            if issue=="duplicate": b["09"]+=b["09"][:4]
            if issue=="unit": b["09"][0][12]="km"
            if issue=="cost": b["04"][1][2]="0.27"
            if issue=="other": b["04"][4][2]="1"
            with self.subTest(issue=issue),self.assertRaises(ValueError):
                extract(b,{},[],"groups")
        with self.assertRaises(ValueError):
            DB(b"unknown")


def book_bytes(sheets):
    w=Workbook()
    w.remove(w.active)
    for name,lines in sheets:
        s=w.create_sheet(name)
        for line in lines:
            s.append(line)
    buf=io.BytesIO()
    w.save(buf)
    return buf.getvalue()


def split_book(second_page=2,other_unit=False):
    b=sample()
    b["08"].pop(2)  # no explicit division
    b["08"][-1][1]=b["09"][0][1]="0000000001000"
    name="表-09 综合单价【甲】"
    prefix="工程名称：工程【甲】"
    return book_bytes([
        ("表-08-1 分部分项【甲】",b["08"]),("表-04 单位工程【甲】",b["04"]),
        (name+"-1",[["工程名称：另一工程" if other_unit else prefix,
                     f"第 {second_page} 页 共 2 页"]]+b["09"][:4]),
        ("表-11 措施项目【甲】",b["11"]),(name,[[prefix,"第 1 页 共 2 页"]]+b["09"][4:])])


class Exports(unittest.TestCase):
    def test_continuation(self):
        a=SimpleNamespace(project=None,part="items",subcontract=[],group_by="item")
        meta,items=read_prices(split_book(),a)
        self.assertEqual(meta["cost"],1.06)
        self.assertEqual(items[1]["code"],"0000000001000")
        self.assertEqual(items[1]["row09"],2)
        self.assertTrue(items[1]["sheet09"].endswith("-1"))
        self.assertIsNone(items[1]["source_group"])
        self.assertEqual(items[1]["group"],"000000000")
        for bad in (split_book(3),split_book(other_unit=True)):
            with self.assertRaises(ValueError):
                read_prices(bad,a)

    def test_archive_inventory_and_fields(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            with zipfile.ZipFile(root/"delivery.zip","w") as z:
                z.writestr("资料/任意文件名.xlsx",split_book())
                z.writestr("资料/自制模板.xlsx",book_bytes([("分项汇总",[["项目名称","数量","金额"]])]))
                z.writestr("资料/模型.GTJ",b"placeholder")
            (root/"bad.zip").write_bytes(b"broken")
            info=glodon.run(glodon.args([str(root),"--scan"]))
            self.assertEqual(info["summary"]["by_role"],{"pricing_export":1,"civil_model":1})
            self.assertEqual(len(info["summary"]["failures"]),1)
            args=[str(root/"delivery.zip"),"--member","资料/任意文件名.xlsx"]
            result=glodon.run(glodon.args(args+["--part","items"]))
            self.assertEqual(result["rows"][0]["code"],"000000000001")
            self.assertEqual(result["rows"][1]["group"],"未分部")

    def test_damaged_workbook_xml(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            with zipfile.ZipFile(root/"a.xlsx","w") as z:
                z.writestr("[Content_Types].xml",b"<invalid")
            (root/"b.xlsx").write_bytes(split_book())
            info=glodon.run(glodon.args([str(root),"--scan"]))
            self.assertEqual([r["file"] for r in info["rows"]],["b.xlsx"])
            self.assertEqual(info["summary"]["failures"][0]["file"],"a.xlsx")
            with self.assertRaises(ValueError):
                glodon.run(glodon.args([str(root/"b.xlsx"),"--schema","--db","GQIQty.DB"]))

    def test_native_member_types(self):
        from exports import fields_from_member
        def inspect(name,content):
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,"w") as z:
                z.writestr(name,content)
            return fields_from_member(buf.getvalue(),name,glodon.archive)
        meta,rows=inspect("ProjectInfo.xml",'{"0":"工程名称:示例"}'.encode())
        self.assertEqual((meta["format"],rows[0]["label"]),("json","工程名称"))
        meta,rows=inspect("Overview.ini","[General]\nDescription=安装工程\nRegion=test".encode("gbk"))
        self.assertEqual(meta["encoding"],"gb18030")
        self.assertEqual(rows[0]["fields"],["Description","Region"])
        meta,rows=inspect("MapInfo.xml",b'<r><FloorNode FloorName="x"/></r>')
        self.assertEqual(rows[1]["attributes"],["FloorName"])

    def test_wide_summary(self):
        from exports import read_export
        a=SimpleNamespace(sheet="管道系统汇总表",floor=None,system=None,loop=None,measure=None)
        b=book_bytes([(a.sheet,[["项目名称","长度(m)","面积(m2)"],["管道"]*3,
                               ["给水"]*3,["支管",0,2],["排水"]*3,["立管",5,None]])])
        _,records=read_export(b,a)
        self.assertEqual([(r["groups"],r["value"]) for r in records],
                         [(["管道","给水"],0),(["管道","给水"],2),(["管道","排水"],5)])

    def test_detail_groups(self):
        from exports import read_export
        a=SimpleNamespace(sheet="管线工程量明细表",floor=None,system=None,loop=None,measure=None)
        heads=["单位","工程量名称","项目名称","工程量","工程计算式"]
        def sections(*v):return [[s]*5 for s in v]
        line=["m","长度","管","1.200","0.6+0.6"]
        data=[heads]+sections("管道","一层","给水","A")+[line]+sections("B")+[line]
        data+=sections("二层","废水","A")+[line]
        raw=book_bytes([(a.sheet,data)])
        _,rows=read_export(raw,a)
        self.assertEqual([(r["floor"],r["system"],r["branch"]) for r in rows],
                         [("一层","给水","A"),("一层","给水","B"),("二层","废水","A")])
        a.floor="二层";a.system="废水";a.loop="A"
        _,rows=read_export(raw,a)
        self.assertEqual((len(rows),rows[0]["value"],rows[0]["expression"]),(1,1.2,"0.6+0.6"))
        with self.assertRaises(ValueError):
            read_export(book_bytes([(a.sheet,[heads,line])]),a)


if __name__=="__main__":
    unittest.main()
