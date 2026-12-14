"""窗口与输入原语：定位游戏窗口、校验前台、截图、鼠标与键盘。

所有坐标都相对客户区左上角，单位是物理像素。每个输入动作发送前都会校验前台窗口，
用户切走时抛出 NotForeground，什么也不发送。按键抬起不受校验限制，避免按键卡住。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import time
from pathlib import Path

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
user32.GetWindowTextW.argtypes = (wt.HWND, wt.LPWSTR, ctypes.c_int)
user32.GetClassNameW.argtypes = (wt.HWND, wt.LPWSTR, ctypes.c_int)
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


def fg_info() -> dict:
    """前台窗口是谁、游戏客户区在哪。只读诊断，不改变窗口状态。"""
    h = user32.GetForegroundWindow()
    title, cls = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(h, title, 256)
    user32.GetClassNameW(h, cls, 256)
    return {"foreground": is_foreground(), "client_rect": client_rect(),
            "fg_class": cls.value, "fg_title": title.value}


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


def click(x: int, y: int, button: str = "left", hold_time: float = 0.06, hover_time: float = 0.15) -> None:
    """先挪到目标上停 hover_time 再按。太短（实测 0.03 秒）时，鼠标长途移动后的第一次点击偶尔不生效。"""
    down, up = _BUTTONS[button]
    move(x, y)
    time.sleep(hover_time)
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
    """用 Unicode 键盘事件输入文字，不依赖输入法状态（游戏输入框不认，需要时另想办法）。"""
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
    """截取客户区，或客户区内的一块区域 (x, y, w, h)。不要求游戏在前台，但被遮挡时截到的是遮挡物。"""
    from PIL import ImageGrab
    l, t, r, b = client_rect()
    if region:
        x, y, w, h = region
        l, t, r, b = l + x, t + y, min(l + x + w, r), min(t + y + h, b)
    return ImageGrab.grab(bbox=(l, t, r, b), all_screens=True)


def save_shot(out: str, region: tuple[int, int, int, int] | None = None, scale: float = 1.0) -> tuple[int, int]:
    """截图存盘，返回存下的尺寸。"""
    img = grab(region)
    if scale != 1:
        img = img.resize((round(img.width * scale), round(img.height * scale)))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return img.size
