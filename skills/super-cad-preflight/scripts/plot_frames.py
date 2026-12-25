# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""仅供已核验的隔离天正客户进程调用。在本次工作目录的临时图上按框输出单页。"""
import json
import math
from pathlib import Path
import sys
import time

from prepress import digest, valid_number, pdf


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_job(job, root):
    root = root.resolve(strict=True)
    record = job["host"]
    require(record["profile"] and record["progid"], "缺少天正配置")
    path = (root / job["snapshot"]).resolve(strict=True)
    original = Path(job["original"]).resolve(strict=True)
    require(path.is_relative_to(root) and path.suffix.lower() == ".dwg" and
            not path.samefile(original) and path.stat().st_nlink == 1, "仅允许独立 DWG 快照")
    require(digest(path) == job["snapshot_sha256"], "快照已变化")
    rows = job["sheets"]
    require(rows and all(type(r["order"]) is int for r in rows) and
            sorted(r["order"] for r in rows) == list(range(1, len(rows)+1)), "页序错误")
    require(len({r["number"].strip().casefold() for r in rows}) == len(rows), "图号重复")
    windows = {}
    for r in rows:
        require(r["number"].strip() and r["title"].strip() and r["verified_frame"] is True,
                "图号、标题或框界待确认")
        require(all(valid_number(r[k]) for k in ("width_mm","height_mm")), "图幅有误")
        setup = job["setups"][r["setup"]]
        require(setup["silent_verified"] is True and setup["no_auto_open"] is True and
                setup["evidence"].strip() and setup["device"].lower().endswith(".pc3") and
                "pdf" in setup["device"].lower() and setup["pdf_to_file"] is True and
                setup["print_layers_checked"] is True and type(setup["lineweights"]) is bool and
                setup["media"] and setup["layout"], "缺少同机静默 PDF 配置证据")
        require((setup["width_mm"],setup["height_mm"]) == (r["width_mm"],r["height_mm"]),
                "配置图幅与清单不符")
        key = setup["layout"].casefold()
        other = windows.setdefault(key,[])
        if setup["mode"] == "layout":
            require(not other and key != "model", "整布局仅可对应一张图")
            other.append(None)
            continue
        require(setup["mode"]=="window" and setup["axes_checked"] is True and
                valid_number(setup["units_per_mm"]), "待核实窗口坐标和比例")
        x,y,X,Y = r["window"]
        require(all(type(n) in (int,float) and math.isfinite(n) for n in (x,y,X,Y)),
                "无效窗口")
        u = setup["units_per_mm"]
        require(x < X and y < Y and abs((X-x)/u-r["width_mm"]) < .5 and
                abs((Y-y)/u-r["height_mm"]) < .5, "框与纸幅或比例不符")
        for old in other:
            require(old is not None and not (min(old[2],X)>max(old[0],x) and
                    min(old[3],Y)>max(old[1],y)), "窗口重复、嵌套、混用整布局或交叠")
        other.append(r["window"])
    return path


def guard(app, doc, path, hwnd):
    require(app.HWND == hwnd and app.GetAcadState().IsQuiescent and
            Path(doc.FullName).resolve() == path == Path(app.ActiveDocument.FullName).resolve(),
            "天正宿主、活动文档或状态变化")
    for name in ("CMDACTIVE", "BLOCKEDITOR", "REFEDITNAME", "BACKGROUNDPLOT"):
        require(not doc.GetVariable(name), f"{name} 不满足隔离同步出图条件，不改全局选项")


