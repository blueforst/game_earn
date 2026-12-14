"""QQ 三国客户端的统一入口：原语、观察与可复用动作。

运行方式（在 QQSG-GLM54 目录下）：
  .venv/Scripts/python.exe scripts/q.py <命令> [参数]
  q.py --help 列出全部命令。
输入类命令发送前都校验游戏在前台，用户切走即停（退出码 3），不发出任何输入。
带 --from 图片 的观察命令可以离线跑，用已存截图验证判断逻辑。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")

from qqsg import steps, ui, vision, win  # noqa: E402
from qqsg.win import NotForeground  # noqa: E402


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def image_or_screen(a):
    return cv2.imread(a.src) if a.src else ui.capture()


# ---- 原语 ----
def cli_fg(a): print(dumps(win.fg_info()))
def cli_shot(a): print(f"saved {a.out} {win.save_shot(a.out, tuple(a.region) if a.region else None, a.scale)}")
def cli_click(a): win.click(a.x, a.y, a.button); print(f"clicked {a.x},{a.y}")
def cli_key(a): win.hold(a.name, a.seconds); print(f"key {a.name} {a.seconds}s")
def cli_seq(a):
    for step in a.steps.split(","):
        name, sec = step.split(":")
        win.hold(name, float(sec))
        print(f"key {name} {sec}s")
def cli_type(a): win.type_text(a.text); print(f"typed {a.text}")


# ---- 观察 ----
def cli_find(a):
    img = image_or_screen(a)
    for name in a.names:
        print(name, [(round(s, 3), x, y) for s, x, y in vision.find(img, name, a.thresh, tuple(a.box) if a.box else None)])
def cli_cut(a): print("cut", vision.cut(image_or_screen(a), a.name, *a.region).name)
def cli_status(a): print(dumps(ui.status(image_or_screen(a))))


# ---- 动作 ----
def cli_g(a): print(dumps(steps.g(a.wait)))
def cli_talk(a): print(dumps(steps.talk(a.max, a.wait)))
def cli_pick(a): print(dumps(steps.pick(a.kind, a.wait)))
def cli_pick_row(a): print(dumps(steps.pick_row(a.wait)))
def cli_goto(a): print(dumps(steps.goto(a.target, a.timeout)))
def cli_confirm(a): print(dumps(steps.confirm(a.wait)))
def cli_run(a): print(dumps(steps.run(a.max, a.budget, a.prefer)))
def cli_page(a): print(dumps(steps.page_through(a.max, a.wait)))
def cli_fight(a): print(dumps(steps.fight(a.key, a.max, a.wait)))


def add_cli(sub) -> None:
    def done(p, func): p.set_defaults(func=func); return p
    done(sub.add_parser("fg", help="前台窗口与客户区"), cli_fg)
    p = sub.add_parser("shot", help="截图存盘；--region 裁客户区内一块，--scale 缩放")
    p.add_argument("out"), p.add_argument("--region", nargs=4, type=int, metavar=("X", "Y", "W", "H"))
    p.add_argument("--scale", type=float, default=1.0)
    done(p, cli_shot)
    p = sub.add_parser("click", help="点击客户区坐标")
    p.add_argument("x", type=int), p.add_argument("y", type=int), p.add_argument("--button", default="left")
    done(p, cli_click)
    p = sub.add_parser("key", help="按住按键若干秒，默认 0.05")
    p.add_argument("name"), p.add_argument("seconds", type=float, nargs="?", default=0.05)
    done(p, cli_key)
    p = sub.add_parser("seq", help="依次按住按键指定秒数，形如 right:1.2,up:0.5")
    p.add_argument("steps")
    done(p, cli_seq)
    p = sub.add_parser("type", help="用 Unicode 键盘事件输入文字（游戏输入框不认）")
    p.add_argument("text")
    done(p, cli_type)

    p = sub.add_parser("find", help="全画面找模板，打印 分数 中心x 中心y；--from 用截图离线验证")
    p.add_argument("names", nargs="+"), p.add_argument("--thresh", type=float, default=0.7)
    p.add_argument("--box", nargs=4, type=int, metavar=("X", "Y", "W", "H"))
    p.add_argument("--from", dest="src", help="离线模式：从这张截图里找")
    done(p, cli_find)
    p = sub.add_parser("cut", help="把画面中 X Y W H 裁成模板 NAME；--from 从截图裁")
    p.add_argument("name"), p.add_argument("--region", nargs=4, type=int, required=True, metavar=("X", "Y", "W", "H"))
    p.add_argument("--from", dest="src")
    done(p, cli_cut)
    p = sub.add_parser("status", help="读界面状态：追踪面板、任务标记；--from 用截图离线验证")
    p.add_argument("--from", dest="src")
    done(p, cli_status)

    p = sub.add_parser("g", help="对身边的 NPC 按 G，报告画面变化、对话框与任务标记")
    p.add_argument("--wait", type=float, default=1.0)
    done(p, cli_g)
    p = sub.add_parser("talk", help="自动找到木框对话框并连点把剧情点完；没变、出现菜单、关闭、画面突变或达到 --max 就停")
    p.add_argument("--max", type=int, default=12), p.add_argument("--wait", type=float, default=0.9)
    done(p, cli_talk)
    p = sub.add_parser("pick", help="在 NPC 菜单里点带「!」（excl）或「?」（quest）的选项")
    p.add_argument("kind", nargs="?", default="excl", choices=["excl", "quest"]), p.add_argument("--wait", type=float, default=1.2)
    done(p, cli_pick)
    p = sub.add_parser("pick_row", help="点对话框菜单里高亮（选中）的那一行，如「请交给我吧」")
    p.add_argument("--wait", type=float, default=1.2)
    done(p, cli_pick_row)
    p = sub.add_parser("goto", help="点追踪面板里的目标名字启动自动寻路，等角色停下；--target npc（第 2 行）或 monster（第 3 行）")
    p.add_argument("--target", default="npc", choices=["npc", "monster"]), p.add_argument("--timeout", type=float, default=40.0)
    done(p, cli_goto)
    p = sub.add_parser("confirm", help="点已知面板（任务说明页、F11 提示）上的「确定」；其他面板上的确定不点，以 unknown_panel 停下")
    p.add_argument("--wait", type=float, default=1.2)
    done(p, cli_confirm)
    p = sub.add_parser("run", help="按画面状态自动选动作推进主线：确定 / 教程 / 菜单 / 剧情 / 寻路 / 打怪 / 按 G；面板出现或消失、动作无效、空转就停")
    p.add_argument("--max", type=int, default=8, help="最多几步"), p.add_argument("--budget", type=float, default=240.0, help="总时长上限（秒）")
    p.add_argument("--prefer", default="auto", choices=["auto", "npc"], help="npc：忽略计数目标，去找目标 NPC 交付")
    done(p, cli_run)
    p = sub.add_parser("page_through", help="把「演示讲解」分页教程翻到底；页面不变、下一页变灰或面板关闭就停")
    p.add_argument("--max", type=int, default=10), p.add_argument("--wait", type=float, default=1.0)
    done(p, cli_page)
    p = sub.add_parser("fight", help="对身旁的怪按技能键，追踪面板计数一变或生命掉破 75%% 就停")
    p.add_argument("key", nargs="?", default="a"), p.add_argument("--max", type=int, default=6), p.add_argument("--wait", type=float, default=1.5)
    done(p, cli_fight)


def main() -> None:
    ap = argparse.ArgumentParser(description="QQ 三国客户端的统一入口")
    sub = ap.add_subparsers(dest="cmd", required=True)
    add_cli(sub)
    a = ap.parse_args()
    try:
        a.func(a)
    except NotForeground as e:
        print(f"中止：{e}")
        sys.exit(3)
    except win.WindowNotFound as e:
        print(f"中止：{e}")
        sys.exit(4)


if __name__ == "__main__":
    main()
