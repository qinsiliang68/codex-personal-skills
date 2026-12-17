# 广联达文件与字段地图

本页记录两个独立工程实测过的容器、数据表和字段。先按业务问题选数据源，再按新文件的签名、字段和单位确认兼容性。数字后缀、工作表数、构件数量和地区规则均不作为识别条件。运行方式见 [读取命令](reading.md)。

## 1　从问题定位到数据

| 想查什么 | 首选位置 | 关键字段或路径 | 与什么核对 |
|---|---|---|---|
| 这是哪个工程、软件版本和地区 | 原生工程的 ProjectInfo.xml、ProjInfo.ini 或 Overview.ini | 工程名称、版本、地区、规则 | 单位工程名称、图签、表02/04；避免同包里的其他楼栋 |
| 某层从哪到哪、配哪张图 | GTJ → MapInfo.xml；ProjectData.GDB | FloorName、FloorBtmElev、FloorTopElev、FloorNode 与 FileNode | 各模型的基准面与层顶，跨专业不用同一个数字 ID |
| 这段墙多厚、扣了什么、多少量 | GTJ → ProjectData.GDB → Quantity.GDB | 楼层 → ElementID → EdoID → 量号、单位、原式、净量 | 同一图元的分步式、源图尺寸及构件汇总 |
| 钢筋怎么算出来 | GTJ → BarInfoData.GDB | 图元、形状、直径、长度式、单长、根数、单重、总重 | 钢筋明细与统计表；接头另查 |
| 面积、建筑高度、图纸说明 | 建筑图设计说明或面积表；GTJ 内 GAD 图纸文字 | 文件、图框、标签、坐标与邻近数值 | 表02工程规模。装修净面积、基底面积与建筑面积分别取证 |
| 箱体和回路、管径和立管、风管及管件 | GQI4 → GQIQty.DB | EdoPropertyInfo 联接专业数量表 | 导出明细中的原段与汇总中的总量 |
| 没有模型，只有安装 Excel | 工程量明细表、工程量汇总表、系统汇总表 | 分类行＋工程量名称、单位、工程计算式、工程量 | 对同范围同量名进行单表复核，不能把三张表相加 |
| 数量、单价、合价 | 计价 XLSX 表08-1 | 编码、特征、计量单位、工程量、综合单价、合价 | 表09单位组成、表04分部分项 |
| 套了哪条定额，材料价格从哪里来 | 计价 XLSX 表09 | 子目编号与单位、用量、计价依据、五项费用、材料行 | 按一个清单单位核算消耗，不能把定额单位直接当清单单位 |
| 措施、暂列、税额、总价 | 表10/11、13系列、04 | 计算基础、费率、价格、单列利润、其他费用与增值税 | 先核单位工程，再按表03、02汇总 |

## 2　文件角色与容器层级

外层 ZIP、RAR、7z 是交接包装。实际文件应看包内成员、文件头和关键结构，不以文件名推断楼栋、造价身份或可读程度。

```text
工程资料目录或交接包
├─ GTJ   土建算量工程（实测为归档容器）
│  ├─ 项目信息和楼层图纸映射
│  ├─ ProjectData.GDB  构件定义与实例
│  ├─ Quantity.GDB     清单量、定额量引用与计算式
│  ├─ BarInfoData.GDB  钢筋下料及质量
│  └─ *.gad → *.cadi2  导入图纸的内部表达
├─ GQI4  安装算量工程（按实际专业和系统识别）
│  ├─ GQIQty.DB        属性、管线、设备、附件的数量
│  ├─ GQIReport.DB     报表数据源
│  ├─ GQIClassifyQty.DB / GCPQty.DB  分类范围及计算数据
│  └─ 图纸目录、接口 XML、DWG 或 CADI2 等
├─ GBQ6  计价工程（实测为 ZIP）
│  └─ Overview.ini、GSPFiles、专业计价数据与配置
└─ XLSX  软件导出的可读快照
   ├─ 算量报表    按字段和分组还原计量内容
   └─ 计价报表    按单位工程、表号和项目编码关联
```

