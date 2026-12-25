# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Read-only, opt-in mirror of a task's isolated TArch window. No CAD writes or desktop capture."""
import json
import re
import time
from pathlib import Path
from threading import Event, Thread
from queue import Empty, SimpleQueue


def frame_status(bound, current, title, documents, enabled):
    if any(not bound.get(k) or current.get(k) != bound[k] for k in ('desktop', 'pid', 'hwnd')):
        return 'stop'
    if not enabled or current.get('prompts'):
        return 'pause'
    match = re.search(r'\[([^\[\]*]+\.dwg)\*?\]\*?\s*$', title, re.IGNORECASE)
    if match and match[1].casefold() in {n.casefold() for n in documents}:
        return 'live'
    return 'pause'


def fit_rect(imgw, imgh, clientw, clienth):
    scale = min(clientw / imgw, clienth / imgh)
    w, h = max(1, round(imgw * scale)), max(1, round(imgh * scale))
    x, y = (clientw - w) // 2, (clienth - h) // 2
    return x, y, x + w, y + h


def _event_name(record):
    name = json.loads(record.read_text(encoding='utf8'))['desktop']
    if not re.fullmatch('SUPERCAD_[0-9a-f]{32}', name):
        raise ValueError('需要本任务的隔离桌面记录')
    return 'Local\\' + name + '_PreviewStop'


def stop_preview(record):
    from tarch_background import win32event as event, win32api
    signal = event.CreateEvent(None, True, False, _event_name(record))
    if win32api.GetLastError() == 183:
        event.SetEvent(signal)
        print('已通知本任务预览关闭')
    else:
        print('本任务没有预览窗口')


def _capture(record, bound, documents, done, frames):
    # This thread alone joins the private desktop. It has no COM client or windows.
    from tarch_background import (guard, inspect_host, desktop_name, win32service,
                                  win32api, win32gui, win32process)
    name, hwnd = bound['desktop'], bound['hwnd']

    def status():
        host = inspect_host(record)
        if win32process.GetWindowThreadProcessId(hwnd)[1] != bound['pid']:
            return 'stop'
        enabled = win32gui.IsWindowEnabled(hwnd) and not win32gui.IsIconic(hwnd)
        return frame_status(bound, host, win32gui.GetWindowText(hwnd), documents, enabled)

    try:
        from PIL import ImageGrab
        guard(name)
        desk = win32service.OpenDesktop(name, 0, False, 0x43)
        desk.SetThreadDesktop()
        if desktop_name(win32service.GetThreadDesktop(win32api.GetCurrentThreadId())) != name:
            raise RuntimeError('预览采集线程的隔离桌面不符')
        while not done.is_set():
            timestamp = time.monotonic()
            state = status()
            if state == 'stop':
                break
            frame = None
            if state == 'live':
                title = win32gui.GetWindowText(hwnd)
                candidate = ImageGrab.grab(window=hwnd)
                if status() == 'live' and win32gui.GetWindowText(hwnd) == title:
                    frame = candidate
            if frames.empty():
                frames.put((timestamp, frame))
            done.wait(1)
    except Exception as exc:
        print(f'预览停止，未干预绘图。{exc}', flush=True)
    finally:
        done.set()


