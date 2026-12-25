# 按图框分张和成套输出

执行者生成以下工作文件并在工作目录运行，用户只需指定图纸和范围。纯检查不要求提供可打印文件。仅有 DWG/DXF 而未请求打印时直接按[逐张复核](preflight.md)输出台账和问题，不为运行 PDF 脚本额外打印。

## 一　识别图框、图签和顺序

- 在已核实的天正环境按[DWG 读取步骤](dwg.md)遍历模型和所有布局。读取布局纸张与打印范围、纸空间图框、视口、块名和有效名、属性、动态块可见状态、旋转比例、外参和拼线。按实例变换角点，追溯嵌套及镜像，检查图签位置。以布局实际纸面为准，防止把视口内的模型框再输出一遍。逐个核对无法读取的自定义实体。
- 有同版 PDF 或 DXF 时先离线提取候选。脚本用 PyMuPDF 和 ezdxf。本次离线回归环境 PyMuPDF 1.28、ezdxf 1.4.4。先探测当前解释器；缺包时使用可用本地环境，勿为此修改 CAD。下文 `$scripts` 取本技能实际目录下的 scripts 绝对路径。输出路径用新名称。
  
  ```powershell
  python -B -X utf8 "$scripts/find_frames.py" "整版.pdf" "候选.json"
  python -B -X utf8 "$scripts/find_frames.py" "同版.dxf" "框块.json" --names '图框|图签|BORDER|TK'
  ```
  
  PDF 提取整页和可识别的轴向矩形，默认忽略占比不足 1.5% 的矩形，密集拼版可加 `--fraction 0`。DXF 辅助查各空间顶层匹配的块参照与闭合轻量多段线。扫描件、散线、任意旋转、匿名块、分离图签、嵌套框和异形加长纸要另按原图复核，块外包框可能含外伸文字。
- 依次查纸张外边界、内框、装订边、图签或封面特征、纸张尺寸和相邻图框。不能把最大矩形、内框、图签格、视口或详图边界直接当成纸张。只剩内框时按已证实的模板及边距复原纸界并复测。找出框外散落标注、错位图签和纸外主体，避免漏裁、切字和邻图混入。斜框、镜像、偏转视图先核出图坐标系，无法保证正向时用已核实布局或单页，禁用轴对齐大包围框硬裁。
- 顺序优先当次发图单和目录，次取图签专业、楼栋及自然图号顺序，再用明确的排版阅读顺序。保留原始图号与前导零。跳号不直接判缺页。多册按册分组，合法重号使用经核准的专业或分册限定标识同时保留原号。无编号封面可用明确的册内索引，勿回写虚构图号。合订总册另建全局页序。排序依据及争议记入台账。

验收 → 每一张都有源版本、唯一范围、纸面方向、实际毫米尺寸、图签依据和页序。只在确认后填 `verified_frame`。无框单页按已确认的整页纸界处理。设计内容需要另排版时先列缺口，禁止自动缩印。

## 二　选择来源

1. 同版、合适纸幅的打印 PDF 可直接分张。每张原始单页也可来自不同文件。PDF 只作图面及打印检查，不能证明 DWG 内部构件关联、图层、真实比例或外参状态。
2. 需要原生 DWG 出图时按下节执行，输出 `plotted.json` 进入第四节。多份 DWG 各留独立快照和配置记录，再把全部分张来源转换到同一计划的路径基准，核总目录并重排全册 `order`。前后校对原 DWG 与打印页。DXF 只用作辅助，不用重绘、屏幕截图或模拟字体替代原生 PDF。
3. 若只有 DWG 且缺少同机核实的静默 PDF 配置，先交可做的复核、范围、图框台账及缺件说明。不要试打印、代改个人配置、拼接截图或宣称已出图。

## 三　天正原生 PDF 适配器

遵守[天正会话和后台出图](../../super-cad/references/session.md)。先复用已核验环境。仅在确需且能隔离的前提下，借用同级制图技能的[后台会话脚本](../../super-cad-residential/scripts/tarch_background.py)和用户核实的天正入口。不得把当前前台工作图直接交给适配器，也不要新开第二套可写原图。适配器只在已核实的隔离桌面、同一解释器、同一宿主中对**已准备并处于活动状态的临时打印快照**工作，不负责启动、开图、保存和关闭。需 Windows、pywin32、psutil、PyMuPDF。缺少依赖、已有用户命令、权限或配置冲突时保留原状。

