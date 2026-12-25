# 从住宅图面清单到整栋疏散复核

执行前按[住宅清单与计算契约](housing.md)登记 roster.json 中的 housing。住宅户内通达、户门至出口和公共部分分别建键。外部无关区和待证用途均不充当网络路段。

工作目录的五份输入依次为 sources.json、roster.json、building.json、scope.json、basis.json。办理补图时另建一批，整套重算。各源 DWG 和展开件都要登记。同一个人同时检查全部图纸。不要从历史案例、识别成功的结果或问题表逆造应查清单。未自动识别的对象由第二遍读图补入。工具负责核对图证和计算，仍须对照原图确认给定证据的真实性。

## 1　先做独立清单

逐图框列出层、分区、对象和义务。按轴网与可见梯号、上/下方向、落脚和建筑分区核对另一套由墙线、梯跑、门洞和引线重建的对象。楼梯同名、不同号、相似坐标均不得直接合并。涉及通行时至少抽一组应通、不可借用或未知的关系作独立复核。建立校审前的可见对象清单，不依赖审查输出生成。允许程序从原始图元批量写入，其识别依据须与被检查的识别过程独立。抽取失败仍留对象与 U。文件用 UTF-8 JSON。以下字段的最小可运行例见 [test_building.py](../tests/test_building.py) 中的 fixture 函数。

- roster.json 的 frames 数组逐图框给 id、source（登记文件名）、level（层或图种）、xy（图上 XY）及 proof（图签定位）。所有对象的 xy 用原始图框同一坐标系，统一长度单位。对象 objects 数组逐个给 id、frame、kind、xy、proof、checks（独立应查维度名列表）。kind 可用 room、passage、landing、door、exit、zone、point、table 等。一个构件在不同图框不同实例须分别编号。每个参与路径的转折、门前后测点、落脚和室外凭证各有明确点位。竖向落脚另给 ring，门另给 jambs、tips、tolerance。应查清单至少覆盖独立冻结的每扇门、梯跑、出梯及各分项。非平面专项也登记可见对象和义务，关系数组可空，排除须有证据。
- adjacent 是允许接续的相邻图框对数组，不能按文件顺序推层。routes 数组按应查起点和服务对象分别写 id、check（与对象检查键相同）、origin（起点对象 id）、actor（使用人群或具体工况）、vertical（是否必经竖向）、proof。全量、疏散或无障碍路线审查包含每个应查房间和出梯，不只挑能走通者。无需疏散的房间须有 no_route 理由并另关联 X 排除证据。按需在 tests 数组独立列 origin、target、actor、expected（布尔）、proof。不能计算不视作反例正确。
- 有同版门表、设备表或说明时，用 pairs 数组声明 id、check、a、b、field、match（对象对应证据）。比较两对象 attributes 的同一字段，先统一单位及表达，保留原文。缺数为 U，冲突为 N，一致仅证明该字段相符。没有表时主动核对图面互见标注及同一门型的说明，别造一个表充数。
- 执行 python -B scripts/building.py index WORK → verify 生成只写一次的 roster.lock.json，核对图源、清单与遗漏，再开始建图。增加或纠正对象必须另开批次保留前后差集。即使清单验收通过也另计未读的代理对象和未建模图幅。

## 2　建全楼关系，再核每个局部

按图框从可见墙、门和障碍做两种容差的 FloorGraph，调用 [assign_cells](../scripts/route_surfaces.py) 分组稳定锚点。保留被剔除的开口、无界面和未识别房间。原图核准后的面才能用于通行。无界面绝不自动当室外。封闭室外图证应回到实际界面、地形、去向及服务对象，不能靠剪裁框。每段连接均须 proof、service（谁可以走及依据）、actors（服务对象字符串数组）。禁止拿最近的文字点当作出口。

