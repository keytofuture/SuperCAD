# 规范取证、适用与计算

先按[全楼关系与逐条验证](building.md)冻结独立清单，再重建路径、冻结原始量测并封存逐条证据。下文的局部链、台账和查询只作分步检查，正式交付以 joint_audit 的全楼重放和逐项验收为准。

## 先固定应查范围

从项目事实和公司原表独立列应查清单。按工程类型、各使用功能、所在地区、报审与过渡时点、服务人群、体系和跨层工况触发通用、专项及地方标准。逐章处理对象、条、款、图、表注、适用例外和排除依据。反查项目有哪些对象尚未关联适用规则。没有清晰报审日期时，按委托的现行标准以核查日作技术比对，写清 date_basis 和需确认的过渡分支，受影响的定性保留 U。查过权威来源仍缺设计资料才列 B。检索失败、适用未核、几何未做均为 U，不能借 X 或 B 销项。

## 取证顺序

1. 由受信宿主提供当前使用者和项目授权。无独立权限时关闭 HERMES 路径，直接按公开权威原文及项目表继续，并记录接入状态。不得代用服务身份、查暂存库、回写知识库、改索引，或上传图纸和企业资料。对外只查标准名与条号。无权、超时、未收录、原页不可读分别记录。出现撤权、切版或性能异常立即停用该路径，旧证据重新核准前禁用。
2. [只读模块](../scripts/knowledge_access.py)的 Reader(grant, tools, project) 仅供已验证调用身份的宿主绑定。grant 每次从权限方重新取得 principal、tenant、policy、revision、project、snapshot、active、带时区 expires 及 sources（授权来源 ID 到完整小写 SHA256）。禁止用任务自填表冒充授权。tools 仅开放 standard_list_catalog、standard_read_clause、evidence_get，须同身份、限时、串行、无自动重试。catalog 接受同一权限版本分批回执，对齐全部 ID 和哈希，重复、遗漏或截断报错。没有分页时只接受同权限完整清单，禁止反复拉第一页。read 仅回读核准正文，二次核对原文、条号、证据 ID、发布版本、权限和哈希。按本次唯一来源和条款一次取证，映射到多个对象。接入方在最终审查时重新验证，独立命令行对内部依据拒绝离线放行。运维盘点 inventory 仅比较元数据，绝不作为调用授权。
3. 公开来源核对主管部门公告、原始正文、印次、勘误、局部替代及过渡。索引、库摘要、检索页、条文说明和转引仅作定位或解释。扫描、缺字、跨页表或图注须读可见原页，记录页码及位置。可运行 python -B scripts/clause_locator.py pages.json 条号，输入按 PDF 页序的文本数组。heading 仍需核图，空页 scan，附录或表号保留前缀。不能用近似编号代替。
4. 同一本的不同文件分开标识，冲突时列明主次与理由。局部修订分款登记，end 为首个失效日。按项目条件和规范位阶并核，推荐、指南及公司加严独列。效力不明的先补公告，禁止拿入库日期填规范实施日。

## 运行

可先用 python -B scripts/clause_index.py 义务清单.json 建立逐行候选索引。输入是含 id、check、rule 的数组，输出 JSONL。每条显式标准编号按年号和完整条号匹配，重复版次、缺年份、书名、附录和章级引用另核。不得把候选或空结果当作审查结论。读取原页与术语定义后才能填写下列清单。

python -B scripts/review_basis.py list 列出[条件与计算种子](../assets/criteria.json)。种子是检索入口，每条均须按本项目核实，不能自动成为已审核条款。已核适用条文可另加，切勿局限于种子。依据表放在本次 WORK/basis.json，四类信息如下。

