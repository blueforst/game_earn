"""界面布局与状态读取。坐标都相对客户区左上角（1600×1200 客户区），取自实测截图。

改分辨率或界面布局后，这里的常量要用新截图重新标定。
"""
from __future__ import annotations

import hashlib

import cv2
import numpy as np

from . import vision
from .win import grab

TRACKER = (1330, 440, 280, 300)    # 右侧「任务追踪」面板，有进行中的任务才出现
MINIMAP = (1347, 0, 246, 187)     # 右上小地图
MARK_ORANGE = ((14, 150, 110), (30, 255, 255))  # 任务标记「!」「?」的橙色主体
MARK_BLUE = ((96, 150, 80), (113, 255, 255))    # 标记上方的蓝色箭头
MARK_COLORS = [MARK_ORANGE, MARK_BLUE]          # 世界里任务标记用到的全部颜色
ITEM_YELLOW = ((18, 180, 180), (35, 255, 255))  # NPC 菜单项前的小图标（黄「!」/「?」）
ITEM_CLICK_DX = 80                             # 点选项时点在图标右侧的文字上
ROW_BLUE = ((95, 150, 150), (110, 255, 255))   # 菜单里高亮（选中）选项行的蓝色条
# 避开界面元素的世界区域，用来估计镜头滚动
WORLD_PATCHES = [(330, 300, 220, 220), (1050, 350, 220, 220), (250, 620, 200, 200)]
# 对话框版式：正文区域与点击点（历史记录，供对照）。实际使用时按木框左上角饰件自动定位，见 dialog()
DIALOGS = {
    "qixingtan": {"body": (560, 360, 500, 230), "plate": (700, 20, 120, 40), "click": (800, 470)},
    "bajun": {"body": (565, 395, 490, 195), "click": (700, 520)},
}
DLG_BODY_OFF = (-5, 13, 490, 195)  # 正文区域相对饰件中心 (cx, cy) 的位置，老者与廖化的对话框一致
DLG_CLICK_OFF = (130, 138)        # 正文内一个安全的点击点相对饰件中心的位置


def capture() -> np.ndarray:
    """客户区整幅画面（BGR）。被其他窗口遮挡时截到的是遮挡物，发送输入前仍要校验前台。"""
    return cv2.cvtColor(np.asarray(grab().convert("RGB")), cv2.COLOR_RGB2BGR)


def crop(img: np.ndarray, box: tuple[int, int, int, int] | None) -> np.ndarray:
    return img[box[1]:box[1] + box[3], box[0]:box[0] + box[2]] if box else img