- building.json 的 registrations 数组按相邻层填写 id、frames（两个图框 id）、controls（两组同名不共线点字典）、holdout（未参与拟合的同名点 XY 对）、tolerance、overlap（落脚最小重合比例）、proof。按实测误差定容差，并查留出点、接续箭头和半层转换。错层、剪刀梯或投影多义时分开核，不能强连。
- links 数组逐有向段给唯一 id、src、dst、mode、share（同一物理梯、门厅或共用段共用一个标识）及以上服务证据。stair 段另给 registration、flow、landing、continuity。door 段另给 door（门对象 id），穿越测点由 src、dst 的 xy 提供。walk 段另给 ring、holes、boundary、radius，以实际净面校核可走路径。半径只用于检验通行带，路径存在不能代替全程宽度、距离或容量核查。
- 可用 surfaces 和 portals 自动生成步行与穿门连接。surfaces 每项有 id、frame、share、points（同面测点 id 数组）和 walk 段的面及服务证据。portals 每项 id 为门对象 id，points 为两侧不同已证实面上的点，bidirectional 须有依据，门扇朝向不自动决定人流方向。大空间按共用段拆分，不能让一整个楼层成为单一物理组。
- terminals 数组只收已核实出口，id 为 exit 对象，role 为 safe，另给 outside、discharge 和服务证据。用各起点真实 actor 筛选可走路段及终点。排查两门同梯、两梯同门厅、跨区借用、末端回流、分叉后复汇。不能通行的物理候选分别给有证据的排除或补件。dispositions 可按 id、check、proof 关联相应 X/B 复核。无合法终点证据不造终点。
- 执行 python -B scripts/building.py run WORK → verify 回读 network.json 的 links 对应边、每个起点可达路径与 frontier、dead_ends、flags、faults。一个起点可同时缺首段、跨层和终点。保留必经节点、共用实体、共用门和共用通道。再剔除全部逆向门核验 forward_paths。若各并行路线均有逆向门则 signals 提示，局部开向和例外须独立判断，不能直接转红或宣称全程满足。报告共同依赖只作复核提示，仍按适用条件和例外分别核查。局部穿门和全程各设检查键，不能互相替代。按有据路径回查所有房间候选门、有效出口及其最近边距、逐门开向、断面、总宽度、分流人数、避难转换及终点。算最不利距离前另核路径量法，不取按段数搜索的第一条示范路径当距离结论。

## 3　各条依据逐项说明验证办法

先按独立筛查规程出 frozen.json，再按[规范取证](knowledge.md)准备 basis.json，最后封存。给每条 obligations 增加 plans 字典，键为同项全部引用 id，包括定性引文。每个计划给 method、subject（对象 id）、source（scope 登记的相应图源）、xy、locator、proof、when、unless、exception_review。when 至少一项，unless 可空。两表每条条件都有上述 subject、source、xy、locator、proof 和 actual、expected。前提均须满足，例外命中须重选分支，未知用 null。额外引用的跨图来源也先列在 scope 对应项。先声明分支，不可试算出结果后挑用途。

- value 复算 reading，含 low、high、unit，与决定中的 readings[引用 id] 相同。有已核模板时在 refs 对应项绑定 template，否则另给 op、limit、unit、limit_source。capacity 按人数与每百人系数给 people、metres_per_hundred、allocation、flow、coefficient_source、reading。先独立核人数、分流、适用系数、各段叠加及取整，不能重复计入同一出口。
- relation 另给 relation、observed、expected（布尔），用于实际关系事实。route 另给 test=reachable 与 target 或 test=reverse 与 door，通过同一任务的全楼网络复验。专业解释 professional 需 reviewer、interpretation、counterexample、resolution、decision（P/R/U），只准真实裁决。context 仅可用于非约束背景引文，另给 effect，说明引文怎样限定主体、条件或例外，不能单独作满足或违规依据。非模板保留原 reasoning 字段。
- 用途未定时并列试算，回查服务人群、沿线房间及围合。不同分支翻转不自动判黄。Y 的 signal_fact 给前述五个定位字段及 adverse。B 的 search 遍查所有 DWG 和关联资料，逐源给 source、extent、result=absent，另填 impact。已适用但确实没有上下文所需输入时写计划的 missing_input，存在确定不利读数不能转蓝，全部已证实或已排除同样不能转蓝。未解析、未查完留 U。出梯边界问题另给 searched 与 boundary_fact。N 的 conflict 数组给两处带定位的同字段 field 和不同 value。X 的 exclusion_fact 也给五个定位字段。某项未完成不阻塞独立局部量测。只改一个事实即整批重算，不能沿用上次签认。
- 执行 python -B scripts/joint_audit.py WORK INPUT → verify 必须同时检查 housing、building、basis、obligations、coverage、gaps 和退出码。各步骤验收失败继续核查，不能交付局部正式报告。无模板的旧批次可做历史回放，正式交付须通过新验收。可见对象覆盖、连通核验、未查项、条文判定和独立样本正确率分别报告，严禁以其中一种替代其他指标。


## 4　原始量值与改判

对 raw.jsonl 的 details.comparisons 给出 case、对应引用 ref、low、high、unit、op、limit 和量点。原始区间、单位与最终读数不一致，或初筛跨限但最后排除不利时，必须在封存前把 rechecks 列入对应依据义务（非规范项放对应 scope 行）。每项给 index（比较项从零编号）、case、original（原始 low/high/unit）、subject、source、xy、locator、proof、reason、reviewer。直接改数还要 replacement（与最终 reading 完全一致）、method、points（至少两个不同实测点），按原图复核量法和投影，不能用文字代替复测。仅限值分支不适用时给 inapplicable 与 alternative。缺复核仍为 U。