这些是可能出现的角色。原生工程保留计算和模型关系，导出报表保留选定范围和显示精度。一个 XLSX 可能同时含多专业。一个工程包可能没有某类文件。用户自制成果表、学校表、施工图、RVT、NWC、碰撞报告均不属于广联达标准导出结构。名称相似不能证明来源一致。

## 3　GTJ 土建

### 3.1 项目信息与图纸

| 成员 | 实测结构 | 用法 |
|---|---|---|
| ProjectInfo.xml | 文件内容是 JSON 对象，数字键对应“标签＋值” | 按标签找创建时间、清单规则、定额规则、平法规则和版本，数字键不固定 |
| ProjInfo.ini | ProjInfo 节含 BQCalcRule、NormCalcRule、对应 ID、FlatRule、Version、CurrentVersion | 确认工程计算环境。规则名称与子目实际取价年份分开 |
| MapInfo.xml | CADFileMgr 下的 FloorNode 与 FileNode | 读 FloorCode、FloorName、NodeID、RegionID、FloorBtmElev、FloorTopElev；用 ParentID、Floor、Caption、FilePath、Scale、InsertPtX/Y 追踪图纸及插入条件。路径可能属于原电脑 |
| *.gad | 归档内可见 *.cadi2 | 已验证一类 CADI2 的文字候选、字节偏移及坐标。按同图框成行成列配对，不能保证实体几何完整 |
| displaycache.db | SQLite，实测 disbody、edoproperty、elementproperty | 属性补充线索，例如 Type、SectionWidth、SectionHeight、HoopBar。缓存不作为整层算量总表 |
| CADIdentfyDB.db、validitycheck.json | 可见 CADWallInfo 或 result 等 | 识别和检查提示，不能直接折算工程量 |

### 3.2 构件与算式如何连接

实测主库文件头为 GGDB00000000005，非 SQLite。二进制结构是实测归纳，偏移和边界检查在 [gtj.py](../scripts/gtj.py) 中单点维护。区分原库字段与脚本输出名。先从成员名选库，同名字段还要核对所属记录和关联方向。

| 实测记录 | 原库字段 | 如何关联 |
|---|---|---|
| ProjectData 构件定义 | ID、ElementTypeID、FloorID、Description | ID 对应返回的 element_id，不能把构件类型号当实例号 |
| ProjectData 图元实例 | ID、FloorID、ElementID、ShapeID | ID 对应 edo_id，ElementID 回指构件定义，ShapeID 供几何追查 |
| Quantity 数量记录 | EDOID、EntId、QtyId、SimExprBQ、ParExprBQ、ReportBQ、SimExprNM、ParExprNM、ReportNM | 用 EDOID 找实例，EntId 复核构件，QtyId 区分量号。BQ 与 NM 各有简式、分解式、结果引用 |
| BarInfoData 钢筋记录 | EDO_ID、Data、LengthExpr、ExprExplain、PicParams、BarNum、DefaultData、SGD_ID | EDO_ID 找实例。当前读取器从 DefaultData 指向的记录还原尺寸、算式和质量，不能直接把 BarNum 当根数 |

实测版本的页长为 4096 字节。按逻辑页号建立索引，引用由页号与页内偏移组成。页头 +4 为记录步长，+16 为条数，记录区从 +28 开始。24 字节索引关联 UTF-16LE 字符串池，变长文本按长度读 UTF-8。换版本先验证文件头、页界限和关联键，再核对一条源记录。不要靠搜索二进制中的零散数字拼装算式。

脚本输出与取数顺序如下。

1. ProjectData.GDB 先建页索引和字符串池，读楼层表得到 floor_id、name、base_m、height_m。构件定义以 element_id 标识，记录类别 type 和名称 name。模型实例以 edo_id 标识，指回楼层和构件。同一构件可有多条不同实例。
2. Quantity.GDB 以 edo_id 关联图元，并复核 element_id。每条记录保留 record、measure_id、code、measure、unit、value、expression、detail。code 是该库的量标识，不能用作工程量清单的项目编码。expression 为简式，detail 可保留更细的扣减分解。按图元、量号和单位区分，同一图元的模板、混凝土和钢筋各自取量。
3. 同一记录可有清单与定额结果引用。当前脚本读清单结果。norm_only 表示只有定额侧有效引用，no_report 表示未见有效报告引用，二者都不能作为零量。diagnostics 可能统计整层，筛选后的 count 是已返回的记录数。出现 invalid_reference、mismatched_element 或不完整算式须核对原报表。
4. BarInfoData.GDB 以 EDO_ID 回到构件和层。输出 bar、grade_id、diameter_mm、params、expression、description、length_mm、count、each_kg、weight_kg。保留原始级别编号；直径代入式中 d。总重与单重×根数核对，最后换为 t。接头须用单独的连接记录，禁止按钢筋根数推算。
5. bbox_m 为包围范围，适合定位。长、面积、净量要取对应的量号及计算式。主体墙、梁和砌块墙可能都叫“体积”，不能只按中文名称合并。楼层序号、插图节点号和安装 FloorID 不能互换。

