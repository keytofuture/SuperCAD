# 住宅项目执行顺序

先按[塔楼与跨专业方法](tower.md)划定真实层和专业接口，按[全楼关系与逐条验证](building.md)冻结独立清单，再重建路径、冻结原始量测并封存逐条证据。下文的局部链、台账和查询只作分步检查，正式交付以 joint_audit 的全楼重放和逐项验收为准。

先按[住宅用途边界](scope.md)确定受审范围，按[住宅清单契约](housing.md)填 roster.json 的 housing。默认全量仅指住宅和影响住宅的接口。纯非住宅不进入此流程。一个执行者同时读齐全部源图，每份文件、每层和每处局部进入同一项目台账。独立盲测隔离的是历史答案、旧编号、已圈注图与其他复核者，不隔离同项目图纸。任何示范图和历史 PDF 仅供主控抽取版式。不得用预期条目、选择性截图、已筛选数据、历史坐标作提示。每次先冻结输入再建对象，测试者结果封存后方可对照。

## 盘点与评判

1. 原件只读。工作目录与交付目录分开。优先用 `python -B scripts/joint_scope.py WORK --tree INPUT` 递归登记整套输入，WORK 放在 INPUT 外。包括 DWG、DXF、PDF、XLS、XLSX，跳过 Office 锁文件。同名文件用相对 INPUT 的斜杠路径区分，后续各表沿用同键。平铺也可逐文件传入。XLSX 仅登记文件，需另核原行，不会自动拆成公司表。输出 sources.json 和 company.json。旧版 XLS 需要 xlrd，先在本次隔离环境验证可导入，未装时优先复用获准的依赖或在项目隔离环境安装。不得因读取失败漏记企业表。用原生视图另查隐藏行、合并、图例、图片及条件，不能把提取行数当作已审。其他格式转成同键原行清单再核对。公司表以页签、物理行形成父项，标题、空行和注释逐类记录。每个适用行拆成可独立核验的子义务，逐个关联对象、工况、适用规范。无适用项写 X 和客观原因。不得借用相邻行结论或一类缺件套整章。
2. 图纸键加图框、嵌套路径、原柄、检查维度。整层、详图、图例、顶板复绘、局部平面和剖面分别登记，不重复计真实实例。按 scope.md 逐户逐层展开住宅专题，混合项目只追到住宅相关接口。分别核对图框、房间及无名空间、开口、分区及防烟、水平交通、竖向交通、跨图接口、现行规范、用途专项、无障碍、构造。总图、立剖、机电、节能、救援、停车、人防等根据项目类型展开；资料缺失仍须逐项明确影响。无某系统须有图证。
3. 逐门跨查原始块与展开图元。按关闭弧端识别门垛，按开位实线量斜扇，含单线、镜像、非直角、非均匀缩放，批量输出 unresolved 差集。对照原实体、展开符号、独立文字及两侧空间，未识别不得从分母去掉。逐对门组同时保留组级结论及全部源门，距离、人数和有效出口分列。逐扇扫墙、柱、窗、其他门扇，纵深不能当净宽。临界值需二次取点。不能仅把排行榜列入正式问题。
4. 所有图框登记用途及关系，对住宅通行相关图框建立连通图。整层配准后，对每个无匹配的局部运行 joint_scope.local_matches，使用控制点独立验差，缺点或并列时回到原图。图签或标高同名不能代替匹配。按有向通行工况建边，由 building.py 针对不同服务对象调用 route_cuts.analyse，joint_scope.branches 可作为单独对照。保留门前后点、开扇、楼梯转换、低侧平台、出楼及到安全区的证据。涉及通行的审查分别求穿门和绕行可达性。没有证据支持的边不加入图；算法所证的必经性仅限已完整建模的同一情景。未完成接续留 U，查完全部平面仍缺特定分流图才可列缺件。禁止用空边或虚构安全终点销项。
5. 按[规范取证](knowledge.md)建立独立的适用义务及证据表，先按 independent.md 冻结 inventory.json、raw.jsonl、limits.json 为 frozen.json，完成 network.json、scope.json 和 basis.json 后封存依据，再写判断。无候选、无命中、反例均保留。新增检查保留前次快照、追加后整体重冻，并按键找差。检查义务不能只留在手工问题表。按未审维度分批复测，回到同一台账更新。不得以汇总性 P、X、B 或“已扫描”代替逐项复判。按对象的几何、属性、规范、例外、验收条件分别保留证据。
6. 台账均为 UTF-8 JSON 数组。scope.json 含 company.json 各键与所有对象子项，每行 id、check、family、sources（输入相对路径数组）。每个非公司键须先列入独立 objects 的 checks。专题检查给 housing_topic。全量时 family 至少核 frame、space、opening、partition、circulation、vertical、interface、code、specialty、accessibility、detail。明确专项时按该专项登记相应 family 和图框，不伪造其他 family。全量中确实不适用也写有证据的 X。每张原图须关联图框，多图接口列真实源文件。decisions.json 每键恰一行，含 id、check、state、evidence。R/Y/P 有 rule，Y 有 signal，B/Y 有 missing、next，X 有 exclusion，U 是未完成。company 适用父行有 children 键对列表，逐子项判，以最需整改者概括，父行不得另造重复圈。各类别已核规范判断有 refs 和 applies，独立链接由 refs 回读，非规范 P 要有 basis_kind。独立观测保留冻结 value 和异常的 exclusion，路线用 network.json 逐键回放全楼网络，不能用决定中的 network 覆盖。逆开必经门核 reverse_door。仅 Y/B 确实缺少图外承接时可用 boundary_fact 映射已量到的真实图界及证据，另存 searched 说明已查图纸及无法接续原因，不得将图界写入 safe。R/Y/B/N 必须有 ref。issues.json 行有 id、status、keys（全部 [id,check]），与 ref 和判色双向对应。内部核验工作簿可由上述数组派生，盲测无工作簿时 joint_audit 直接回读同一冻结数据，无需为通过检查编造工作簿。
7. 运行 python -B scripts/joint_audit.py WORK INPUT，保留返回码、coverage 与全部 gaps。joint_audit 自动投影冻结键到 check_coverage 的严格字段，完整 decisions.json 保留供其他校验，不得直接喂给旧版检查器。单看 covered 无法确认专业判定正确。复核 company 原行与子项、对象清单、适用规范、跨图接口、独立观测和最终问题的映射。复核 housing 的用途、委托方式、专题分项与逐户覆盖，区分套内实量、住宅条款判断与共用接口。另由人核查语义、重复理由、跨专业漏项与虚假排除。统计各维度已判、缺件、未做和未匹配量，不同层级不可相加。输出 ok 只说明结构，不等于专家签认。存在 U、抽样代全量、无法核实图证或不完整范围时，继续补算。确实受阻只能给出缺口与进度，不生成或发布缩减版审图报告，不把过程清单交作成品。

