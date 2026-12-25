# 自定义图框与范图配置说明

开源版 SuperCAD **不包含任何设计院或企业的标准图框与项目范图 DWG**。

- 图层表达规范（124 层建筑图层表 `references/layers.csv`）与通用打印样式（`assets/styles/arch-default.ctb`）已随包内置，安装即可直接使用。
- **未配置自定义图框时**：自动启用内置国标通用纸幅表（`frames.iso.json`，覆盖 A0/A1/A2 及各类加长纸幅）进行净图排版与幅面校核，并在交付时提示尚未套用企业图框。
- **希望自动套用本单位 / 个人图框时**：按下面两步将你自己的图框 DWG 放入 `user/` 目录即可（`user/` 已被 `.gitignore` 忽略，不会误传至云端）。

## 快速配置自定义图框

### 方式一：命令行一键登记单个图框

```powershell
python -X utf8 scripts/setup_titleblock.py `
  --dwg "D:\你的目录\单位标准图框.dwg" `
  --name "A1图框" `
  --paper 841 594 `
  --usable 25 10 751 584 `
  --frame-layer "A-图框" `
  --stamp-name "图签" `
  --stamp-layer "A-图框文字"
```

### 方式二：按多幅面 JSON 批量登记

1. 复制 `frames.example.json` 为 `my_frames.json`，按你自己的图框 DWG 填写各幅面的 `paper`、`usable`、`reserved` 与图签块名、图层和属性字段名。
2. 运行登记命令自动拷贝 DWG 到 `user/` 并写入校验哈希：

```powershell
python -X utf8 scripts/setup_titleblock.py --dwg "D:\你的目录\单位标准图框.dwg" --spec my_frames.json
```

### 可选：放入本单位施工图范图与家具块库

如果你希望 AI 画图时参考本团队的住宅平面、立剖、楼梯大样或动态家具块，直接把对应 DWG 放入 `assets/templates/user/` 目录（例如 `plan-sample.dwg`、`stair-sample.dwg`、`furniture.dwg`），并在对话中直接告诉 Codex「按 `user/` 目录下的我的范图和图框绘制」即可。