其他 GDB、日志、缩略图与缓存可能存在。未确认具体结构时只列成员，不从可打印字符串认定工程量。无有效关联或版本不兼容时，索取同一版的分层构件工程量、图元计算式、钢筋明细或接头汇总导出。

## 4　GQI4 安装

### 4.1 库与接口分工

| 成员 | 可验证的字段或表 | 用法 |
|---|---|---|
| ProjectInfo.xml | 实测 JSON 中有工程名称、创建时间、楼层数、构件总数、图元总数、工程版本号、工程SP号 | 判断版本和统计范围，数值不作为脚本循环上限 |
| GMPCADDrawingData.xml | DrawingRoot、DrawingConfig、DrawingFileNode；LayoutName、Caption、FilePath、RotatePoint | 对照布局、图号和来源。一个包内可混有其他楼栋的外部图 |
| GlodonInterface.xml | 实测有工程项目、定额节点，含专业类型、编号、名称、单位、工程量、措施 | 接口数据线索，不等同于计价表09的完整费用组成 |
| GQIQty.DB | SQLite，FloorRegionTable、EdoPropertyInfo、专业数量表 | 从图元属性到专业算式的主路径，脚本已支持 |
| GQIReport.DB | ReportDataSource 有 ReportID、ReportDisplayName；专业报表源可见 QtyName、Unit、TotalQty、ResultIDs、Floor… | 查报表口径和字段。表名尾数由软件生成，按实际表和列识别，不固定编号 |
| GQIClassifyQty.DB | ElementsRange 含 edoId、entId、RegionID、RegionName、FloorID、FloorName | 辅助区分区域和楼层，先验证键的对应关系 |
| GCPQty.DB | calcQty、calcQtyTemp、StringIndex、modelInfoSchema | 可查计算记录与属性结构。暂未将二进制 modelInfo 或临时表作为稳定的取量接口 |

### 4.2 主键和数量含义

FloorRegionTable 识别 FloorID、RegionID、FloorName、RegionName。EdoPropertyInfo 里 ElementName、FloorName、Class、Material、Diameter、Stander 描述对象；DistributionInfo、CircuitNumber、LineStander 用于配电；SystemType、SystemNumber 用于系统与管号；Multiple 为倍数。Stander 是该版本原始拼写。

按工程文件限定，再用 FloorID + ElementID + EdoID 联接。属性侧先检查唯一性，数量侧允许一对多，保留表名和原 Key。不同表共用编号时也不可跨表去重。属性重号应增加已验证的区划或子项键。ParseLineStanderInfo 等规格解析表即使有联合键，也不等于数量表。

| 想取的量 | 查哪张表 | 字段选择与核验 |
|---|---|---|
| 设备、箱体 | PointEdoQuantityTable | SL、CGSL，箱体实例名与所属回路不一定同一层 |
| 配管 | ElectricLinePipe | CD、CGCD、CDExpr、DiffVertOrHor、SumPipeLength；普通、超高、合计分开 |
| 导线、电缆 | ElectricLine、ElectricCable | GCD、XQSUM、CGXQSUM、QJCD、XQYLSUM、NUM、XDT；逐项核对是否已经乘根数或计入预留 |
| 水、采暖管道 | WaterPipeBaseQuantity | CD、CGCD 和相应 Expr、NBMJ、WBMJ、BWTJ 等；按材质、直径、管号、普通和超高分组 |
| 管件、阀门及附件 | WaterPipeLinkeQuantity、ValveQuantity、PipeAttachmentQuantity | Class、Stander、SL、CGSL，保留异径关系及件数 |
| 套管、预留孔等 | OtherEntsQuantity | ElementName、ElementTypeName 和实际非空数量字段，按工序分别统计 |
| 消防电、弱电 | FireLine、FireCable、WeekLine、WeekCable、WeekTwistedPair | Week 为实测拼写，按专业实表确认，避免从强电表推断 |
| 风管及部件 | VentilationPipeQuantity、VentPipeLinkeQuantity、VentPartsQuantity | 按实际字段区分截面、材质、长度、展开面积、保温和设备数量，先取表结构和一行样本 |