## 统一成册

采用 [交付规则](delivery.md) 和 assets/review.css。scripts/review_book.py WORK INPUT 读取已核实的同源数据，生成内部 print.html。book.json 需要 title、discipline、edition、units、priorities、distribution、scope、actions；supply、calculations、company、codes 各为附表数组，每表 heading、sub、rows，行是 [编号,说明,结果]。全量增加 studies（住宅专项量表）和 coordination（跨专业技术专篇）两组同形附表。专篇首表写接口影响、依据、责任专业、主项号及复核条件，脚本再追加冻结接口的逐层配合表。需要现行对照时单独给 comparisons。附表依据实际项目组织，正文不得用测试史代替问题。

### 报告模板字段与检查

- issues.json 的 id 是底稿与 CAD 主项号，status 是证据类型。每项另填 severity 为 A、B 或 C，discipline 为牵头及参与专业。不得省略或把 status 当 severity。按档内希望阅读的顺序提供输入，模板自动跨档排序和连号。title 用一句短标题写明核心问题，floor 含楼栋和楼层，location 给轴位或具体部位，source 给可读图号。速览行要短，不放取证过程。
- 几何图证给 view（直接放大的矛盾或同位对比）和 pin（位置小图），均为无填充 SVG。figure_role 固定为 conflict，focus 填具体对照对象及量点，legend 解释图例。冲突本体必须人工对照实际可见图证后才能标记。evidence 和 calc 写图面问题及量值，reason 和 rule 写规范或交圈影响及条件，next 和 accept 写专业分工、修改建议及复核标准。continuations 可覆盖同一主项不同图证，保留原号、等级和状态。
- coords、handles 只能进入附录。多位置必须给 cad_positions 数组，每条含 id、source、coords、handles，id 为 CAD 原位置号，图纸及坐标单位须明确。单位置缺省使用主项四字段。无锚点的状态 B 在 supply 按原号登记，保留楼层范围、说明及原因，技术附录填写无定位原因，禁止虚构坐标。
- 按[交付清单](delivery.md)执行。模板在正文拼页和打印前都执行技术字段检查。print_review.cjs 使用环境变量 PYTHON 指向的解释器或当前 python。无头打印不唤起系统预览。输出后再回读 PDF 并按任务核实严重度、全部 A 项、坐标映射和图证本体。全量未通过不得出正式报告。用户明确要求的阶段版须标注实际未决范围和限制。