def plot_one(doc, setup, row, output, recheck):
    layout = doc.Layouts.Item(setup["layout"])
    if doc.ActiveLayout.Name != layout.Name:
        doc.ActiveLayout = layout
    recheck()
    layout.RefreshPlotDeviceInfo()
    require(setup["device"] in list(layout.GetPlotDeviceNames()), "缺少指定 PDF 设备")
    layout.ConfigName = setup["device"]
    layout.RefreshPlotDeviceInfo()
    require(setup["media"] in list(layout.GetCanonicalMediaNames()), "缺少纸型")
    layout.CanonicalMediaName = setup["media"]
    layout.PaperUnits = 1
    angle = setup["rotation"]
    require(angle in (0,90,180,270), "旋转角错误")
    layout.PlotRotation = angle//90
    style = setup["style"]
    if style:
        require(style in list(layout.GetPlotStyleTableNames()), "缺少指定 CTB/STB")
        layout.StyleSheet = style
    layout.PlotWithPlotStyles = bool(style)
    layout.PlotWithLineweights = setup["lineweights"]
    if setup["mode"] == "window":
        import pythoncom
        from win32com.client import VARIANT
        def xy(pair):
            return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, list(map(float,pair)))
        win = row["window"]
        layout.SetWindowToPlot(xy(win[:2]), xy(win[2:]))
        layout.PlotType = 4
        layout.CenterPlot = True
        units = setup["units_per_mm"]
    else:
        layout.PlotType = 5
        units = 1
    layout.UseStandardScale = False
    layout.SetCustomScale(1., float(units))
    doc.Regen(1)
    recheck()
    require(layout.ConfigName == setup["device"] and layout.CanonicalMediaName == setup["media"]
            and layout.PaperUnits == 1 and layout.PlotRotation == angle//90
            and layout.PlotType == (4 if setup["mode"] == "window" else 5)
            and (not style or layout.StyleSheet == style)
            and bool(layout.PlotWithPlotStyles) == bool(style)
            and bool(layout.PlotWithLineweights) == setup["lineweights"]
            and not layout.UseStandardScale, "打印配置回读不符")
    require(not output.exists(), "不覆盖旧文件")
    require(doc.Plot.PlotToFile(str(output)), "驱动未确认输出")
    for _ in range(50):
        if output.is_file() and output.stat().st_size:
            break
        time.sleep(.2)
    with pdf.open(output) as plotted:
        require(len(plotted)==1 and not plotted.needs_pass, "应为一张单页 PDF")
        page = plotted[0]
        require(abs(page.rect.width*25.4/72-row["width_mm"])<.5 and
                abs(page.rect.height*25.4/72-row["height_mm"])<.5, "实际打印纸型不符")
        require(not page.get_pixmap(matrix=pdf.Matrix(.25,.25)).is_unicolor, "空白输出")
        return dict(row,source=output.relative_to(output.parent.parent).as_posix(),
                    source_sha256=digest(output),page=1,frame=list(page.rect))


def export(record, job_path):
    root = record.resolve(strict=True).parent
    job = json.loads(job_path.read_text(encoding="utf-8-sig"))
    path = validate_job(job,root)
    helper = Path(__file__).resolve().parents[2]/"super-cad-residential"/"scripts"
    sys.path.insert(0,str(helper))
    from tarch_background import connect, inspect_host
    session = job["host"]
    app = connect(record, session["progid"],session["profile"])
    doc = app.ActiveDocument
    def recheck():
        state = inspect_host(record)
        require(not state["prompts"] and state["pid"]==session["pid"] and
                state["hwnd"]==session["hwnd"] and
                app.Preferences.Profiles.ActiveProfile==session["profile"],"会话与记录不一致")
        guard(app,doc,path,session["hwnd"])
    recheck()
    require(not doc.GetVariable("DBMOD") and doc.Saved, "须用未改动、单独准备的打印快照")
    for layer in doc.Layers:
        if layer.Name.upper().startswith("QA-") or layer.Name in job.get("exclude_layers", []):
            require(not layer.Plottable or not layer.LayerOn or layer.Freeze,
                    f"待排除层仍可打印 {layer.Name}")
    folder = root/"plot-pages"
    manifest = root/"plotted.json"
    require(not manifest.exists(), "输出已存在")
    folder.mkdir(exist_ok=False)
    result = []
    for row in sorted(job["sheets"], key=lambda r:r["order"]):
        recheck()
        output = folder/f"{row['order']:04d}.pdf"
        result.append(plot_one(doc,job["setups"][row["setup"]],row,output,recheck))
        recheck()
    require(digest(path)==job["snapshot_sha256"], "运行期间源发生变化")
    with manifest.open("x",encoding="utf-8") as f:
        json.dump(dict(sheets=result,catalog=job.get("catalog",[]),terms=job.get("terms",{}),
                       scope=job.get("scope","full"),snapshot_sha256=job["snapshot_sha256"]),
                  f,indent=2,ensure_ascii=False)
    print(manifest)


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("record",type=Path)
    cli.add_argument("job",type=Path)
    args = cli.parse_args()
    export(args.record,args.job)