同一条路由上，配管按路径，导线按单根路径与根数，成品多芯电缆按整根长度。实测有的电缆由 GCD、XQSUM、CGXQSUM、XQYLSUM 分别组成。QJCD 可能已包含在对应路径小计中；EntryProtectScreenLen、TerminalHeadLen、CrookLen 可能已包含在预留合计中。用导出报表的“线/缆合计”验证后再确定公式，不能固化所有回路的加总方式。

同名箱先锁定实例。若两组等长，应核对规格、分段数和独立来源，不能自动按箱数平分。管号可能跨系统重复，弯头和三通又可能未填管号。先按整个系统取数，再查具体支路，按连接关系处理未分配对象。标准层数、户数、根数和 Multiple 分别核对。缺失字段、空值、数字零和未找到对象分别表达。

## 5　GBQ6 计价工程与计价报表

实测 GBQ6 有 ZIP 容器。Overview.ini 的 General 节含 Version、SP、Region、ProjectAmount、GBQFileType、TaxMethod、RegionProjType、normPkgType 等。中文 Description 可能为本地编码，读取时先按 BOM 或 UTF-8 识别，INI 失败才严格尝试 GB18030，并报告编码。ProjectAmount 是工程金额线索，需与同版导出表的层级和合计核对。TaxMethod 等枚举保留原码，不能猜税率或计税方式。

GSPFiles 内可有 Bid.GSP、Config.GSP、FuncData.GSP、GBQ_*.GSP、GTJQtys 等。已验证成员存在，未验证从这些二进制内容完整还原组价的通用方法。取子目及构成时用同工程的导出 XLSX。原计价文件、导出的报价明细和企业测算成本属于不同层次，不互相改名。

### 5.1 计价目录

| 识别特征 | 主要内容与用途 |
|---|---|
| 封面、扉页、表01系列 | 文件性质、编制说明、计算规则。区分最高投标限价、投标报价和其他版本 |
| 表02、表03 | 建设项目→单项工程→单位工程。项目规模、金额、其中金额、可能有单位造价或评标价变体。多个版本选其一 |
| 表04 | 单位工程费用控制。分部分项、措施、其他、税前、增值税及合计。“其中”行属于上级费用 |
| 评审材料表 | 招标编码、材料名称、品种、质量、单位和备注。评审范围未必覆盖全量材料 |
| 表08-1 | 清单项目特征和量价。带分部版供分组，不带分部版供对照，不叠加 |
| 表09 | 综合单价分析，含已套定额子目及材料费明细。按项目块循环，可跨页、跨工作表 |
| 表10、11 | 措施项目与费用构成；原总价、计算基础、费率、工料机、管理和利润 |
| 表13、13-1～13-6 | 其他项目汇总及暂列金额、材料暂估、专业工程暂估、计日工、总承包服务和合同约定项目 |
| 表14、15-1、15-2 | 发包人供材、调价材料、基准价格与风险幅度、价格指数及权重。基准价不能直接当实际采购价 |

编号是识别线索，可能因产品、地区、导出方案改变。以标题、字段角色和实际层级交叉核对。这些表不保证每次均导出；空白附表也不等同于一项费用为零。

### 5.2 在实测布局中怎样读一条清单

下列列号用于解释当前读取器验证过的版式。先看 --schema，脚本发现不兼容的关键列时停止，不得盲套。

