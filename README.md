# SuperCAD

面向 **AutoCAD + 天正建筑（TArch）** 的建筑施工图 AI 技能套件。涵盖工作台编排、出图前图面复核与成套出图、住宅建筑施工图制图深化、住宅施工图多专业规范校审，以及多版本图纸精准对比五大模块。

> **许可证**：[PolyForm Noncommercial License 1.0.0](LICENSE)（仅限非商业用途，详见 [NOTICE.md](NOTICE.md)）
> **开源纯净声明**：本仓库不包含任何企业标准图框或项目原件 DWG。用户安装后可按需挂载自有图框与范图，不挂载时也可直接按内置国标 ISO 通用纸幅运行。

---

## 技能套件总览

五个模块平级部署在同一技能根目录下，既可通过 `$super-cad` 统一调度，也可按任务直接点名单个技能：

| 技能目录 | 模块名称 | 核心能力 |
|---|---|---|
| [`skills/super-cad`](skills/super-cad/SKILL.md) | **SuperCAD 工作台** | 统一会话基线、天正入口核验、组合任务协作边界、模块注册与打包校验（`cad_pack.py`） |
| [`skills/super-cad-preflight`](skills/super-cad-preflight/SKILL.md) | **出图前图面复核与出图辅助** | 文字标注压叠扫描与避让、错别字与图框图签核查、单块圈注与整批撤销、按图框分张并合册带书签 PDF、改前改后实机截图对比报告 |
| [`skills/super-cad-residential`](skills/super-cad-residential/SKILL.md) | **住宅建筑制图** | 参考图/PDF/DWG 深化为天正原生施工图（墙/柱/窗/门/楼梯/电梯）、柱墙交接自动复核、124 层建筑图层规范、逐户面积统计回填、用户自配图框或国标 ISO 纸幅排图 |
| [`skills/super-cad-review`](skills/super-cad-review/SKILL.md) | **住宅建筑施工图校审** | 住宅全楼与跨专业联合校审（套内、厨卫叠置、门窗、疏散、核心筒、无障碍、上下层配准）、国标条款取证封存、A/B/C 优先级可视化 PDF 报告与 CAD 分色圈注 |
| [`skills/super-cad-compare`](skills/super-cad-compare/SKILL.md) | **图纸对比** | 两版或多版平面/方案提资图/施工图几何与语义差分、逐层查漏、异位引图与图文不符核查、可放大筛选的离线 HTML 与分页 PDF 差异报告 |

---

## 设计原则

1. **原生天正操作，零 CAD 插件侵入**：通过既有天正会话与进程外自动化工作，不向 AutoCAD / 天正安装 DLL、ARX 或自定义命令，不改用户配置与注册表。
2. **默认后台与证据闭环**：分析、试算、取图与回读默认在后台副本完成，不抢焦点、不覆写原图；交付前均执行独立脚本核验与重开实机回读。
3. **企业图框解耦，开箱即用**：
   - **已内置**：124 层建筑图层表（[`layers.csv`](skills/super-cad-residential/references/layers.csv)）、通用建筑打印样式（[`arch-default.ctb`](skills/super-cad-residential/assets/styles/arch-default.ctb)）、国标 12 种 ISO 通用纸幅（[`frames.iso.json`](skills/super-cad-residential/assets/templates/frames.iso.json)）以及公开国标校审规则种子（[`criteria.json`](skills/super-cad-review/assets/criteria.json)）。
   - **用户自配**：企业或个人标准图框 DWG、同类参考范图、家具图块库由用户在安装后自行放入 `skills/super-cad-residential/assets/templates/user/`（已加入 `.gitignore`，打包与推送时自动排除）。

---

## 环境要求

- **操作系统**：Windows 10 / 11（PowerShell 5.1+）
- **CAD 环境**：AutoCAD + 天正建筑（仅实际操作 DWG 时需要；离线清单、对比报告、规则校验等工具可脱离 CAD 运行）
- **运行时依赖**：Python 3.10+（常用离线校验依赖按需安装 `ezdxf`、`shapely`、`Pillow`、`pypdf` 等；HTML 转 PDF 工具按需使用本机 Chromium / Edge 或 Playwright）
- **适配 Agent**：Codex CLI、Antigravity、Claude Code 等支持 `SKILL.md` 规范的 AI 编程 Agent