- context 为对象，含 region（地区代码）、parents（已确认的上级辖区代码数组）、as_of、date_basis、checked_by。日期统一 YYYY-MM-DD，CN 表示全国。
- refs 为条款数组。每条独立 id，status 为 verified、pending 或 excluded。排除须 exclusion。已核项填 origin=public、edition、clause、region、start、可选 end、checked、notice（公告网址）、text（正文网址）、locator（页码、条款与表注位置）、conditions、exceptions、review（采用理由、核查记录及冲突裁定）、force（mandatory、requirement、recommendation 或 guidance）、role=body、complete=true。每一项须由实际核读支持。采用模板的另填 template 为种子 id，条号版次应一致。内部取证 origin=hermes 还要有 source_id、source_sha256、source_release_id、evidence_id 和真实身份回读。不同来源各自保留出处，不混作同一证据。clause 填独立条号，款项及表注放 locator，版本年份写入 edition。正文引用并列多个标准时逐本列编号及条号。
- obligations 数组按独立盘点的每个 id、check 指向 refs 字符串数组。一个对象多项要求按检查维度分列，同一维度并核多标准时保留全部引用。应查未核也要放入。先建 sources.json、scope.json、basis.json，再运行 python -B scripts/review_basis.py seal WORK。补项保留旧批次，复制到新批次、扩充范围、重核受影响的键后重新封存。
- 在 decisions.json 中，规范判断填 refs、applies（为何适用、排除何种例外）、证据 evidence 和 rule。手核另填 reasoning 的完整推演。模板计算填 readings，按引用 id 对应 {"unit":"mm","low":数值下界,"high":数值上界}，精确值上下界相同。readings 独立于冻结的原测值 value，保留量点、换算和误差来源。门洞可作净宽上界，不能直接拿来证明净宽达标。无置信下界时不能以名义尺寸判 P。数值已确定但用途、测量前提等尚有不确定性牵制黄项时，用 uncertainty 说明不能确定的具体理由，不得机械改判。若数值项未越限但手核的另一条义务确有违反，adverse_ref 指向该手核条款，单独列证。单位限模板所列，bool 按 1 和 0，count 为整数。公司、图面对应或算术 P 分别写 basis_kind 为 company、drawing、calculation，无需虚构规范。企业加严偏差单列，不凭企业要求判法规红黄。

执行 python -B scripts/review_basis.py audit WORK，再执行 joint_audit.py WORK INPUT。自动核对版本、日期、区域、关联、数值与缺口。程序不能替代专业人员查证事实或签认。按对象分别统计规范判断、图形校对、待量、缺件、排除，另计去重问题。复测以源图、图区、原柄或实测位置、检查维度和工况定位，缺失的原键继续列未匹配，新增键独列。冻结前后不得改动原测值。

## 住宅规则的选择

- 先核[住宅用途及章节](scope.md#条款核查)。住宅项目规范 GB 55038 的第 4.1 节查套内空间，第 4.2 节查公共部位，第 6 章涉及声光热环境。专查实际户型、异户叠置、卧室邻设备、公共梯及电梯条件。内置数值比较只算一项已核实的分支，单位换算与测线含义先确认。面积不足可用上界，合格需下界。套内门、入户门与单元外门、入口过道与公共走廊分别选模板。
- 同时核[建筑防火通用规范](https://zrzy.baoji.gov.cn/col1381/col19084/col19087/202405/P020241228620106957308.pdf)的住宅第 7.3 节、通用疏散第 7.1 节与防火门第 6.4 节等适用条款。逐单元核建筑高度、任一层面积、户门最远距离、各层有效出口、首层与屋面去向。独立、合用、剪刀梯共用再合用须分别认定，另核消防电梯条件。住宅公共楼梯与室内疏散楼梯两套条件并核，不能混用最高入户层高差与防火建筑高度。
- 关于住宅接口的其他用途条款只在明确影响住宅时补充，使用实际用途与项目地域的正式条文。不得把其他用途章节当成住宅默认条件。企业校审表中的旧条文与过渡规定逐一复核。采用工程性质分支的模板须对应受审区 works；改造、扩建、既有保留和新建不自动相互套用。未确认分支只能先做手工条件试算，不能凭模板定性。