| 来源 | 字段定位 |
|---|---|
| 表04 | A 序号，B 汇总内容，C 金额，部分行 E 暂估价。合计可能出现在 A 列说明行 |
| 表08-1 | A 原序号，B 完整编码文本，C 名称或分部标题，E 特征，G 单位，H 数量，J 综合单价，K 合价 |
| 表09 项目头 | A 为项目编码标签，B 为编码值，F 名称，M 单位，P 工程量。结束边界取下一个项目头 |
| 表09 定额区 | A 编号，B 名称，C 定额单位，D 每清单单位耗量，E～I 子目单价组成，J/L/M/N/O 为该子目折算的人工、材料、机械、管理、利润，P 计价依据 |
| 表09 小计与综合单价 | 小计行 J/L/M/N/O 是每个清单单位的五项组成。“清单项目综合单价”行 J 为原单价。不要与上面明细重复求和 |
| 表09 材料区 | B 材料名称、规格和型号，H 单位，I 每清单单位耗量，J 单价，N 合价，P 备注。材料小计、暂估金额小计不能当材料行 |
| 表11 | B 编码，C 措施名，D 计算基础，E 原百分数，F 原价，G/H/I/K/L 为人工、材料、机械、管理、利润。只累加明细，不加上级汇总 |

以单位工程和完整清单编码为键，保留原序号、表名、工作表内行号。项目编码为文本，保留前导零，已验证 12、13 位。表 09 续表先核工程名称、页号和总页数，再按实际页号排序、拼接项目块。一个项目可以跨表，项目头、小计、子目和材料各自保留来源。表头重复、页脚和“分部小计”不作明细。编码相同多次出现时先查层级；不同编码即使名称、数量和金额相等也不能自动删除。

表 09 的 summary.counts.quotas 统计定额套用行数。summary.unique_quota_codes 只对本次范围的原编号去重。一个编号可以被多条清单套用，汇总用量和组价时保留每次套用。跨计价依据比较时要同时核对 basis、quota、name 和 unit。

表 08-1 的 source_group 是原分部。有“整个项目”或无分部时保留原始归属，按需用 --group-by prefix 取编码前四位、item 取前九位作分析组。前缀只提供汇集键，不直接推断工种、合同包或专业名称。分类前后，清单行和原金额均不得变化。

## 6　GQI 导出的计量 Excel

第一步只认表头，不按工作簿第几页判断专业。对带有电气、弱电、消防、给排水、采暖、通风等字样的页分别识别。

| 形态 | 表头样子 | 还原方式 |
|---|---|---|
| 明细 detail | 项目名称、工程量名称、单位、工程计算式、工程量 | 按字段名取值，列序可以改变。原式保留文本，数值单独读 |
| 长表 summary | 项目名称、工程量名称、单位、工程量 | 一行一个指标。类别、系统、规格的层数按实际分组保留 |
| 宽表 matrix | 项目名称后接多个量名，如长度、展开面积、线缆小计、预留、线缆合计等，单位常在表头 | 转为每个非空指标一条记录，保留源行和完整量名。总量与其中项按业务选一个口径 |

实测明细页的分类行将同一个标签重复填入整行。首组由类别、楼层、系统和末级分组组成。下一批数据前若只有一行标签，就只替换最后一级；两行则替换系统及末级，三行则从楼层开始换。切换工作表先清空上下文。电气末级可能形如“回路-箱名”，给排水可能是管号，通风可能是风管编号。保留整串，不按连字符盲拆。汇总表的层级顺序可能不同，保留 groups 原序列。

按同一类别、楼层、系统、支路、规格、工程量名称和单位确定范围。“管内线缆小计”“预留长度”“线/缆合计”存在包含关系。横向、竖向或多芯线的系数请查原式和专业数量表。导出的 expression 保留原式文本，value 取工程量列原值。分段显示取位可能使按文本重算的和与原值略有差异。先对照原表小计、预留和合计，再记录差额及原行号，不用重算结果覆盖原值。只有汇总时不能反推每一段路径。

## 7　遇到新版本时的记录单位

先记录文件签名、产品版本、内部成员、表头层级、字段名、含义、单位、关联键、空值约定、叶子与汇总关系、最小验证样本和失败条件。用另一份同类文件复测。若只是文件名、工程名称、数量、排序、行数或用户模板改变，不新增解析分支。若结构确有变化，先保留最小脱敏测试，再更新对应读取器和本地图。未经验证的键或表只标为线索，不加入计算。
