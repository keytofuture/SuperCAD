# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Launch a verified TArch shortcut and its COM client on one non-input Windows desktop."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
import uuid

import pythoncom
import psutil
import win32api
import win32com.client
import win32con
import win32event
import win32gui
import win32process
import win32service


def desktop_name(handle):
    return win32service.GetUserObjectInformation(handle, 2)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def guard(name):
    require(name.startswith('SUPERCAD') and name.replace('_', '').isalnum(), '隔离桌面名称异常')
    require(desktop_name(win32service.GetProcessWindowStation()) == 'WinSta0', '当前窗口站不匹配')
    require(desktop_name(win32service.OpenInputDesktop(0, False, 1)) != name, '目标是输入桌面，停止')


def windows(desk):
    win32api.SetLastError(0)
    try:
        handles = desk.EnumDesktopWindows()
    except win32api.error as exc:
        if exc.winerror != 0:
            raise
        handles = []
    for handle in handles:
        if win32gui.IsWindowVisible(handle):
            yield (win32process.GetWindowThreadProcessId(handle)[1], int(handle),
                   win32gui.GetClassName(handle), win32gui.GetWindowText(handle))


def start_process(exe, args, folder, desktop, console=False):
    guard(desktop)
    si = win32process.STARTUPINFO()
    si.lpDesktop = 'WinSta0\\' + desktop
    si.dwFlags = win32con.STARTF_USESHOWWINDOW
    si.wShowWindow = win32con.SW_HIDE
    flags = win32con.CREATE_NO_WINDOW if console else 0
    return win32process.CreateProcess(str(exe), f'"{exe}" {args}', None, None,
                                      False, flags, None, str(folder), si)


def launch(shortcut, record):
    require(not record.exists() and record.parent.is_dir(), '先检查原会话，禁止覆盖记录或重复启动')
    require(shortcut.is_file() and shortcut.suffix.lower() == '.lnk', '须提供已核实的天正建筑快捷方式')
    link = win32com.client.Dispatch('WScript.Shell').CreateShortcut(str(shortcut))
    exe = Path(os.path.expandvars(link.TargetPath))
    folder = Path(os.path.expandvars(link.WorkingDirectory)) if link.WorkingDirectory else exe.parent
    require(exe.is_file() and exe.name.lower() == 'tgstart.exe' and folder.is_dir(), '需核实天正建筑入口及起始目录')
    name = 'SUPERCAD_' + uuid.uuid4().hex
    guard(name)
    desk = win32service.CreateDesktop(name, 0, 0x43, None)
    require(desktop_name(desk) == name and not list(windows(desk)), '未取得独立空桌面')
    with record.open('x', encoding='utf8') as f:
        _, _, pid, _ = start_process(exe, link.Arguments, folder, name)
        json.dump(dict(desktop=name, launcher=pid, target=str(exe), entry=str(shortcut),
                       started=time.time()), f, ensure_ascii=False)
    for _ in range(90):
        time.sleep(1)
        if any(c.startswith('AfxMDIFrame') for _, _, c, _ in windows(desk)):
            break
    print('已发起，须检查宿主', record)


def inspect_host(record):
    meta = json.loads(record.read_text(encoding='utf8'))
    name = meta['desktop']
    guard(name)
    desk = win32service.OpenDesktop(name, 0, False, 0x43)
    view = list(windows(desk))
    frames = [(p, h) for p, h, c, _ in view if c.startswith('AfxMDIFrame')]
    require(len(frames) == 1, '未定位唯一宿主，请查启动或平台提示，勿再次启动')
    pid, hwnd = frames[0]
    app = psutil.Process(pid)
    require(app.ppid() == meta['launcher'] and app.name().lower() == 'acad.exe', '进程和入口不符')
    require(app.create_time() >= meta['started'] - 2, '进程早于本次任务')
    blockers = [(p, c, t) for p, _, c, t in view if c == '#32770' or (p != pid and t)]
    return dict(desktop=name, pid=pid, hwnd=hwnd, prompts=blockers)


def connect(record, progid, profile):
    """Call from the isolated client before touching any document."""
    host = inspect_host(Path(record))
    current = desktop_name(win32service.GetThreadDesktop(win32api.GetCurrentThreadId()))
    require(current == host['desktop'] and not host['prompts'], '桌面不匹配或有待处理提示')
    app = win32com.client.GetActiveObject(progid)
    require(app.HWND == host['hwnd'] and app.GetAcadState().IsQuiescent, '绑定错误或 CAD 正忙')
    require(app.Preferences.Profiles.ActiveProfile == profile and
            'TANGENT' in [group.Name for group in app.MenuGroups], '配置或天正菜单不符')
    return app


def run_client(record, client):
    host = inspect_host(record)
    if host['prompts'] == [(host['pid'], '#32770', '日积月累')]:
        desk = win32service.OpenDesktop(host['desktop'], 0, False, 0x43)
        for pid, hwnd, cls, title in windows(desk):
            if (pid, cls, title) == host['prompts'][0]:
                guard(host['desktop'])
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                break
        time.sleep(2)
        host = inspect_host(record)
    require(not host['prompts'], '有未处理提示，暂停自动化')
    require(client.is_file() and client.suffix.lower() == '.py' and client.parent == record.parent,
            '请使用会话目录下已核对的 Python 脚本')
    args = f'-B -X utf8 "{client}" "{record}"'
    h, _, pid, _ = start_process(sys.executable, args, client.parent, host['desktop'], True)
    print('后台客户进程', pid, flush=True)
    win32event.WaitForSingleObject(h, win32event.INFINITE)
    sys.exit(win32process.GetExitCodeProcess(h))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('record', type=Path, help='本次独立工作目录内的会话 JSON')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--start', type=Path, help='已确认的天正建筑快捷方式，仅首次启动')
    mode.add_argument('--client', type=Path, help='本次已审阅的制图脚本，接收会话 JSON 路径')
    mode.add_argument('--preview', nargs='+', metavar='DWG', help='前台可见，仅预览已核实的工作图文件名')
    mode.add_argument('--stop-preview', action='store_true', help='只关闭本任务预览，不影响绘图')
    args = parser.parse_args()
    record = args.record.resolve()
    if args.start:
        launch(args.start.resolve(), record)
    elif args.client:
        run_client(record, args.client.resolve())
    elif args.preview:
        from cad_live import preview
        preview(record, args.preview)
    elif args.stop_preview:
        from cad_live import stop_preview
        stop_preview(record)
    else:
        print(json.dumps(inspect_host(record), ensure_ascii=False))
