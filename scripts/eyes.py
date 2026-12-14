"""视觉判断：用模板匹配定位画面锚点。模板放在 scripts/tpl/，用 cut 从当前画面裁出。

用法：
  python eyes.py cut NAME X Y W H       裁模板（客户区坐标）
  python eyes.py find NAME [NAME ...]   全屏查找，打印 分数 中心x 中心y
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

from gwin import grab

sys.stdout.reconfigure(encoding="utf-8")
TPL = Path(__file__).resolve().parent / "tpl"


def screen(region: tuple[int, int, int, int] | None = None) -> np.ndarray:
    """客户区画面（BGR），或客户区内 (x, y, w, h) 一块。"""
    return cv2.cvtColor(np.asarray(grab(region).convert("RGB")), cv2.COLOR_RGB2BGR)


def cut(name: str, x: int, y: int, w: int, h: int) -> Path:
    TPL.mkdir(exist_ok=True)
    path = TPL / f"{name}.png"
    cv2.imwrite(str(path), screen((x, y, w, h)))
    return path


def find(img: np.ndarray, name: str, thresh: float = 0.85,
         box: tuple[int, int, int, int] | None = None, limit: int = 8):
    """返回 [(score, cx, cy)]，按分数降序；坐标为客户区像素。box 限定搜索范围 (x, y, w, h)。"""
    tpl = cv2.imread(str(TPL / f"{name}.png"), cv2.IMREAD_COLOR)
    if tpl is None:
        raise FileNotFoundError(f"模板 {name} 不存在")
    th, tw = tpl.shape[:2]
    x0, y0, bw, bh = box or (0, 0, img.shape[1], img.shape[0])
    res = cv2.matchTemplate(img[y0:y0 + bh, x0:x0 + bw], tpl, cv2.TM_CCOEFF_NORMED)
    ys, xs = np.where(res >= thresh)
    hits: list[tuple[float, int, int]] = []
    for s, x, y in sorted(zip(res[ys, xs].tolist(), xs.tolist(), ys.tolist()), reverse=True):
        if all(abs(x - hx) > tw // 2 or abs(y - hy) > th // 2 for _, hx, hy in hits):
            hits.append((s, x, y))
    return [(s, x + x0 + tw // 2, y + y0 + th // 2) for s, x, y in hits[:limit]]


def best(img: np.ndarray, name: str, thresh: float = 0.85,
         box: tuple[int, int, int, int] | None = None):
    hits = find(img, name, thresh, box, limit=1)
    return hits[0] if hits else None


WORLD_PATCHES = [(330, 300, 220, 220), (1050, 350, 220, 220), (250, 620, 200, 200)]


def shift(prev: np.ndarray, cur: np.ndarray, box: tuple[int, int, int, int], search: int = 220):
    """估计 prev→cur 之间世界画面的位移：把 prev 中 box 区域的补丁到 cur 里找，返回 (dx, dy, score)。"""
    x, y, w, h = box
    sx0, sy0 = max(0, x - search), max(0, y - search)
    sx1, sy1 = min(cur.shape[1], x + w + search), min(cur.shape[0], y + h + search)
    res = cv2.matchTemplate(cur[sy0:sy1, sx0:sx1], prev[y:y + h, x:x + w], cv2.TM_CCOEFF_NORMED)
    _, score, _, loc = cv2.minMaxLoc(res)
    return loc[0] + sx0 - x, loc[1] + sy0 - y, float(score)


def scroll(prev: np.ndarray, cur: np.ndarray):
    """在几块避开界面元素的世界区域里取最可信的一次位移估计，返回 (dx, dy, score)。"""
    return max((shift(prev, cur, box) for box in WORLD_PATCHES), key=lambda r: r[2])


def main() -> None:
    cmd, *args = sys.argv[1:]
    if cmd == "cut":
        name, x, y, w, h = args[0], *map(int, args[1:5])
        print(f"cut {name} <- ({x}, {y}, {w}, {h}) {cut(name, x, y, w, h).name}")
    elif cmd == "find":
        img = screen()
        for name in args:
            hits = find(img, name, 0.7)
            print(name, [(round(s, 3), x, y) for s, x, y in hits])
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
