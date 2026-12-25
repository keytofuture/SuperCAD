# 底稿及制报

适合多图、多层任务。纯问答可直接回答。底稿留在任务工作目录。使用独立目录保存每次版本，脚本不打开 CAD、不提取 DWG、不修改源图。任一脚本不可用，保留相同证据与验收标准，改用可用的等效工具。

## 第一步　先冻结范围和候选

下例只示范契约。范围可为楼层或同一层的独立分区，如“教学楼二层”，以两版并集为准。`scan.json` 由两版独立盘点与差分结果建立，记录无命中区域，候选附原始定位和观测，可附源句柄、变换和量点。若同一处含两个独立问题，给不同候选 ID。

```json
{
  "areas":["首层","二层"],
  "candidates":[
    {"id":"a1","area":"首层","observation":"设备房原位右侧缺围合"},
    {"id":"a2","area":"二层","observation":"图框平移"}
  ]
}
```

## 第二步　按证据裁决

`report.json` 的每个范围须写核查说明，包括无差异或受限原因。状态为已核、受限、无同层参照。每个候选恰好一次归入某个事项的 refs 或 excluded，并保留排除理由。若只能部分看清，列待核或范围受限。每个事项一个 R 加至少三位数字的稳定编号，可含多个图证单元。每个涉及的范围应有相应图证。专业以顿号分隔，图面未能直接量取时给轴线或页区和原因，不能虚构图证。

```json
{
  "title":"建筑平面提资对比报告",
  "old":"旧版图号及日期",
  "new":"新版图号及日期",
  "basis":"按轴网对齐的线稿重绘，旧图在左，新图在右。排除修改批注。说明颜色、单位及限制。",
  "summary":"优先核对首层机房围合，暂缓按房名定位风口。",
  "areas":[
    {"area":"首层","status":"已核","note":"按轴网和外柱对照墙体、门洞与用途。"},
    {"area":"二层","status":"已核","note":"图框平移，按柱网归位后未见实质差异。"}
  ],
  "items":[{
    "id":"R001","refs":["a1"],"category":"图文不符",
    "title":"首层设备间房名仍在，右侧缺围合",
    "units":[{
      "area":"首层","place":"前室右侧","locator":"首层平面 3 至 4 轴交 B 轴，尺寸单位 mm",
      "image":"plates/01.png","old":"原设备间右侧有墙，下墙有门。",
      "new":"原墙与门洞未延续，房名仍在。不能据房名直接定位设备。",
      "prof":"暖通、结构","action":"建筑确认是否保留机房，再定设备、检修门和套管。"
    }],
    "close":"建筑平面、门表和暖通设备位置相互对应。",
    "question":"机房保留时，核查通行路径和设备检修条件。"
  }],
  "excluded":[{"id":"a2","reason":"轴网和外墙归位后重合，仅图框平移。"}]
}
```

- 图证使用底稿目录内的相对路径。每张 PNG、JPEG 或 WebP 是已排好的新旧并排图，图内带版次、位置指示及必要的比例说明。正文另排，不把长段落塞进图中。推荐宽约 2000 像素。取图前完成批注隔离。限制、图文证据和适用层要放在用户能看到的字段里。
- 结论采用 [报告和交接](delivery.md) 中七种主分类。按报告阅读顺序排列。若 items 为空，增加 `"examples":[{"caption":"对齐依据及结果","image":"plates/ref.png"}]`，覆盖说明注明实际能核到的范围。
- 需要交接时才写 question，并在根对象填写 `old_hash`、`new_hash` 的真实文件散列或版本指纹。交接文件仅挑出有 question 的记录，保留图证依赖和底稿路径关系。检查交接内容未含禁读资料或不必要的个人数据。

## 第三步　离线执行

在本次底稿目录运行。校验器只需 Python 3.10+，生成 HTML 还需 Pillow；可选 PDF 导出用 Node、Playwright 和本机浏览器。先用 `python -c "import PIL"`、`node -p "require.resolve('playwright')"` 检查当前环境。最后一个参数按已验证环境选 chrome、msedge 或省略以使用 Playwright Chromium。只向打印脚本传本技能在本地生成并检查过的报告。

```powershell
$root = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$tool = Join-Path $root 'skills/super-cad-compare/scripts'
python -B -X utf8 "$tool/check_coverage.py" scan.json report.json
python -B -X utf8 "$tool/publish.py" scan.json report.json comparison.html
node "$tool/print.cjs" comparison.html comparison.pdf chrome
```

逐条确认上一步成功再继续。若当前路径不能直接解析 Playwright，打印脚本还会尝试宿主自带运行时。只在可信的本地工作目录执行。需要交接时在制报命令末尾加 `--handoff to_review.json`，文件与 report.json 同目录。只要 PDF 时 HTML 留在工作目录。输出文件须用新路径。超长标题、图注和复核标准可能跨页，打开打印结果逐页检查，必要时拆分图证并重排。用 [报告和交接](delivery.md) 的规则独立回读，不能只看脚本退出码。
