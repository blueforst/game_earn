"""判断逻辑的离线自检：用本机保存的原生分辨率截图当正例 / 反例，逐项核对模板与阈值。

用法：.venv/Scripts/python.exe scripts/selftest.py
样本在 local/shots/（不入 Git），换机器或删了样本会报缺文件。每项的预期值来自 STATE.md「判断逻辑的验证情况」，
改模板、阈值、界面布局后先跑它；离线通过只说明旧样本没退化，新场景仍要实测。
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")

from qqsg import ui, vision  # noqa: E402

SHOTS = Path(__file__).resolve().parents[1] / "local" / "shots"


def shot(name: str):
    path = SHOTS / f"{name}.png"
    if not path.exists():
        raise FileNotFoundError(f"缺少样本 {path.name}")
    return cv2.imread(str(path))


def near(hit, x, y, tol=4) -> bool:
    """命中 (分数, x, y) 或 (x, y) 的中心是否落在期望位置附近。"""
    return hit is not None and abs(hit[-2] - x) <= tol and abs(hit[-1] - y) <= tol


def main() -> None:
    cases = [
        # (名称, 返回命中的函数, 样本, 期望中心坐标 或 None)
        ("对话框饰件·当前对话", lambda im: ui.dialog(im), "093_elder_dialog_native", (570, 382)),
        ("对话框饰件·无对话", lambda im: ui.dialog(im), "091_gate_native", None),
        ("追踪标题·任务1", lambda im: ui.tracker_hit(im), "097_after_accept_native", (1450, 502)),
        ("追踪标题·任务1另一帧", lambda im: ui.tracker_hit(im), "101_popup_native", (1450, 502)),
        ("追踪标题·任务2树背景", lambda im: ui.tracker_hit(im), "108_tracker_native", (1450, 502)),
        ("追踪标题·无任务", lambda im: ui.tracker_hit(im), "091_gate_native", None),
        ("追踪标题·接任务前", lambda im: ui.tracker_hit(im), "096_quest_offer_native", None),
        ("菜单项「!」", lambda im: ui.menu_items(im, "excl", ui.dialog(im))[0], "095_elder_menu_native", (621, 616)),
        ("菜单项「!」·剧情页没有", lambda im: ui.dialog(im) and ui.menu_items(im, "excl", ui.dialog(im)), "093_elder_dialog_native", []),
        ("高亮行·任务说明", lambda im: ui.highlight_row(im, ui.dialog(im)), "096_quest_offer_native", (785, 611)),
        ("高亮行·主菜单", lambda im: ui.highlight_row(im, ui.dialog(im)), "095_elder_menu_native", (643, 614)),
        ("高亮行·剧情页没有", lambda im: ui.highlight_row(im, ui.dialog(im)), "093_elder_dialog_native", None),
        ("确定按钮·任务说明页", lambda im: ui.buttons(im)[0], "104_native", (807, 725)),
        ("确定按钮·F11提示", lambda im: ui.buttons(im)[0], "101_popup_native", (715, 684)),
        ("确定按钮·没有", lambda im: ui.buttons(im), "091_gate_native", []),
        ("已知面板·任务页", lambda im: ui.ok_panel(im), "104_native", "panel_quest"),
        ("已知面板·F11提示", lambda im: ui.ok_panel(im), "101_popup_native", "panel_f11"),
        ("已知面板·无", lambda im: ui.ok_panel(im), "091_gate_native", None),
        ("教程标题", lambda im: ui.tutorial(im), "110_tutorial_native", (451, 333)),
        ("教程标题·无", lambda im: ui.tutorial(im), "091_gate_native", None),
        ("下一页·首页", lambda im: ui.next_button(im, ui.tutorial(im)), "110_tutorial_native", (1125, 885)),
        ("下一页·悬停", lambda im: ui.next_button(im, ui.tutorial(im)), "111_tut_p2_native", (1125, 885)),
        ("下一页·末页没有", lambda im: ui.next_button(im, ui.tutorial(im)), "113_tut_last_native", None),
        ("关闭·末页", lambda im: ui.close_button(im, ui.tutorial(im)), "113_tut_last_native", (1125, 885)),
        ("关闭·首页没有", lambda im: ui.close_button(im, ui.tutorial(im)), "110_tutorial_native", None),
        ("世界标记「!」", lambda im: (ui.marks(im, "excl") or [None])[0], "091_gate_native", (775, 542)),
        ("世界标记「?」", lambda im: (ui.marks(im, "quest") or [None])[0], "078_turnin_menu", (762, 343)),
        ("世界标记·交叉不误报!", lambda im: ui.marks(im, "excl"), "078_turnin_menu", []),
        ("世界标记·交叉不误报?", lambda im: ui.marks(im, "quest"), "091_gate_native", []),
        ("小地图「!」", lambda im: (ui.minimap_marks(im) or [None])[0], "086_resume", (1449, 63)),
        ("小地图「!」·没有", lambda im: ui.minimap_marks(im), "043_native", []),
    ]
    failed = 0
    for name, fn, sample, want in cases:
        try:
            got = fn(shot(sample))
            if want is None or want == []:
                ok = not got
            elif isinstance(want, str):
                ok = got == want
            elif isinstance(want, list):
                ok = got == []
            else:
                ok = near(got, *want)
        except Exception as e:  # 样本缺文件、模板缺失等都算失败，不让自检中途退出
            got, ok = f"{type(e).__name__}: {e}", False
        failed += not ok
        print(f"{'通过' if ok else '失败'}  {name}  期望={want}  实得={got}")

    bools = [
        ("计数目标·三行任务", "116_east_suburb_native", True),
        ("计数目标·两行任务有气泡", "097_after_accept_native", False),
        ("计数目标·两行任务", "108_tracker_native", False),
    ]
    for name, sample, want in bools:
        try:
            im = shot(sample)
            got = ui.count_objective(im, ui.tracker_hit(im))
            ok = got == want
        except Exception as e:
            got, ok = f"{type(e).__name__}: {e}", False
        failed += not ok
        print(f"{'通过' if ok else '失败'}  {name}  期望={want}  实得={got}")

    for name, sample, want in (("生命条·满血", "116_east_suburb_native", 1.0),):
        got = ui.hp_ratio(shot(sample))
        ok = got == want
        failed += not ok
        print(f"{'通过' if ok else '失败'}  {name}  期望={want}  实得={got}")

    missing = ui.missing_templates()
    if missing:
        print(f"提示：还没有采到样本的模板 {missing}")
    print(f"合计 {len(cases) + len(bools) + 1} 项，失败 {failed} 项")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