---

## 快速安装

### 1. 一键安装到本机技能目录

在仓库根目录执行 PowerShell 安装脚本（默认安装到 `$env:USERPROFILE\.codex\skills`，可通过 `-TargetDir` 指定其他 Agent 技能目录）：

```powershell
# 默认安装到 Codex 技能目录
.\install.ps1

# 安装到自定义目录（例如项目内 .agents\skills）
.\install.ps1 -TargetDir "D:\MyAgent\skills"

# 安装的同时注册你自己的单位标准图框 DWG
.\install.ps1 -TitleblockDwg "D:\Standards\我的标准图框.dwg"
```

安装完成后脚本会自动调用 `super-cad/scripts/cad_pack.py` 校验五个模块的清单、frontmatter 与共用规则链接。

### 2. 配置自定义图框与范图（可选）

如果希望 `super-cad-residential` 使用你自己的单位图框、图签字段或住宅范图，详见 [`skills/super-cad-residential/assets/templates/README.md`](skills/super-cad-residential/assets/templates/README.md)：

```powershell
cd "$env:USERPROFILE\.codex\skills\super-cad-residential"

# 方式 A：单幅面快速登记（绑定你的图框 DWG 并自动计算 SHA-256）
python -B -X utf8 scripts/setup_titleblock.py --dwg "D:\你的目录\标准图框.dwg" --paper 841 594 --frame-layer "A-图框" --stamp-name "图签"

# 方式 B：按 frames.example.json 自定义多幅面精确坐标与图签属性后注册
python -B -X utf8 scripts/setup_titleblock.py --dwg "D:\你的目录\标准图框.dwg" --spec my_frames.json
```

未注册自定义图框时，系统自动启用内置国标 ISO 通用纸幅（A0/A1/A2 及加长幅面），无需额外配置即可完成排版与核验。

---

## 目录结构

```text
SuperCAD/
├── LICENSE                         # PolyForm Noncommercial License 1.0.0 全文
├── NOTICE.md                       # 版权声明、致谢黄林及非商业许可边界
├── PROVENANCE.json                 # 发行版文件 SHA-256 与原创权证摘要
├── README.md                       # 项目说明
├── install.ps1                     # Windows 一键安装与图框登记脚本
└── skills/
    ├── super-cad/                  # 总工作台、共用规则与打包校验器
    ├── super-cad-preflight/        # 出图前图面复核、压叠避让与按框出 PDF
    ├── super-cad-residential/      # 住宅施工图深化、124 层规范与自配图框
    ├── super-cad-review/           # 住宅全楼与跨专业校审、A/B/C 报告
    └── super-cad-compare/          # 多版图纸差分与可视化差异报告
```

---

## 致谢（Credits）

特别感谢 **黄林** 开源的方案 CAD Skill。SuperCAD 在早期架构探索与落地过程中直接受益于其开源成果，并在此基础上面向建筑施工图实战持续打磨出完整的五模块体系。完整声明见 [NOTICE.md](NOTICE.md)。

---

## 许可与商业授权

本项目采用 **[PolyForm Noncommercial License 1.0.0](LICENSE)** 许可协议：

- 允许个人学习、科研、教学及非盈利交流使用与二次开发（须保留完整 `LICENSE`、`NOTICE.md` 及全部 `Required Notice:` 声明）。
- **禁止未经书面授权用于任何商业用途**，包括但不限于付费转售、打包进付费培训课程或付费社群、商业 SaaS / 插件封装及企业商业生产部署。
- 本仓库随附 [PROVENANCE.json](PROVENANCE.json) 记录发行版原创权证指纹；不包含任何联网遥测或后门逻辑。
- 如需商业授权或企业定制合作，请联系作者 **黄英琦（Key）**。