def sig(img: np.ndarray) -> str:
    """区域的粗略指纹，用来在报告里对比前后两帧；精确判断用 vision.diff。"""
    g = vision.small(img)
    return hashlib.md5((g // 16).astype(np.uint8).tobytes()).hexdigest()[:8]


TITLE_YELLOW = ((18, 150, 180), (28, 255, 255))  # 「任务追踪」标题字体的颜色
# 追踪面板里可点击的目标名字相对标题中心的位置：第 2 行 NPC、第 3 行怪物
TRACKER_LINK_OFFS = {"npc": (-50, 33), "monster": (-32, 53)}


def tracker_hit(img: np.ndarray):
    """「任务追踪」面板的标题，返回 (iou, cx, cy)；面板没出现（没有进行中的任务）返回 None。

    用字体颜色的掩膜做形状匹配。面板半透明，字色随背后的场景偏移：实测正例 1.0 / 0.907 / 0.724
    （背后是树时最低），反例最高 0.36，阈值取 0.55。"""
    hits = vision.shape_find(img, "tracker_title", [TITLE_YELLOW], 0.55, box=TRACKER, limit=1)
    return hits[0] if hits else None


def tracker_visible(img: np.ndarray) -> bool:
    return tracker_hit(img) is not None


def marks(img: np.ndarray, kind: str, box: tuple[int, int, int, int] | None = None):
    """世界画面里带蓝箭头的任务标记，kind 为 excl（!，可接）或 quest（?，继续或交付），返回 [(iou, cx, cy)]。

    标记是半透明精灵，颜色随背景变；这里只认「橙色主体 + 蓝色箭头」同时在颜色范围内的变体。
    无箭头的标记（如城里的「?」）会漏检，流程不依赖它：按 G 后看对话框是否打开更可靠。"""
    return vision.shape_find(img, f"mark_{kind}", MARK_COLORS, 0.75, box)


def minimap_marks(img: np.ndarray):
    """小地图上的「!」，坐标已换算回客户区。截图不包含小地图区域时返回空。"""
    x0, y0, w, h = MINIMAP
    if img.shape[1] < x0 + w or img.shape[0] < y0 + h:
        return []
    return [(s, x0 + x, y0 + y) for s, x, y in vision.shape_find(crop(img, MINIMAP), "mm_excl", [MARK_ORANGE], 0.8)]


def all_marks(img: np.ndarray) -> dict:
    return {"!": marks(img, "excl"), "?": marks(img, "quest"), "mm!": minimap_marks(img)}


def mark_bbox(img: np.ndarray, box: tuple[int, int, int, int]):
    """box 内最大的橙色块与最大的蓝色块的合并包围盒（相对整幅画面），用来裁任务标记模板；缺任一则 None。"""
    x, y, w, h = box
    hsv = cv2.cvtColor(img[y:y + h, x:x + w], cv2.COLOR_BGR2HSV)
    boxes = []
    for lo, hi in (MARK_ORANGE, MARK_BLUE):
        mask = cv2.inRange(hsv, np.array(lo, np.uint8), np.array(hi, np.uint8))
        n, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
        if n < 2:
            return None
        boxes.append(stats[1 + int(np.argmax(stats[1:, 4])), :4])
    bx, by = min(b[0] for b in boxes), min(b[1] for b in boxes)
    return (x + int(bx), y + int(by),
            int(max(b[0] + b[2] for b in boxes) - bx), int(max(b[1] + b[3] for b in boxes) - by))


def dialog(img: np.ndarray):
    """木框对话框是否打开：找左上角饰件，返回 (score, cx, cy)，没打开返回 None。老者、廖化的对话框同一套木框。"""
    return vision.best(img, "dlg_corner_wood", 0.85)


def dialog_parts(hit):
    """由饰件命中位置推出 (正文区域, 点击点)。"""
    _, cx, cy = hit
    x, y, w, h = DLG_BODY_OFF
    return (cx + x, cy + y, w, h), (cx + DLG_CLICK_OFF[0], cy + DLG_CLICK_OFF[1])


def menu_box(hit):
    """NPC 菜单（「你想找我做点什么事吗？」下面的选项列表）所在的搜索范围，比正文区域更靠下。"""
    _, cx, cy = hit
    return cx - 5, cy + 13, 490, 260


def menu_items(img: np.ndarray, kind: str, hit):
    """NPC 菜单里带「!」（excl，可接）或「?」（quest，继续或交付）的选项，返回 [(iou, cx, cy)]。

    真命中实测 1.0，其他画面里相近的黄色细条最高 0.62，阈值取 0.75。该种图标还没采到样本时
    （模板文件不存在）返回空，不中断流程；见 missing_templates()。"""
    try:
        return vision.shape_find(img, f"opt_{kind}", [ITEM_YELLOW], 0.75, box=menu_box(hit))
    except FileNotFoundError:
        return []


def missing_templates() -> list[str]:
    """应当有、但还没从真实画面采到样本的模板。"""
    return [n for n in ("opt_excl", "opt_quest", "tracker_title", "dlg_corner_wood", "mm_excl") if not (vision.TPL / f"{n}.png").exists()]


def menu_open(img: np.ndarray):
    """对话框开着且已变成带选项的菜单，返回饰件命中；否则 None。"""
    hit = dialog(img)
    if hit and (menu_items(img, "excl", hit) or menu_items(img, "quest", hit)):
        return hit
    return None


def highlight_row(img: np.ndarray, hit):
    """对话框菜单里高亮（选中）的那一行，返回其蓝色高亮条中心 (cx, cy)；没有则 None。"""
    x, y, w, h = menu_box(hit)
    blobs = vision.blobs(crop(img, (x, y, w, h)), *ROW_BLUE, min_area=800)
    return (x + blobs[0][0], y + blobs[0][1]) if blobs else None


def buttons(img: np.ndarray, name: str = "btn_ok") -> list[tuple[float, int, int]]:
    """全画面找按钮模板，返回 [(score, cx, cy)]。btn_ok 实测：确定 0.94–1.0，取消 0.81，其他 ≤0.66。
    另一种皮肤的小「确定」会漏检（0.66），遇到时再补模板。"""
    return vision.find(img, name, 0.88, limit=4)


# 「确定」可以放心点的已知面板：任务说明页（书本图标 +「任务」）、F11 屏蔽玩家提示。其余面板上的
# 「确定」可能是传送、消费等确认框，confirm 遇到会停下等人看。
KNOWN_OK_PANELS = ("panel_quest", "panel_f11")


def ok_panel(img: np.ndarray):
    """画面里是否有已知可以点「确定」的面板，返回它的模板名；没有则 None。"""
    for name in KNOWN_OK_PANELS:
        if vision.best(img, name, 0.85):
            return name
    return None


def tutorial(img: np.ndarray):
    """「演示讲解」分页教程面板是否打开，返回标题模板命中 (score, cx, cy)；没有则 None。"""
    return vision.best(img, "tut_title", 0.85)


def tutorial_parts(hit):
    """由标题命中位置推出 (页面内容区域, 翻页按钮搜索范围)。范围要比按钮四周多出至少一个按钮的宽度。"""
    _, cx, cy = hit
    return (cx - 71, cy + 27, 840, 510), (cx + 540, cy + 505, 240, 80)


def next_button(img: np.ndarray, hit):
    """教程面板右下角的「下一页」，用首字「下」的字形模板找，返回 (score, cx, cy)；没有则 None。

    只认首字：整块按钮模板在鼠标悬停时会掉到 0.88 以下，而「上」「下」两个字形差别明显。
    实测 下一页 1.0 / 悬停 0.961，上一页 0.54–0.57，无面板 ≤0.51。末页变灰后的分数待实测。"""
    return vision.best(img, "nav_next", 0.85, box=tutorial_parts(hit)[1])


def close_button(img: np.ndarray, hit):
    """教程面板末页按钮位置的「关闭」，用首字「关」的字形模板找。实测 末页 1.0，有「下一页」的页 ≤0.74。"""
    return vision.best(img, "nav_close", 0.85, box=tutorial_parts(hit)[1])


HP_BOX = (128, 32, 150, 24)                    # 左上角生命条的绿色填充区
HP_GREEN = ((35, 100, 80), (60, 255, 255))     # 生命条的绿色填充
COUNT_BOX_OFF = (0, 41, 32, 24)                # 追踪面板第 3 行计数字符（如 0/5）相对标题中心的位置


def hp_ratio(img: np.ndarray) -> float:
    """生命条填充比例 0–1：绿色占该列 25% 以上的列数占比。中间叠着白色数字，占比会掉到 0.38，
    所以阈值取 0.25。满血实测 1.0；掉血后的读数待实测。"""
    sub = crop(img, HP_BOX)
    m = vision.color_mask(sub, [HP_GREEN]) > 0
    return round(float((m.sum(axis=0) > sub.shape[0] * 0.25).mean()), 2)


def count_box(hit):
    """追踪面板第 3 行计数区域的客户区坐标 (x, y, w, h)。"""
    x, y, w, h = COUNT_BOX_OFF
    return hit[1] + x, hit[2] + y, w, h


def white_pixels(sub) -> int:
    """近白色（亮且不饱和）的像素数，用来找面板上的白色文字。"""
    hsv = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV)
    return int(((hsv[:, :, 2] >= 225) & (hsv[:, :, 1] <= 45)).sum())


def count_objective(img: np.ndarray, hit) -> bool:
    """追踪面板第 3 行是否有计数目标（「消灭怪物: 竹叶青 0/5」这类）：行首标签和计数框里都要有成片白字。

    只看行首会被叠在面板上的白色引导气泡骗到（实测两行任务的 097 截图误判）。"""
    return white_pixels(crop(img, (hit[1] - 112, hit[2] + 43, 62, 20))) >= 30 \
        and white_pixels(crop(img, count_box(hit))) >= 12


def status(img: np.ndarray | None = None) -> dict:
    """读一次界面状态。只含能稳定看出的信号，读不出文字。"""
    img = capture() if img is None else img
    return {"tracker": tracker_visible(img), "hp": hp_ratio(img), **all_marks(img), "sig": sig(img)}
