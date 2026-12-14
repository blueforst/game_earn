"""连点「下一页」阅读分页面板：每点一次存一张面板截图，页面不再变化就停。

用法：python pager.py --x 1170 --y 884 --region 350 315 885 590 --prefix tut [--max 8]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

from gwin import NotForeground, click, grab

sys.stdout.reconfigure(encoding="utf-8")
OUT = Path(__file__).resolve().parents[1] / "local" / "dialogs"


def main() -> None:
    ap = argparse.ArgumentParser(description="连点「下一页」阅读分页面板")
    ap.add_argument("--x", type=int, required=True)
    ap.add_argument("--y", type=int, required=True)
    ap.add_argument("--region", nargs=4, type=int, required=True, metavar=("X", "Y", "W", "H"))
    ap.add_argument("--prefix", default="page")
    ap.add_argument("--max", type=int, default=8)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    prev, stale = None, 0
    for i in range(1, a.max + 1):
        click(a.x, a.y)
        time.sleep(0.8)
        shot = grab(tuple(a.region))
        cur = np.asarray(shot.convert("RGB").resize((120, 80)), dtype=float)
        diff = -1.0 if prev is None else float(np.abs(cur - prev).mean())
        name = OUT / f"{a.prefix}{i:02d}.png"
        if 0 <= diff < 1.0:
            stale += 1
            print(f"{i}: 页面没有变化（diff={diff:.1f}），第 {stale} 次")
            if stale >= 2:
                print("连续两次无变化，停止")
                break
        else:
            stale = 0
            shot.save(name)
            print(f"{i}: 已翻页 diff={diff:.1f}，存 {name.name}")
        prev = cur
    else:
        print(f"达到上限 {a.max} 次")


if __name__ == "__main__":
    try:
        main()
    except NotForeground as e:
        print(f"中止：{e}")
        sys.exit(3)
