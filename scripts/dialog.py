"""连点推进剧情对话框：对话框开着才点，关闭或点击不再引起变化就停。

用法：python dialog.py [--max 12] [--x 800] [--y 470]
每点一次把对话框正文存到 local/dialogs/，结束时打印停在哪一步。
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

from gwin import NotForeground, click, grab

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
SKY_REF = ROOT / "local" / "shots" / "010_after_popup.png"  # 没有对话框时的整张截图
PLATE = (700, 20, 120, 40)      # 对话期间顶部中央的说话者名牌
DIALOG = (560, 360, 500, 230)   # 对话框正文
OUT = ROOT / "local" / "dialogs"


def mean_rgb(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("RGB").resize((40, 16)), dtype=float).reshape(-1, 3).mean(axis=0)


def main() -> None:
    ap = argparse.ArgumentParser(description="连点推进剧情对话框")
    ap.add_argument("--max", type=int, default=12)
    ap.add_argument("--x", type=int, default=800)
    ap.add_argument("--y", type=int, default=470)
    ap.add_argument("--prefix", default="d", help="输出文件名前缀，按剧情取名以免互相覆盖")
    a = ap.parse_args()

    l, t, w, h = PLATE
    sky = mean_rgb(Image.open(SKY_REF).crop((l, t, l + w, t + h)))
    OUT.mkdir(parents=True, exist_ok=True)

    prev, stale = None, 0
    for i in range(1, a.max + 1):
        plate = mean_rgb(grab(PLATE))
        if np.abs(plate - sky).sum() < 45:
            print(f"{i}: 名牌区域回到天空色，对话框已关闭，未点击")
            break
        click(a.x, a.y)
        time.sleep(0.9)
        shot = grab(DIALOG)
        cur = np.asarray(shot.convert("RGB").resize((100, 46)), dtype=float)
        diff = -1.0 if prev is None else float(np.abs(cur - prev).mean())
        name = OUT / f"{a.prefix}{i:02d}.png"
        if 0 <= diff < 2.0:
            stale += 1
            print(f"{i}: 点击后对话框没有变化（diff={diff:.1f}），第 {stale} 次")
            if stale >= 2:
                shot.save(name)
                print("连续两次无变化，停止，需要看图判断")
                break
        else:
            stale = 0
            shot.save(name)
            print(f"{i}: 已点击，对话框变化 diff={diff:.1f}，存 {name.name}")
        prev = cur
    else:
        print(f"达到上限 {a.max} 次，对话框仍开着")


if __name__ == "__main__":
    try:
        main()
    except NotForeground as e:
        print(f"中止：{e}")
        sys.exit(3)