def _viewer(signal, done, frames):
    import win32api
    import win32con as c
    import win32event as events
    import win32gui as gui
    from PIL import ImageWin
    name = 'SuperCAD_ReadOnlyPreview'
    label = '天正绘图  ·  只读预览'
    image = None
    start = last = time.monotonic()
    shown = False
    paused = False

    def window_proc(hwnd, msg, wp, lp):
        if msg == c.WM_MOUSEACTIVATE:
            return c.MA_NOACTIVATE
        if msg == c.WM_ERASEBKGND:
            return 1
        if msg == c.WM_PAINT:
            dc, paint = gui.BeginPaint(hwnd)
            try:
                rect = gui.GetClientRect(hwnd)
                gui.FillRect(dc, rect, gui.GetStockObject(c.BLACK_BRUSH))
                if image is not None and rect[2] and rect[3]:
                    image.draw(ImageWin.HDC(dc), fit_rect(*image.size, *rect[2:]))
                elif image is None:
                    gui.SetBkMode(dc, c.TRANSPARENT)
                    gui.SetTextColor(dc, 0xEEEEEE)
                    gui.DrawText(dc, '暂停预览，等待工作图可见', -1, rect,
                                 c.DT_CENTER | c.DT_SINGLELINE | c.DT_VCENTER)
            finally:
                gui.EndPaint(hwnd, paint)
            return 0
        if msg == c.WM_DESTROY:
            done.set()
            return 0
        return gui.DefWindowProc(hwnd, msg, wp, lp)

    wc = gui.WNDCLASS()
    wc.hInstance = win32api.GetModuleHandle(None)
    wc.lpszClassName = name
    wc.lpfnWndProc = window_proc
    wc.hCursor = gui.LoadCursor(0, c.IDC_ARROW)
    wc.style = c.CS_HREDRAW | c.CS_VREDRAW
    gui.RegisterClass(wc)
    l, t, r, b = win32api.GetMonitorInfo(win32api.MonitorFromPoint((0, 0)))['Work']
    width = min(900, max(360, (r-l)*2//5), r-l-32)
    height = min(b-t-32, width*9//16 + 40)
    hwnd = gui.CreateWindowEx(c.WS_EX_NOACTIVATE | c.WS_EX_APPWINDOW, name, label,
                              c.WS_OVERLAPPEDWINDOW, r-width-16, b-height-16, width, height,
                              0, 0, wc.hInstance, None)
    try:
        while not done.is_set():
            wait = events.MsgWaitForMultipleObjects((signal,), False, 120, c.QS_ALLINPUT)
            if wait == events.WAIT_OBJECT_0 or gui.PumpWaitingMessages() or done.is_set():
                break
            if not shown and time.monotonic() - start > 30:
                print('未取得本任务的工作图画面，继续后台绘图', flush=True)
                break
            try:
                timestamp, frame = frames.get_nowait()
                last = timestamp
                if time.monotonic() - last > 3.5:
                    frame = None
            except Empty:
                if paused or time.monotonic() - last <= 3.5:
                    continue
                frame = None
            if frame is None:
                if not shown or paused:
                    continue
                paused = True
                image = None
                gui.SetWindowText(hwnd, label + '  ·  已暂停')
            else:
                image = ImageWin.Dib(frame)
                paused = False
                gui.SetWindowText(hwnd, label + time.strftime('  ·  %H:%M:%S'))
                if not shown:
                    gui.SetWindowPos(hwnd, c.HWND_TOP, 0, 0, 0, 0,
                                     c.SWP_NOACTIVATE | c.SWP_SHOWWINDOW | c.SWP_NOMOVE | c.SWP_NOSIZE)
                    shown = True
                    print('预览已显示，关闭预览不停止绘图', flush=True)
            gui.InvalidateRect(hwnd, None, False)
    finally:
        done.set()
        if gui.IsWindow(hwnd):
            gui.DestroyWindow(hwnd)
        gui.UnregisterClass(name, wc.hInstance)


def preview(record, documents):
    if not documents or any(Path(n).name != n or not n.lower().endswith('.dwg')
                            or any(c in n for c in '*?[]') for n in documents):
        raise ValueError('逐一指定本任务工作图文件名，禁止通配符')
    from tarch_background import inspect_host, win32event, win32api
    bound = inspect_host(record)
    signal = win32event.CreateEvent(None, True, False, _event_name(record))
    if win32api.GetLastError() == 183:
        raise RuntimeError('本任务已有预览，不重复打开')
    done, frames = Event(), SimpleQueue()
    thread = Thread(target=_capture, args=(record, bound, documents, done, frames), daemon=True)
    thread.start()
    try:
        _viewer(signal, done, frames)
    finally:
        done.set()
        thread.join(1.5)
