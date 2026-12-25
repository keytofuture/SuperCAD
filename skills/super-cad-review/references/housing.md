# 住宅清单与计算契约

## 先固定住宅范围

先按[住宅矩阵](scope.md)认定用途。将以下 housing 对象写入同一份 roster.json，和 frames、objects、routes、adjacent 同级。在原始清单封存前逐区回查批复、图签、项目说明及可见平面。全量及含专业配合的专项还需按[实际层与接口台账](tower.md)填写 levels 和 interfaces。真实用途与对应关系由执行者核证，脚本只能验证登记、数量和关联。

- use 取 residential 或 mixed。works 取 new、retrofit、extension、existing 或 combined。source 须为已登记图框的来源，locator 与 proof 记录用途、建设性质的实际图证。混合项目另写 boundary，标出住宅、接口与不审部分。无共用或相邻影响时须给 separation 及图证，不凭独立门牌认定。
- mode 默认为明确填 full。仅在用户明确限专项时用 special，同时给 request 保留委托原意、topics 给出受托专题代码数组。共用部位专项没有户内图时可在 served_homes 写清服务的住宅单元与证明。纯非住宅和整套用途无法确认的项目不建住宅审查批次。
- zones 每条有唯一 id、role、objects（非空对象 id 数组）及 proof（所在层、位置、用途与依据）。每个图面对象恰属一个区。home 的 id 为真实住宅户实例，复式同户跨层共用该 id，同型不同户必须分开。common 为住宅公区及整栋住宅资料。interface 为住宅相关的跨用途设施，serves 指向一个或多个 home 的 id，proof 写明直接或经共用构件的影响路径。多户共享实体只登记一次，按不同使用工况拆检查。仅核接口时可用可证住宅位置作为 home 范围锚点。combined 须在每个受审区另给 works，拆开新建、改造、保留和扩建部分。
- 无关外部区域登记 role=outside，只列 kind=zone 的边界核对项，状态 X，给 exclusion 与 exclusion_fact。局部用途存疑用 pending，同样仅登记区域，未查明留 U，确实缺设计依据才 B。不得把这两类对象借作通行边或终点。对住宅有影响却未查清的边界另记受影响的住宅检查，不得按无关排除。
- 用 building.py index 冻结。每一个非 company 的 scope 检查都须对应 objects 中的 id 和 checks 项并引用所在图框来源，反查差集须为空。每项专题义务在 scope 另填 housing_topic，取[矩阵](scope.md#住宅专题)首列。全量覆盖全部专题及 full_project 的各 family。专项覆盖所选专题、图框及其关联的检查。企业父行只关联子项，不代替图面专题。X 仅表示有证排除。遗漏任务仍记 U，不能靠删除对象、改专题或切专项过验收。

仅当用户明确只查不涉及通行的局部专项，例如厨卫叠置时，可将 routes、tests 和建图用的 registrations、links、terminals 留空，按专项保留跨层配准和测值证据。专项含 escape 或 access，或实际登记了路线或可达性探针时，仍须逐段核验。全量不允许用空路网绕过通行审查。

## 逐层逐户计算

1. 对照轴网、单元、楼层范围、入户门及上下层楼板范围。标准层在实际所在层展开，逐一核上下层变化。复式层内交通、洞口、套内梯和公共梯独立建对象。对每一户明确实际入户层，不以复式内部上层代替。房间对象以独立触发的检查列入清单，所有套内房间均核可达性；防火距离的法定起点按条文选取，不能将每扇套内门都按户门或疏散出口审查。
2. 逐间按[量测原则](geometry.md)用 plan_checks.enclosure 量闭合内轮廓，扣不可计入部分。异形房间包围框不得充当使用面积、短边或通道净宽。门扇同时开启用 section 求受阻区间并集，再核连续净带。自然通风按可开启有效面积、房间地面面积和阳台组合分别核对，不能用窗洞面积或采光面积代替。
3. 对每间卫生间使用[住宅复算工具](../scripts/housing_measures.py)的 bathroom_overlay。按实际相邻楼层取上层卫生间和所有下层候选房间。先核厨卫轮廓、阳台、挑空、管井、上下层户号。输入 upper 单个对象及 lower 非空列表，均给 id、frame、home、use、loop 和可选 holes。轮廓用毫米，首末同一点。上层 use=bathroom，下层用 bedroom、living、kitchen、dining 或已确认的 other，未知用 null。home 为实际住宅户实例键，未知用 null。registration 含 frames=[上层,下层]、controls=[上层对点字典,下层对点字典]、holdout=[上层留出点,下层留出点]、tolerance（毫米）、adjacent=true 和 proof。按图证确定相邻关系，不可仅靠排序。
4. 对照返回的映射、残差、area_mm2 与下层坐标 witness 回图。other_household_overlap 是异户重叠候选，same_household 仅排除这条异户前提，另核防水、隔声和楼板。verify_edge 复核贴边、误差及微小交叠。verify_use_or_household 先查上下户关系和房间功能。没有取到全部下层候选或配准失败时单列缺口。不得把几何结果直接涂色。
5. 对同时承担疏散的住宅室内公共楼梯调用 stair_branches。entry_rise_mm 是最高入户层楼面至室外设计地面高差，fire_height_mm 是按防火口径核实的建筑高度。二者单位毫米，未知填 null。sides 取 one_rail、two_walls 或 unknown。返回 housing 和 fire 两条独立复核分支。用内置梯宽模板时将三个输入、proof 及 locator 写入 scope 对应行的 stair。同一实体梯段用同一 id，可用一个检查的两条引文，或按两种义务分成两个 check，实际均须复核。stair.duty 默认 both，脚本合并对账两套模板与条件。确有依据只适用其中一类时，给 duty=housing 或 fire 及 reason 说明单独适用原因。建设时点或非标准分支需要人工定性时，成组核原文并用独立手核计划，保留两个分支的真实处理，不混用单个模板冒充成组复核。分支不明时不得选宽松模板，区间跨界时并算、列缺口。套内梯与室外梯另核。户门或层高模板须与所处工程性质一致，其他情况逐条核原文。不得用未校验图块属性补高度。
6. 可从技能根目录运行 `python -B scripts/housing_measures.py cases.json`。输入非空数组，每项以 op 指定 bathroom_overlay 或 stair_branches，args 按上文命名传参。将完整量点与变换写入 raw.jsonl，逐个补回未命中，不从问题表生成输入。采用的条款、适用条件、例外和读数仍经 review_basis 与 obligation_check 复验。

## 验收

- `python -B scripts/building.py index WORK` → verify 用途有证据，所有图框、对象、住宅区域一一对照，独立清单封存。
- 执行[整套流程](full_project.md)，再运行 `python -B scripts/joint_audit.py WORK INPUT` → verify 返回码 0、housing.gaps 为空、housing.mode 与委托一致、逐专题分项和原始清单一致。仅有专题出现无法证明对象齐全，另按实际套数、楼层数、门窗表与原图独立反查。
- 发布前 → verify 报告明示校审对象、住宅受审范围、接口和未审边界。专项标题须写明专项，混合项目不得宣称整座综合体合规。按实际问题逐一列证据、量算、条文、处理方案和复查条件。图纸未通过全量验收时只提交缺口说明。
