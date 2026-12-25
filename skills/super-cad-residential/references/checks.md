# 施工图清单与离线辅助

在技能根目录执行，示例输入和输出替换为工作目录实际路径。离线核查工具均不操作 DWG。

## 楼梯大样核对

楼梯大样按[逐跑复核](stairs.md)建立 stair 字段。总清单核对时自动执行 [stair_check.py](../scripts/stair_check.py)。每条楼梯一份连续标高链。单验时传该字段的 JSON 文件。读图、遮挡和资料充分性仍需实图逐项判断。

楼梯大样有防护或栏杆时，给每跑一项 rail_style，id 对应 stair.runs 的 id。sample 与 actual 分别取范图、重开成图在本跑的不受遮挡区域。每侧给 span 两个递增的 X 值、edges 该跑全部可见杆件线段 [x1,y1,x2,y2] 和 shot 已登记于 closeups 的不同截图路径。统一为梯跑水平投影沿 X 轴的局部坐标，剔除邻跑、墙和尺寸，勿过滤跨中杆件。[样式检查](../scripts/rail_style.py)对照区间四分点、中点及四分之三点的斜线数和区间内竖杆、横杆的有无。转角短平段在区间外另对图查。

### 大样图元与做法

楼梯平剖大样另填 component_style。按工作范围从重开图独立取 scope 句柄数组，含相关块内定义。按视图和作用分 groups，每组给 id、sample 与 actual 对象数组。每个对象填 h、type、layer、attrs。attrs 只列须相同的可回读属性，例如填充名和比例、线型和线型比例、字高和宽度因子。相同表达才放同组，每种范图样式均须命中，成图句柄不能漏列、重列或越界。图框按用户自配图框原块或国标纸幅边界单验，项目专有项另列依据与核验，不能用成图自身作样本。检查范围与重开总表作差，逐个说明未入组对象。

[component_style.py](../scripts/component_style.py) 的 audit_components 检查分组和属性。清单整验自动调用。截图和几何另验，尤其核对切到与投影、净高最低点、材料交界和节点详图。修订时用旧图的真实差异复测检查能否识别。

## 面积表核对

住宅标准层的 frame.boxes 单列“面积表”，总清单同时附 area_table。运行原有 native_audit.py 即检查[面积数据](../scripts/area_check.py)。只验表可调用 audit_area(area_table)，空列表表示填报一致。待核仍纳入总清单 pending，缺依据的正式结论继续保留。