- 在会话独立工作目录内建立 `job.json`。核对 `host` 的 progid、profile、pid、hwnd 与后台记录、天正菜单、工作空间及实际配置。`original` 为被保护 DWG 绝对路径，`snapshot` 为独立快照相对路径，`snapshot_sha256` 取打印前哈希。快照须与授权版本一致，解析相对外参和字体，检查图层及视口覆盖，保持未改动已保存。`exclude_layers` 列实际应排除层。QA 层与排除层须已禁打、关闭或冻结。不得通过修改原图实现。
- `setups` 是具名配置表。每个配置写入实际 `layout`、`device`（已验证 PDF.pc3 文件设备名）、`media`（驱动规范纸型名）、`rotation`（0/90/180/270 度）、`style`（匹配该图的 CTB/STB，明确不用才为空字符串）、`lineweights` 布尔值、`width_mm` 和 `height_mm`（旋转后）。核实可打印边界、留白、原点、比例、线宽、透明度和颜色；不得默认统一 A1 或黑白。
- `evidence` 写本机该设备、驱动、纸型、样式及设置无交互、无自动打开的实证路径与结论。逐项核实后才记 `silent_verified`、`no_auto_open`、`pdf_to_file` 和 `print_layers_checked` 为 true。打印机名称、脚本返回或一个布尔值都不能代替实证。原生同步输出只允许在已隔离的后台会话且 `BACKGROUNDPLOT` 已为 0 时执行，不改全局变量。
- `sheets` 每行按第四节给出 order、number、title、width_mm、height_mm、verified_frame 并以 `setup` 引用配置。模式由配置的 `mode` 指定。`layout` 模式每个纸空间布局一张，按已设纸张原点 1:1 出。`window` 模式再填配置的 `axes_checked` 和 `units_per_mm`，每行给 `window` 即打印坐标下左下、右上四个数。毫米模型按 1:100 打印时每纸面毫米对应 100 模型单位；米制模型同尺度对应 0.1。先验证单位、UCS、视图扭转、横竖和原点，不能直接挪用 PDF 坐标。
- [适配器](../scripts/plot_frames.py)按 Autodesk 的 [SetWindowToPlot](https://help.autodesk.com/cloudhelp/2020/ENU/AutoCAD-ActiveX-Reference/files/GUID-9F4784EE-3203-4C7C-A27E-720B25BB1BD9.htm) 顺序先设窗口再设打印类型，通过 [PlotToFile](https://help.autodesk.com/cloudhelp/2020/ENU/AutoCAD-ActiveX-Reference/files/GUID-85A6B1AF-80AA-4F56-8305-6EFD4A4D8CF8.htm) 输出当前布局。在已核实的会话目录生成并审阅下面的客户脚本，替换目录占位。`$hostScript` 取上面后台脚本的实际路径。只在上述条件成立时执行 `python -B -X utf8 $hostScript $record --client $client`，其中 record 是已有会话记录，client 为该客户脚本。

```python
from pathlib import Path
import sys
sys.path.insert(0, r"<实际技能目录>/scripts")
from plot_frames import export
record = Path(sys.argv[1]).resolve(strict=True)
export(record, record.with_name("job.json"))
```

每页回读宿主、布局参数、纸幅和 PDF，本批成功后检查 `plot-pages` 和 `plotted.json`。任何页失败保留诊断与分张，停止受影响的合册。无论成败均按共用规则清理本次临时文档，不将页面设置保存回 DWG，不动用户其他标签。验收还要实测 PDF 已知长度及边距，设备返回成功不能证明比例与内容正确。

## 四　复核计划和校样

`plan.json` 为 UTF-8。下例用于说明字段，假定一张横版 A3。由执行者替换成真实值，空 `checks` 表示尚未完成。可选字段无适用证据时删去。不要用例子数据作默认词表或应标规则。

```json
{
  "scope": "full",
  "catalog": [{"order":1,"number":"建施-01","title":"首层平面图","revision":"B"}],
  "terms": {"楼悌":"楼梯"},
  "sheets": [{
    "order":1, "number":"建施-01", "title":"首层平面图", "revision":"B",
    "source":"单页.pdf", "source_sha256":"换成来源文件的实际 SHA256",
    "page":1, "frame":[0,0,1190.55,841.88], "width_mm":420, "height_mm":297,
    "verified_frame":false, "checks":{}, "references":["建施-08"],
    "objects":[{"kind":"门洞","id":"H17","position":"2/B轴","required":["编号","定位"],
                "unique":["编号"],"labels":{"编号":["M1521"],"定位":[]}}],
    "chains":[{"id":"北侧总尺寸","parts":[3600,4200],"total":7800,"tolerance":1}],
    "missing":[], "findings":[], "blockers":[]
  }],
  "decisions":{}
}
```

- 页码从 1 开始。`source` 相对计划所在目录或用本地绝对路径。`frame` 是 PDF 按可见方向处理旋转后、左上原点向右向下的左上和右下坐标，单位 pt。按 pt × 25.4 / 72 计算毫米，宽高偏差上限 0.5 mm，不允许靠适配纸张消除差异。以实际页面精确边界为准，四舍五入不能超过原页。
- `catalog` 的 order、title、revision、discipline、project、scale 与对应行核对。`references` 放目标图号。`terms` 填经验证的易错词与建议。`objects` 填已核实的实例、应标项和关联结果，`unique` 指单个对象应有唯一取值的字段。`chains` 只填同单位、同方向、同边界的有效尺寸链。其余疑点、设计原文、证据路径和建议写入 `missing` 或 `findings`，附专项台账。脚本只辅助筛查，未配置词表不能当作已校对错字，未提供构件关联不能断言没有漏标。
- 默认 `scope=full`。逐张 `checks` 的键用[逐张复核](preflight.md)表中十个覆盖项原名，值为非空的实际检查结论、依据或不适用原因。未查项留空。只有用户仅委托导出时用 `scope=export`，仍须核目录图签、图层外参、版面比例、打印回读，其余标未委托。检查后要求出图不可降为仅导出。
- 用下列步骤递进，输出目录每次新建。仅审核时止于 audit。脚本不打开阅读器，也不将文件发给外部。

```powershell
python -B -X utf8 "$scripts/prepress.py" audit   plan.json 01-检查
python -B -X utf8 "$scripts/prepress.py" proof   plan.json 02-校样
python -B -X utf8 "$scripts/prepress.py" publish plan.json 03-成套
```

1. `audit` → 读 `问题清单.csv` 和 `逐张覆盖.csv`。返回 2 表示阻断，0 仍可能有疑点，1 表示处理失败。图号缺失重号、缺目录内页、叠框、纸型不符、哈希变动等先修复。对无法确认输出对象、丢失主体等不宜生成任何合册的问题，逐页写入 `blockers`，连校样也先暂停。不能靠填写结论绕开。PDF 无文本、字框相交、图签差异、无独立目录和索引缺目标均需复核。
2. `proof` → 有阻断不生成整册。允许存在待查项的 `校样_待复核.pdf` 只供检查，未在图内加水印。对照逐张源图和输出。PDF 分张以页面绘制内容为准，批注、表单、交互链接和可选图层可能不保留，裁边不用于隐私脱敏。设计信息依赖这些内容时改用经确认的签署前打印源。不要破坏签章。
3. 实看每一页，核书签跳转、页序、纸型、图名图号、图签、四角、装订边、已知尺寸、细线填充、天正字体、裁切和 QA 排除情况。细部用原尺寸或更高分辨率检查。预览缩略图仅供导航。将打印回读结论写回 `checks`。`decisions` 按 CSV 的 Q 编号逐条记排除证据或用户明确接受的例外，待查项需补证。禁止用批量“通过”替代复核。源版、取框、目录或应标依据变化时重审受影响页并更新证据，旧编号不能直接套用。
4. `publish` → 仅复核闭合时输出 `分张`、`预览`、`成套图纸.pdf`、`出图索引.json`、`合册校验.txt` 和两张 CSV。内部[合册程序](../scripts/assemble_set.py)按 order 生成图号加图名书签，逐页核单页哈希、尺寸、页序、书签及 144 dpi 渲染一致性。禁止绕过检查直接发布。对照最终分张与已审校样，差异页重新复核。任一页空白、重复、异常或漏页时不交付为成套。保留失败信息和重新出图范围。
5. 交付 → 分列应出、实出、排除、待定、未能出图及关键风险。给出合册、分张目录、索引、复核记录和校验文件的链接。说明哪些为原生天正打印，哪些来自已有 PDF。仅校样时文件名和回复均须注明。需要 CAD 前后对比时另按[实机截图](screenshots.md)执行。

离线维护验收可运行 `python -B -X utf8 "$scripts/../tests/test_prepress.py" -v`，不启动 CAD。原生链路需在有实际出图授权且已验证静默的目标环境另验。
