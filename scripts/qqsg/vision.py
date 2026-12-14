"""画面判断：纯函数，只接收图像、返回结果，不碰游戏窗口，可以只拿截图离线验证。

- find / best      模板匹配，模板放 scripts/tpl/；背景必须与裁模板时相近
- shape_find       按颜色形状找纯色图标（比较掩膜交并比），不受背景影响；半透明、随背景变色的精灵不适用
- shift / scroll   两帧之间世界画面滚动了多少
- diff             两帧同一区域的平均差异，判断「变没变」
- blobs            HSV 颜色范围内的连通块，用于纯色图标
- cut              从画面里裁模板
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

TPL = Path(__file__).resolve().parents[1] / "tpl"  # scripts/tpl/，已入库（.gitignore 有例外规则）


def gray(img: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img


STEP = 4  # 比较两帧前缩小的倍数


def small(img: np.ndarray, step: int = STEP) -> np.ndarray:
    """灰度并缩到约 1/step，抑制动画抖动，用来比较两帧。"""
    g = gray(img)
    h, w = max(1, g.shape[0] // step), max(1, g.shape[1] // step)
    return cv2.resize(g, (w, h), interpolation=cv2.INTER_AREA)


def diff(a: np.ndarray, b: np.ndarray, ignore: tuple[int, int, int, int] | None = None) -> float:
    """两幅同尺寸画面的平均绝对差（灰度 0–255），0 表示相同。ignore 区域 (x, y, w, h) 不参与。
    阈值按场景用样本标定，没有通用值。"""
    d = np.abs(small(a).astype(float) - small(b).astype(float))
    if ignore:
        x, y, w, h = ignore
        d[y // STEP:(y + h) // STEP, x // STEP:(x + w) // STEP] = 0
    return float(d.mean())


def load(name: str) -> np.ndarray:
    tpl = cv2.imread(str(TPL / f"{name}.png"), cv2.IMREAD_COLOR)
    if tpl is None:
        raise FileNotFoundError(f"模板 {name} 不存在")
    return tpl


def cut(img: np.ndarray, name: str, x: int, y: int, w: int, h: int) -> Path:
    """把 img 中 (x, y, w, h) 存成模板；img 已是裁剪过的区域时传 x=y=0。"""
    TPL.mkdir(exist_ok=True)
    path = TPL / f"{name}.png"
    cv2.imwrite(str(path), img[y:y + h, x:x + w])
    return path


def find(img: np.ndarray, name: str, thresh: float = 0.85,
         box: tuple[int, int, int, int] | None = None, limit: int = 8) -> list[tuple[float, int, int]]:
    """模板匹配，返回 [(score, cx, cy)] 按分数降序；坐标为 img 内像素。box 限定搜索范围 (x, y, w, h)。"""
    tpl = load(name)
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
    """分数最高的一个命中，没有则 None。"""
    hits = find(img, name, thresh, box, limit=1)
    return hits[0] if hits else None


def shift(prev: np.ndarray, cur: np.ndarray, box: tuple[int, int, int, int], search: int = 220):
    """估计 prev→cur 之间世界画面的位移：把 prev 中 box 区域的补丁到 cur 里找，返回 (dx, dy, score)。"""
    x, y, w, h = box
    sx0, sy0 = max(0, x - search), max(0, y - search)
    sx1, sy1 = min(cur.shape[1], x + w + search), min(cur.shape[0], y + h + search)
    res = cv2.matchTemplate(cur[sy0:sy1, sx0:sx1], prev[y:y + h, x:x + w], cv2.TM_CCOEFF_NORMED)
    _, score, _, loc = cv2.minMaxLoc(res)
    return loc[0] + sx0 - x, loc[1] + sy0 - y, float(score)


def color_mask(img: np.ndarray, ranges) -> np.ndarray:
    """HSV 落在任一范围 [(lo, hi), ...] 内的像素掩膜（255 为命中）。"""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = np.zeros(hsv.shape[:2], np.uint8)
    for lo, hi in ranges:
        mask |= cv2.inRange(hsv, np.array(lo, np.uint8), np.array(hi, np.uint8))
    return mask


def shape_find(img: np.ndarray, name: str, groups, thresh: float = 0.6,
               box: tuple[int, int, int, int] | None = None, limit: int = 8) -> list[tuple[float, int, int]]:
    """按颜色形状找图标：groups 是若干 HSV 范围 (lo, hi)，每个范围各算一张掩膜的交并比，取最小值为分数。

    例：任务标记要求橙色主体与蓝色箭头同时吻合，单独一块橙色不会命中。掩膜比较不受背景影响，
    适合叠在地形、面板上的纯色图标。groups 须与裁模板时的颜色一致。返回 [(iou, cx, cy)] 按分数降序。
    """
    tpl = load(name)
    x0, y0, bw, bh = box or (0, 0, img.shape[1], img.shape[0])
    sub = img[y0:y0 + bh, x0:x0 + bw]
    score = None
    for lo, hi in groups:
        tm = (color_mask(tpl, [(lo, hi)]) > 0).astype(np.float32)
        th, tw = tm.shape
        im = (color_mask(sub, [(lo, hi)]) > 0).astype(np.float32)
        inter = cv2.matchTemplate(im, tm, cv2.TM_CCORR)  # 每个位置上掩膜交集的像素数
        ii = cv2.integral(im)                            # 积分图求同位置掩膜并集中画面一侧的面积
        area = ii[th:, tw:] - ii[:-th, tw:] - ii[th:, :-tw] + ii[:-th, :-tw]
        iou = inter / (area + tm.sum() - inter + 1e-6)
        score = iou if score is None else np.minimum(score, iou)
    ys, xs = np.where(score >= thresh)
    hits: list[tuple[float, int, int]] = []
    for s, x, y in sorted(zip(iou[ys, xs].tolist(), xs.tolist(), ys.tolist()), reverse=True):
        if all(abs(x - hx) > tw // 2 or abs(y - hy) > th // 2 for _, hx, hy in hits):
            hits.append((s, x, y))
    return [(s, x + x0 + tw // 2, y + y0 + th // 2) for s, x, y in hits[:limit]]


def blobs(img: np.ndarray, lo: tuple[int, int, int], hi: tuple[int, int, int], min_area: int = 30):
    """HSV 范围 [lo, hi] 内的连通块，返回 [(cx, cy, area)] 按面积降序；坐标为 img 内像素。"""
    mask = cv2.inRange(cv2.cvtColor(img, cv2.COLOR_BGR2HSV), np.array(lo, np.uint8), np.array(hi, np.uint8))
    n, _, stats, cent = cv2.connectedComponentsWithStats(mask, 8)
    out = [(int(round(cent[i][0])), int(round(cent[i][1])), int(stats[i, 4]))
           for i in range(1, n) if stats[i, 4] >= min_area]
    return sorted(out, key=lambda b: -b[2])