- rows 逐户型、total 合计，各含 name、count、values、pending。values 依次为 indoor 户内、balcony 阳台投影、suite 套内、gross 建筑、share 公摊、efficiency 实用率、balcony_ratio 阳台投影占户内。每项填重开值或“待核”。pending 将各待核键映射到具体原因。
- 默认按[本层图算](sheets.md#面积统计)。area_table.core 填该服务范围内实测核心筒平方米，逐户型 measured 填未舍入单户 indoor、balcony，另有明确折算系数时填 area_table.balcony_factor（默认 0.5）。脚本按户数从原始量重新计算各项。核心筒范围不明填 null，仍验套内，其余受影响项注明原因。多组分别验算，再按整层总量复核总表。百分比统一为百分点，校核至两位小数。
- 仅在项目另有专项口径或基础边界残缺、不能采用本层算法时，用 area_table.project_basis 写明具体依据，省去 core。此时 measured 填各项独立量算值，含有依据的实用率，合计实用率写入 total.measured.efficiency。缺依据的键省略，并逐格注明原因。
- printed 从终版 PDF 放大逐行核录，末行合计。每行按表头为户型、户内、阳台投影、套内、建筑、公摊、实用率、户数、投影占比。数字用数值，“待核”用原文。不得用预期值冒充重开或实印记录。脚本不判断工程口径和图面可读性。

可在技能根目录调用同一计算函数。下例验证中间值不提前舍入。

```python
from scripts.area_check import calculate_floor
floor = calculate_floor([
    dict(name="A", count=1, indoor=98.01, balcony=14.77),
    dict(name="B", count=1, indoor=97.84, balcony=14.94)], 41.63)
assert floor["rows"][0]["suite"] == 105.395
assert floor["total"]["gross"] == 252.335
```

## 交付前局部放大检查

每次交付图纸都执行，含待核稿、局改和再次交付。按图幅先列应检部位，逐张留证。同版已有合格截图可复用，仍须打开看清细节。整图缩略图、只看代表户、只看对象统计、机械放大低清截图均不能代替。

1. **定范围** → verify: 新图按整图分区连续看，相邻视窗保留重叠。平面逐户逐间，含镜像户、阳台、设备区、透空边、公区、楼电梯和管井。立剖逐层逐跨核转折、洞口、高差和收口。大样逐节点，表格逐区核字段、行列与索引。套框图另查图签、说明和切边。局改仅覆盖改动处、相邻交接及联动实例、视图和表格。
2. **逐处看图** → verify: 重开交付 DWG，在天正里缩放到能分辨墙边、门弧、断点和每个标注数字，保留足以判断关系的邻接范围。对原图查位置、方向和增漏，对用户自配同类范图（或通用制图规范）查图元与表达。平面按[开门、家具与通行](plan.md)逐门核两侧空间、干湿分区、敞口与铰链，不能只查碰撞。另查柱墙错位、洞口或投影未断、设备与板界、漏字叠字、标高数字和尺寸落点。交付 PDF 时放大相同部位复查印面线宽、填充、字体及遮挡，另存印面局部图证。
3. **修正复查** → verify: 记录部位、具体发现及修正结果。可确定的错误改天正源对象，查同类位置，保存重开、同位置复拍，重出受影响印面并复核。保留修前图。旧记录随文件变化失效，复核后再绑定新版，不得只改摘要。缺资料的设计条件另列待核，不得把漏检或可修错误转作待核。

每张图在清单中填 `closeups`。应检范围取 `rooms.plan` 全部房间和 `closeups.plan` 补列部位的并集。无房间时用后者。DWG 和 PDF 同交时在 `files` 列两份文件，印面检查另列带页码的部位。每处填实际打开过的局部截图、该图摘要、具体观察和复核结果。相邻房间可共用看得清的局部图，逐间写结论。已有 `rooms.observed.shot` 可直接引用。示例摘要须替换为实值。

```json
{"closeups":{"files":{"成图.dwg":"受检文件SHA256"},"plan":["前室井门"],"observed":{
  "前室井门":{"shot":"复验/前室.png","sha256":"局部截图SHA256","finding":"井门改向后复拍，开启弧避开入户门，门号完整可读","ok":true}
}}}
```

路径相对清单目录，摘要用 `Get-FileHash -Algorithm SHA256 -LiteralPath 文件路径`。默认命令同时查放大记录。局改或待核稿可用 `python -B -X utf8 scripts/native_audit.py --closeups-only sheet.json` 单查此项，不能替代其他适用验收。脚本用 Pillow 解码截图，核计划覆盖、结论及文件摘要，不能判定画面内容或代替实际看图。缺图、失效、漏区或未复核时先补查。交付说明列出覆盖范围、修正和留证位置。

## 逐间清单

命令行模板另含 `delivery=成图` 和 `frame`，按[整张排图](sheets.md)填重开读数。单独执行 `python scripts/frame_check.py frame.json`，或将同一内容放入总清单的 frame 字段。明确只做局改、单构件测试时可省去这两个字段。旧清单未验套框时需补录，不能据旧结果放行整张图纸。

新平面模板含 `rooms`。户型完整验收必须填写，旧清单先补录。无户型的其他图种或非居住屋面可省略此节。按[逐间复核](plan.md)先定 plan，重开后从门窗库、洞口宿主、实际位置和块定义独立取得 observed。共用门分别计入两侧，禁止复制计划充当实测。设施编号可附方位或子区，例如“西花池外地漏”，透空区也列空数组。保留原图定位和改前截图，shot 指向重开局部，sample 指向同类范图实物。

```json
{"rooms":{
  "plan":{"厨房":{"doors":["南推拉"],"windows":["北外窗"],"fixtures":["北双盆","东灶"]}},
  "observed":{"厨房":{"doors":["南推拉"],"windows":["北外窗"],"fixtures":["北双盆","东灶"],"shot":"复验/厨房.png","sample":"平面大样/厨房.png"}}
}}
```

默认核对脚本检查区域、分类、重复、遗漏、多画、跨区错放及图证索引空缺。还须打开证据逐间看图、实量扫掠和分隔开口、核实板承托，索引非空不能证明图面正确。每次修改连同同类部位和相邻房间复跑，留存失败项及回读结果。

## 几何检查

平面总清单自动执行[墙厚与楼电梯检查](../scripts/plan_objects.py)。actual 的每段 TDbWall 均填 props.LeftWidth、RightWidth。仅特殊段在 wall_exceptions 下以该墙 id 登记 width、basis（图示、结构或委托）及 evidence（具体图号、部位或要求）。无例外填空字典。

coverage 的楼梯项列各楼梯主体 id，电梯项列各天正电梯对象或专用层门 id。无此部位按真实范围填写 exclude 及原因。V7 组合输出还须在 lifts 下以层门 id 登记 command（TElevator）、trace（命令截图路径）、host（宿主墙 id）、door3d（实读 $TCHSYS$LDOOR3D）、cab 与 weight（轿厢和配重的部件 id 数组）。所有部件另归入设备与构造。脚本查记录完整性，实测须核对命令前后增量和重开实体，不能仅填名称通过。

用重开实物独立取数，单位统一为毫米。随包 [swing_check.py](../scripts/swing_check.py) 用 Shapely 离线量测，也可用能完成等效运算的 CAD 几何工具。

1. 将门弧圆心、起止点和按世界坐标取向的有符号弧度传给 `arc_sector`，精确直角门也可用 `sweep(铰点, 闭扇端, 开扇端)`。镜像后重新定转向。合并全开扇的实际厚度，逐对求交和最短距离。保存句柄、房间、冲突对、最近间距。弧线离散近似，临界点回到原图精测。
2. 用 `passage(可用面, 障碍轮廓列表, 起点, 终点, 试探直径)` 检查两点间能否通过指定直径的圆。传入 Shapely 面及平面圆心坐标。墙内扣出实际可通行洞口，保留窗、非本层板界和门扇。分别检查门洞、转身处与家具使用面，不能仅挑一个可达端点代替逐间复核。
3. 汇总参与量测和未参与的部位，区分开启范围重叠、净距紧张、设计偏离与需提资复核。核对脚本只认传入的几何。无门扇五金、柜门做法、适用条文等依据时不得宣称可施工或规范通过。

## 画前建清单，重开后核实

新绘及深化使用默认核对。先按每张图的实际范图和适用规范填应画内容，再生成实际记录。可用下列命令起草模板，图种选平面、立面、剖面、大样或门窗表。屋顶和户型选平面，墙身及楼梯详图选大样。多图分别核查。

```powershell
python -B -X utf8 scripts/native_audit.py --template 平面 | Set-Content -Encoding utf8 sheet.json
python -B -X utf8 scripts/native_audit.py sheet.json
```

- sheet 标图种。coverage 按范图和规范增列类别及部位，模板仅是起点。每项填对应的 expected 编号数组，如 `"柱":["主卧窗端柱","门厅柱"]`。也可一项指向多个对象，同一对象可以服务多个适用项。逐部位另核几何、数量和表达，切勿有一个实例就算全类已画。
- 只对实际不适用的项写 `{"exclude":"本项目为无外挑的内墙节点，无栏板"}`。人工复查排除理由，未提资不能排除。pending 列待定部位、原因与补证条件，全部落实后才为空数组。即便脚本通过也要检查每一项标注、几何、图面与规范依据。
- 平面“柱”“剪力墙”“普通墙”分别指向嵌套后的真实构件。把范图与本项目核定的材料填入 props.Style，保持天正回读用字。门窗编号核可见文字及所对应洞口。立剖和节点按各自样本，不强套平面对象。
- 每个 TDbSymbElevation 在 actual 的 props.Text 提交原生标高正文。默认检查拦截空值和只有 H 等无数字标注，数值、正负号、基准及实际可见性另核。

## 逐件字段

[清单核对器](../scripts/native_audit.py) 比较两份独立数据。expected 来自范图取样与项目设计，actual 来自重开文件后的实际遍历。按目标位置、用途和实例路径配对，不可用预期回填实测。包含所有目标对象及范围内多出的图元。类使用同一口径，代理状态单独传 proxy。嵌套时用“参照路径/句柄”区分共享定义。属性只写已确认的目标值，数值先按项目精度统一单位。示例仅展示结构。

```json
{
  "expected": [{"id":"门厅柱","sample":"平面范图#示例句柄","class":"TDbColumn","layer":"A-柱子、梁板边线","props":{"Style":"钢筋砼"}}],
  "actual": [{"id":"门厅柱","handle":"B1/4A","class":"TDbColumn","layer":"A-柱子、梁板边线","proxy":false,"props":{"Style":"钢筋砼"}}]
}
```

上例仅显示两组对象字段，须填入前述模板。涉及结构和相邻墙柱时另填[交接关系和实测截面](joints.md)。交付按默认命令或 `audit_sheet(manifest, base_dir=清单目录)` 同时核对接头和放大记录。未传目录且无 delivery、closeups 的函数调用仅作过程检查。返回 0 表示所交清单一致，1 表示有缺项、未决或差异，2 表示无法读取清单或参数错误。`--objects-only` 和 `audit()` 仅查对象，不能用于交付验收。

## 从图片复刻后核位置

[overlay_check.py](../scripts/overlay_check.py) 用 Python 与 Pillow。按保存回读的实际边线生成 UTF-8 JSON，递归应用块基点、旋转、缩放和镜像。平面取墙两面和收头，立剖仅用于支持的可比轮廓。标定用相距足够远的两个对应点，另在独立方向找复核点。CAD 单位 mm，Y 向上，图片左上为原点。

示例几何和标定分别为

```json
{"entities":[{"role":"wall","type":"line","start":[0,0],"end":[4000,0]},{"role":"window","type":"line","start":[1000,0],"end":[2000,0]}]}
```

```json
{"cad_points":[[0,0],[4000,0]],"image_points":[[20,500],[420,500]],"check_points":[{"name":"纵向","cad":[0,3000],"image":[20,200]}]}
```

```powershell
python -B -X utf8 scripts/overlay_check.py --image source.png --geometry edges.json --calibration anchors.json --output check.png
```

wall 红，window / door / opening 青。也可用 polyline（points、closed、各顶点 bulges）、arc（center、radius、start_deg、end_deg、可选 clockwise）和 circle（center、radius）。输出和同名 .report.json 须为新路径。查复核点误差、越界与遮挡，再看整图局部。这里只做相似变换，不能证明轮廓全对或替代畸变校正。

## 排查平面墙柱断口

[audit_wall_edges.py](../scripts/audit_wall_edges.py) 用 Python、ezdxf 和 Shapely 2。输入独立、已原生展开的同一平面毫米 DXF，仅选真实截面边线。若同层混有投影、门窗线或不同楼层，先按对象在分析副本分离。按实际层名重复传参。

```powershell
python -B -X utf8 scripts/audit_wall_edges.py check.dxf --wall-layer "A-墙体" --wall-layer "A-柱子、梁板边线"
```

仅当单位未声明且已从尺寸证实为毫米时用 `--assume-mm`。`--raw` 保留原精度。返回 0 表示所供拓扑通过，1 表示几何或分区异常，2 表示输入无法检查。查 loose_endpoints、各类 bounds 及近似曲线，共边也会产生 overlap_length_mm。

如需查房间连通，另加 `--rooms zones.json`。以实际坐标提供 `{"zones":{"客餐厅":[[1500,2000],[4000,2000]],"卧室":[[7000,1800]]},"seals":[[[5000,600],[5000,1500]]],"extra_layers":[]}`。每个连通区放一组内部点，开放客餐厅同组，封口仅跨实际洞口且两端落边。room_check 为空代表未查。闭合成功不能排除错封门、整段漏墙或重线。
