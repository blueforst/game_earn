"""QQ 三国客户端的最小操作原语：定位窗口、校验前台、截图、鼠标与键盘。

所有坐标都相对客户区左上角，单位是物理像素。每个输入动作发送前都会校验前台窗口，
用户切走时抛出 NotForeground，什么也不发送。按键抬起不受校验限制，避免按键卡住。

用法：
  python gwin.py fg                      报告游戏是否在前台、客户区范围
  python gwin.py shot OUT.png [--region X Y W H] [--scale 0.8]
  python gwin.py click X Y [--button left|right]
  python gwin.py key NAME [SECONDS]
  python gwin.py seq right:1.2,up:0.5    依次按住按键指定秒数
  python gwin.py type 廖化               输入文字（Unicode 键盘事件）
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

user32 = ctypes.WinDLL("user32", use_last_error=True)
try:  # 按物理像素工作，不受系统显示缩放影响
    ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
except Exception:
    user32.SetProcessDPIAware()

WINDOW_CLASS = "QQSGWinClass"
VK = {"left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
      "enter": 0x0D, "esc": 0x1B, "space": 0x20, "tab": 0x09,
      "back": 0x08, "delete": 0x2E, "ctrl": 0x11, "shift": 0x10, "alt": 0x12}
VK.update({c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"})
VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})

LEFT_DOWN, LEFT_UP, RIGHT_DOWN, RIGHT_UP = 0x0002, 0x0004, 0x0008, 0x0010
_BUTTONS = {"left": (LEFT_DOWN, LEFT_UP), "right": (RIGHT_DOWN, RIGHT_UP)}
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0002, 0x0004


class WindowNotFound(RuntimeError):
    pass


class NotForeground(RuntimeError):
    pass


class _MouseInput(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ctypes.POINTER(wt.ULONG))]


class _KeybdInput(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.POINTER(wt.ULONG))]


class _InputUnion(ctypes.Union):
    _fields_ = [("mi", _MouseInput), ("ki", _KeybdInput)]


class _Input(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _InputUnion)]


user32.FindWindowW.argtypes, user32.FindWindowW.restype = (wt.LPCWSTR, wt.LPCWSTR), wt.HWND
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = (wt.HWND, ctypes.POINTER(wt.DWORD))
user32.GetClientRect.argtypes = (wt.HWND, ctypes.POINTER(wt.RECT))
user32.ClientToScreen.argtypes = (wt.HWND, ctypes.POINTER(wt.POINT))
user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
user32.MapVirtualKeyW.argtypes, user32.MapVirtualKeyW.restype = (wt.UINT, wt.UINT), wt.UINT
user32.SendInput.argtypes = (wt.UINT, ctypes.POINTER(_Input), ctypes.c_int)


def _hwnd() -> int:
    h = user32.FindWindowW(WINDOW_CLASS, None)
    if not h:
        raise WindowNotFound(f"找不到窗口类 {WINDOW_CLASS}")
    return h


def _pid(h: int) -> int:
    p = wt.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(p))
    return p.value


def is_foreground() -> bool:
    return _pid(user32.GetForegroundWindow()) == _pid(_hwnd())


def assert_foreground() -> None:
    if not is_foreground():
        raise NotForeground("游戏不在前台，未发送输入")


def client_rect() -> tuple[int, int, int, int]:
    """客户区在屏幕上的范围 (left, top, right, bottom)。"""
    h = _hwnd()
    r, pt = wt.RECT(), wt.POINT(0, 0)
    user32.GetClientRect(h, ctypes.byref(r))
    user32.ClientToScreen(h, ctypes.byref(pt))
    return pt.x, pt.y, pt.x + r.right, pt.y + r.bottom


def _send(*inputs: _Input) -> None:
    arr = (_Input * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), arr, ctypes.sizeof(_Input))
    if sent != len(inputs):
        raise RuntimeError(f"SendInput 只发送了 {sent}/{len(inputs)} 个事件")


def _mouse(flag: int) -> _Input:
    i = _Input()
    i.type, i.mi = 0, _MouseInput(0, 0, 0, flag, 0, None)
    return i


def _key(vk: int, up: bool) -> _Input:
    i = _Input()
    i.type, i.ki = 1, _KeybdInput(vk, user32.MapVirtualKeyW(vk, 0), KEYEVENTF_KEYUP if up else 0, 0, None)
    return i


def move(x: int, y: int) -> None:
    assert_foreground()
    l, t, _, _ = client_rect()
    user32.SetCursorPos(l + x, t + y)


def click(x: int, y: int, button: str = "left", hold_time: float = 0.06) -> None:
    down, up = _BUTTONS[button]
    move(x, y)
    time.sleep(0.03)
    _send(_mouse(down))
    time.sleep(hold_time)
    _send(_mouse(up))


def key_down(name: str) -> None:
    assert_foreground()
    _send(_key(VK[name.lower()], False))


def key_up(name: str) -> None:
    _send(_key(VK[name.lower()], True))


def hold(name: str, seconds: float) -> None:
    key_down(name)
    try:
        time.sleep(seconds)
    finally:
        key_up(name)


def type_text(text: str) -> None:
    """用 Unicode 键盘事件输入文字，不依赖输入法状态。"""
    assert_foreground()
    units = [ord(c) for c in text]
    events = []
    for unit in units:
        for flag in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
            i = _Input()
            i.type, i.ki = 1, _KeybdInput(0, unit, flag, 0, None)
            events.append(i)
    _send(*events)


def grab(region: tuple[int, int, int, int] | None = None):
    """截取客户区，或客户区内的一块区域 (x, y, w, h)。"""
    from PIL import ImageGrab
    l, t, r, b = client_rect()
    if region:
        x, y, w, h = region
        l, t, r, b = l + x, t + y, min(l + x + w, r), min(t + y + h, b)
    return ImageGrab.grab(bbox=(l, t, r, b), all_screens=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="QQ 三国客户端的最小操作原语")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fg")
    s = sub.add_parser("shot")
    s.add_argument("out")
    s.add_argument("--region", nargs=4, type=int, metavar=("X", "Y", "W", "H"))
    s.add_argument("--scale", type=float, default=1.0)
    c = sub.add_parser("click")
    c.add_argument("x", type=int), c.add_argument("y", type=int), c.add_argument("--button", default="left")
    k = sub.add_parser("key")
    k.add_argument("name"), k.add_argument("seconds", type=float, nargs="?", default=0.05)
    q = sub.add_parser("seq")
    q.add_argument("steps", help="形如 right:1.2,up:0.5，依次按住按键指定秒数")
    t = sub.add_parser("type")
    t.add_argument("text", help="要输入的文字，如 廖化")
    a = ap.parse_args()

    if a.cmd == "fg":
        print({"foreground": is_foreground(), "client_rect": client_rect()})
    elif a.cmd == "shot":
        img = grab(tuple(a.region) if a.region else None)
        if a.scale != 1:
            img = img.resize((round(img.width * a.scale), round(img.height * a.scale)))
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        img.save(a.out)
        print(f"saved {a.out} {img.size}")
    elif a.cmd == "click":
        click(a.x, a.y, a.button)
        print(f"clicked {a.x},{a.y}")
    elif a.cmd == "key":
        hold(a.name, a.seconds)
        print(f"key {a.name} {a.seconds}s")
    elif a.cmd == "seq":
        for step in a.steps.split(","):
            name, sec = step.split(":")
            hold(name, float(sec))
            print(f"key {name} {sec}s")
    elif a.cmd == "type":
        type_text(a.text)
        print(f"typed {a.text}")


if __name__ == "__main__":
    main()
