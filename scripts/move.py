"""闭环移动：每一小步后截图，用模板位置判断是否到位，停滞就停。

用法：
  python move.py align NAME [--tol 12] [--max 10]   走到与模板 NAME 的 x 对齐
  python move.py climb [--max 12]                    面向梯子按住 ↑ 逐段上爬，世界画面不再滚动即停
"""
from __future__ import annotations

import argparse
import sys
import time

import eyes
from gwin import NotForeground, hold

sys.stdout.reconfigure(encoding="utf-8")
SPEED = 150  # 水平移动的粗略速度，像素/秒，只用来估算步长，不依赖它算距离


def median(values: list[int]) -> float:
    values = sorted(values)
    return values[len(values) // 2]


def align(name: str, tol: int, max_steps: int) -> str:
    prev_dx, stuck = None, 0
    for i in range(1, max_steps + 1):
        img = eyes.screen()
        me = eyes.best(img, "me", 0.8)
        target = eyes.find(img, name, 0.8)
        if not me:
            return "中止：找不到 me"
        if not target:  # 走近后目标常被角色精灵挡住，之前找得到而现在找不到，视为已到位
            return "target_lost" if prev_dx is not None else f"中止：找不到 {name}"
        tx = median([h[1] for h in target])
        dx = tx - me[1]
        print(f"{i}: me.x={me[1]} {name}.x={tx:.0f} dx={dx:+d}")
        if abs(dx) <= tol:
            return "aligned"
        if prev_dx is not None and abs(abs(dx) - abs(prev_dx)) < 4:
            stuck += 1
            print(f"   没有接近，第 {stuck} 次")
            if stuck >= 4:
                return "stuck"
            if stuck % 2 == 0:
                hold("space", 0.1)
                time.sleep(0.4)
        else:
            stuck = 0
        prev_dx = dx
        hold("right" if dx > 0 else "left", min(0.8, max(0.12, abs(dx) / SPEED)))
        time.sleep(0.15)
    return "max_steps"


def climb(max_steps: int) -> str:
    """按住 ↑ 逐段上爬。镜头跟随角色，攀爬时世界画面整体下移。
    还没爬起来时左右微调找攀爬区；爬起来之后连续两步不滚动即判定到顶。"""
    nudges = iter([("left", 0.15), ("right", 0.3), ("right", 0.15), ("left", 0.45), ("left", 0.3)])
    same, climbed = 0, False
    for i in range(1, max_steps + 1):
        before = eyes.screen()
        hold("up", 0.6)
        time.sleep(0.25)
        dx, dy, score = eyes.scroll(before, eyes.screen())
        print(f"{i}: dy={dy:+d} dx={dx:+d} score={score:.2f}")
        if score >= 0.6 and abs(dy) >= 6:
            climbed, same = True, 0
            continue
        same += 1
        if same < 2:
            continue
        if climbed:
            return "画面不再滚动：已到顶"
        try:
            key, sec = next(nudges)
        except StopIteration:
            return "左右微调后仍爬不起来：面前可能没有梯子"
        print(f"   没爬起来，微调 {key} {sec}s")
        hold(key, sec)
        time.sleep(0.3)
        same = 0
    return "max_steps"


def main() -> None:
    ap = argparse.ArgumentParser(description="闭环移动")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("align")
    a.add_argument("name"), a.add_argument("--tol", type=int, default=12), a.add_argument("--max", type=int, default=10)
    c = sub.add_parser("climb")
    c.add_argument("--max", type=int, default=12)
    args = ap.parse_args()
    result = align(args.name, args.tol, args.max) if args.cmd == "align" else climb(args.max)
    print(f"结果：{result}")


if __name__ == "__main__":
    try:
        main()
    except NotForeground as e:
        print(f"中止：{e}")
        sys.exit(3)
