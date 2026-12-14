"""可复用动作：每个动作 = 截前 → 最小输入 → 截后 → 判断，返回结构化结果并存证据图。

证据存 local/runs/<时分秒>_<动作>_<标记>.png。判断只回答「变没变、哪里有标记」，
读文字、决定下一步交给调用者；拿不准就停下，不连发。
"""
from __future__ import annotations

import time
from pathlib import Path

import cv2

from . import ui, vision
from .win import click, hold, move

RUNS = Path(__file__).resolve().parents[2] / "local" / "runs"
SAME = 2.0   # 对话框正文两帧差异低于此值视为「没翻页」，由实测日志标定
JUMP = 12.0  # 对话框以外两帧差异高于此值视为「画面突变」（传送、切场景），立即停
MOVE = 3.0   # 整幅画面相邻两帧差异高于此值视为「角色在移动」，由 goto 的日志标定


def save(name: str, tag: str, img, box=None, scale: float = 1.0) -> Path:
    """把整幅或区域的截图存为证据，返回路径。"""
    part = ui.crop(img, box)
    if scale != 1:
        part = cv2.resize(part, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    RUNS.mkdir(parents=True, exist_ok=True)
    path = RUNS / f"{time.strftime('%H%M%S')}_{name}_{tag}.png"
    cv2.imwrite(str(path), part)
    return path


def settle(box=None, wait: float = 0.3, stable: int = 2, timeout: float = 6.0):
    """等到画面（或 box 区域）连续 stable 次不再变化，返回最后一帧；超时也返回最后一帧。"""
    last, same, t0 = ui.capture(), 0, time.time()
    while time.time() - t0 < timeout:
        time.sleep(wait)
        cur = ui.capture()
        same = same + 1 if vision.diff(ui.crop(last, box), ui.crop(cur, box)) < 0.5 else 0
        last = cur
        if same >= stable:
            break
    return last


def g(wait: float = 1.0) -> dict:
    """对身边的 NPC 按 G，报告画面变化、对话框与任务标记。"""
    before = ui.capture()
    hold("g", 0.05)
    time.sleep(wait)
    after = settle(wait=0.25)
    return {"step": "g", "diff": round(vision.diff(before, after), 2), "dialog": ui.dialog(after) is not None,
            "tracker": ui.tracker_visible(after), "marks": ui.all_marks(after),
            "shot": str(save("g", "after", after, scale=0.5))}


def talk(max_clicks: int = 12, wait: float = 0.9) -> dict:
    """连点木框对话框把剧情点完。每点一次判断：翻页 / 没变 / 菜单出现 / 关闭 / 画面突变，除翻页外都停。

    log 里每次点击记 page（正文两帧差异）与 outside（正文以外两帧差异），SAME、JUMP 用它们标定。
    """
    prev, log, pages = ui.capture(), [], 0
    stop, tag = "max", "after"
    for i in range(1, max_clicks + 1):
        hit = ui.dialog(prev)
        if hit is None:  # 开始时就没有对话框不算异常；点着点着没了说明剧情结束
            stop = "no_dialog" if i == 1 else "closed"
            break
        if ui.menu_open(prev):
            stop = "menu"
            break
        if ui.highlight_row(prev, hit):  # 没有图标项、只有高亮文字行（如「请交给我吧」）：交给 pick_row
            stop = "rows"
            break
        body, (x, y) = ui.dialog_parts(hit)
        click(x, y)
        time.sleep(wait)
        cur = settle(box=body, wait=0.2, stable=2, timeout=3.0)
        page, outside = vision.diff(ui.crop(prev, body), ui.crop(cur, body)), vision.diff(prev, cur, ignore=body)
        log.append({"n": i, "page": round(page, 2), "outside": round(outside, 2)})
        if outside >= JUMP:
            stop, tag, prev = "scene_jump", "jump", cur
            break
        if page >= SAME:
            pages += 1
            save(f"talk_p{pages}", "page", cur, body)
        prev = cur
        if page < SAME and len(log) >= 2 and log[-2]["page"] < SAME:
            stop = "stale"
            break
    return {"step": "talk", "stop": stop, "clicks": len(log), "log": log, "dialog": ui.dialog(prev) is not None,
            "tracker": ui.tracker_visible(prev), "marks": ui.all_marks(prev),
            "shot": str(save("talk", tag, prev, scale=0.5))}


def pick(kind: str = "excl", wait: float = 1.2) -> dict:
    """在 NPC 菜单里点带「!」（excl，可接）或「?」（quest，继续或交付）的选项，报告之后的变化。"""
    before = ui.capture()
    hit = ui.dialog(before)
    items = ui.menu_items(before, kind, hit) if hit else []
    if not items:
        return {"step": "pick", "stop": "no_dialog" if hit is None else "no_item",
                "shot": str(save("pick", "after", before, scale=0.5))}
    _, x, y = items[0]
    click(x + ui.ITEM_CLICK_DX, y)
    time.sleep(wait)
    after = settle(wait=0.25)
    return {"step": "pick", "kind": kind, "item": [x, y], "diff": round(vision.diff(before, after), 2),
            "dialog": ui.dialog(after) is not None, "tracker": ui.tracker_visible(after), "marks": ui.all_marks(after),
            "shot": str(save("pick", "after", after, scale=0.5))}


def pick_row(wait: float = 1.2) -> dict:
    """点对话框菜单里高亮（选中）的那一行，如任务说明下的「请交给我吧」。报告之后的变化。"""
    before = ui.capture()
    hit = ui.dialog(before)
    row = ui.highlight_row(before, hit) if hit else None
    if row is None:
        return {"step": "pick_row", "stop": "no_dialog" if hit is None else "no_row",
                "shot": str(save("pick_row", "after", before, scale=0.5))}
    click(*row)
    time.sleep(wait)
    after = settle(wait=0.25)
    return {"step": "pick_row", "row": [row[0], row[1]], "diff": round(vision.diff(before, after), 2),
            "dialog": ui.dialog(after) is not None, "tracker": ui.tracker_visible(after), "marks": ui.all_marks(after),
            "shot": str(save("pick_row", "after", after, scale=0.5))}


def goto(target: str = "npc", timeout: float = 40.0) -> dict:
    """点追踪面板里的目标名字启动自动寻路，等角色停下来。target 为 npc（第 2 行）或 monster（第 3 行）。

    整幅画面两帧差异超过 MOVE 视为在移动；移动过之后连续 4 次（约 2 秒）不动视为到达。
    log 是每 0.5 秒一次的差异值，阈值用真实样本标定。
    """
    before = ui.capture()
    hit = ui.tracker_hit(before)
    if hit is None:
        return {"step": "goto", "stop": "no_tracker", "shot": str(save("goto", "after", before, scale=0.5))}
    dx, dy = ui.TRACKER_LINK_OFFS[target]
    click(hit[1] + dx, hit[2] + dy)
    last, log, still, t0 = before, [], 0, time.time()
    while time.time() - t0 < timeout:
        time.sleep(0.5)
        cur = ui.capture()
        log.append(round(vision.diff(last, cur), 1))
        still = 0 if log[-1] >= MOVE else still + 1
        last = cur
        moved = any(v >= MOVE for v in log)
        if (moved and still >= 4) or (not moved and len(log) >= 12):  # 6 秒内没动就不等了
            break
    moved = any(v >= MOVE for v in log)
    stop = "arrived" if moved and still >= 4 else "timeout" if moved else "no_move"
    return {"step": "goto", "stop": stop, "secs": round(time.time() - t0, 1), "log": log, "tracker": ui.tracker_visible(last),
            "dialog": ui.dialog(last) is not None, "marks": ui.all_marks(last),
            "shot": str(save("goto", "after", last, scale=0.5))}


def confirm(wait: float = 1.2) -> dict:
    """点「已知面板」上的「确定」按钮（任务说明页、F11 提示），报告之后还剩哪些确定按钮。

    画面上有「确定」但不是已知面板时不点，以 unknown_panel 停下：那可能是传送、消费的确认框。"""
    before = ui.capture()
    hits = ui.buttons(before)
    panel = ui.ok_panel(before)
    if not hits or panel is None:
        return {"step": "confirm", "stop": "no_button" if not hits else "unknown_panel",
                "shot": str(save("confirm", "after", before, scale=0.5))}
    click(hits[0][1], hits[0][2])
    time.sleep(wait)
    after = settle(wait=0.25)
    return {"step": "confirm", "panel": panel, "clicked": [round(hits[0][0], 2), hits[0][1], hits[0][2]],
            "diff": round(vision.diff(before, after), 2), "left": [[round(s, 2), x, y] for s, x, y in ui.buttons(after)],
            "dialog": ui.dialog(after) is not None, "tracker": ui.tracker_visible(after), "marks": ui.all_marks(after),
            "shot": str(save("confirm", "after", after, scale=0.5))}


def page_through(max_pages: int = 10, wait: float = 1.0) -> dict:
    """把「演示讲解」分页教程翻到底并收起面板。

    先把鼠标挪到面板标题上（按钮刚被点过时处于悬停 / 按下状态，模板分数会掉下来），认出「下一页」后
    只要面板还在、页面还在变就点同一位置；连续两次页面不变时，按钮处应已换成「关闭」，认出来就点它。
    面板自己关了也停。每次点击前都确认面板还在，不会把点击落到场景里。每一页正文存到 local/runs/。
    """
    prev = ui.capture()
    hit = ui.tutorial(prev)
    if hit is None:
        return {"step": "page_through", "stop": "no_tutorial", "shot": str(save("page_through", "after", prev, scale=0.5))}
    page, navbox = ui.tutorial_parts(hit)
    move(hit[1], hit[2])  # 鼠标停到标题上，离开按钮
    time.sleep(0.4)
    prev = ui.capture()

    def close_panel() -> str:
        nonlocal prev
        pos = ui.close_button(prev, hit)
        if pos is None:
            return "stale"
        click(pos[1], pos[2])
        time.sleep(wait)
        prev = settle(wait=0.2, stable=2, timeout=3.0)
        return "closed" if ui.tutorial(prev) is None else "still_open"

    nxt = ui.next_button(prev, hit)
    if nxt is None:  # 一开始就没有「下一页」：已经在末页
        stop = close_panel()
        log, pages = [], 0
    else:
        log, stale, pages = [], 0, 0
        stop = "max_pages"
        for i in range(1, max_pages + 1):
            if ui.tutorial(prev) is None:
                stop = "closed"
                break
            click(nxt[1], nxt[2])
            time.sleep(wait)
            cur = settle(box=page, wait=0.2, stable=2, timeout=3.0)
            changed = vision.diff(ui.crop(prev, page), ui.crop(cur, page))
            log.append(round(changed, 1))
            stale = stale + 1 if changed < SAME else 0
            if stale == 0:
                pages += 1
                save(f"page{pages}", "page", cur, page)
            prev = cur
            if stale >= 2:
                move(hit[1], hit[2])
                time.sleep(0.4)
                prev = ui.capture()
                stop = close_panel()
                break
    return {"step": "page_through", "stop": stop, "pages": pages, "log": log, "tutorial": ui.tutorial(prev) is not None,
            "buttons": [[round(s, 2), x, y] for s, x, y in ui.buttons(prev)], "tracker": ui.tracker_visible(prev),
            "dialog": ui.dialog(prev) is not None, "shot": str(save("page_through", "after", prev, scale=0.5))}


COUNT_CHANGE = 3.0  # 计数区两帧差异高于此值视为「计数变了」；静止噪声实测 0.7–1.4


def fight(key: str = "a", max_hits: int = 6, wait: float = 1.5) -> dict:
    """对身旁的怪按技能键，每按一次比较追踪面板第 3 行的计数区。

    计数区变了就停并存前后对照图（变成了几要人看）；生命掉到 75% 以下也停；
    按满 max_hits 计数都没变同样停。log 记每次的 (计数区差异, 生命比例)。
    """
    prev = ui.capture()
    hit = ui.tracker_hit(prev)
    if hit is None:
        return {"step": "fight", "stop": "no_tracker", "shot": str(save("fight", "after", prev, scale=0.5))}
    box = ui.count_box(hit)
    log, stop = [], "max_hits"
    save("fight", "count_before", prev, ui.TRACKER)
    for i in range(1, max_hits + 1):
        hold(key, 0.05)
        time.sleep(wait)
        cur = settle(box=box, wait=0.2, stable=2, timeout=3.0)
        d, hp = vision.diff(ui.crop(prev, box), ui.crop(cur, box)), ui.hp_ratio(cur)
        log.append([round(d, 1), hp])
        prev = cur
        if d >= COUNT_CHANGE:
            stop = "count_changed"
            break
        if hp < 0.75:
            stop = "hp_drop"
            break
    save("fight", "count_after", prev, ui.TRACKER)
    if stop == "count_changed":  # 打死一只后按 C 拾取掉落；按三下，没东西可捡时无副作用
        for _ in range(3):
            hold("c", 0.05)
            time.sleep(0.6)
        prev = settle(wait=0.2, stable=2, timeout=3.0)
    return {"step": "fight", "key": key, "stop": stop, "log": log, "hp": ui.hp_ratio(prev),
            "tracker": ui.tracker_visible(prev), "dialog": ui.dialog(prev) is not None,
            "shot": str(save("fight", "after", prev, scale=0.5))}


def looping(keys) -> bool:
    """最近三步完全相同，或最近两步与之前两步相同（动作、停因、追踪面板前后可见性都一样）：在空转。"""
    same3 = len(keys) >= 3 and keys[-3:] == [keys[-1]] * 3
    return same3 or len(keys) >= 4 and keys[-2:] == keys[-4:-2]


def run(max_steps: int = 8, budget: float = 240.0, prefer: str = "auto") -> dict:
    """按画面状态自动选动作推进主线，遇到需要人看的变化就停。

    prefer="npc" 时忽略计数目标，一律去找目标 NPC（计数已满、要回去交付时用）。

    每一步：截一帧 → 有「确定」按钮就 confirm；「演示讲解」面板开着就 page_through；对话框开着就按菜单内容
    选 pick（带图标）或 pick_row（只有高亮文字行），都没有就 talk；追踪面板第 3 行有计数目标就寻路到怪并
    fight（每打死一只按 C 拾取），否则寻路到目标 NPC；到达之后改按 G；都没有就对身边的 NPC 按 G。
    停下的时机：追踪面板出现或消失（接了新任务 / 任务完成，面板文字变了什么要看存下的 tracker 图）、
    动作没有达到预期、动作在空转、用完步数或时间。
    """
    log, t0, just_arrived, keys = [], time.time(), False, []
    stop = "max_steps"
    for i in range(1, max_steps + 1):
        if time.time() - t0 > budget:
            stop = "budget"
            break
        img = ui.capture()
        before = ui.tracker_visible(img)
        if ui.buttons(img):
            act, res, bad = "confirm", confirm(), lambda r: r.get("stop") == "no_button"
        elif ui.tutorial(img):
            act, res, bad = "page_through", page_through(), lambda r: r.get("stop") in ("no_tutorial", "closed", "no_next")
        elif (hit := ui.dialog(img)):
            if ui.menu_items(img, "excl", hit):
                act, res, bad = "pick_excl", pick("excl"), lambda r: r.get("stop") == "no_item"
            elif ui.menu_items(img, "quest", hit):
                act, res, bad = "pick_quest", pick("quest"), lambda r: r.get("stop") == "no_item"
            elif ui.highlight_row(img, hit):
                act, res, bad = "pick_row", pick_row(), lambda r: r.get("stop") is not None
            else:
                act, res, bad = "talk", talk(), lambda r: r.get("stop") in ("stale", "no_dialog", "scene_jump")
        elif before and prefer != "npc" and ui.count_objective(img, ui.tracker_hit(img)):  # 第 3 行有计数目标：去打怪
            if just_arrived:
                act, res, bad = "fight", fight(), lambda r: r.get("stop") != "count_changed"
            else:
                act, res, bad = "goto_monster", goto("monster"), lambda r: r.get("stop") in ("no_tracker", "timeout")
                just_arrived = res.get("stop") in ("arrived", "no_move")
        elif before:
            if just_arrived:
                act, res, bad = "g", g(), lambda r: not r["dialog"]
            else:  # 点了追踪目标却没动：角色已在目标旁（或链接点失效），接着按 G 就能分辨
                act, res, bad = "goto", goto(), lambda r: r.get("stop") in ("no_tracker", "timeout")
                just_arrived = res.get("stop") in ("arrived", "no_move")
        else:
            act, res, bad = "g", g(), lambda r: not r["dialog"]
        cur = ui.capture()
        after = ui.tracker_visible(cur)
        tracker_shot = str(save(f"run{i}_{act}", "tracker", cur, ui.TRACKER)) if after else None
        log.append({"n": i, "act": act, "stop": res.get("stop", "ok"), "diff": res.get("diff"),
                    "tracker": [before, after], "shot": res["shot"], "tracker_shot": tracker_shot})
        # fight 每次都以 count_changed 结束，要把计数区指纹算进比较，不然连续打死两只会被当成空转
        extra = ui.sig(ui.crop(cur, ui.count_box(ui.tracker_hit(cur)))) if act == "fight" and after else None
        keys.append((act, res.get("stop", "ok"), before, after, extra))
        if bad(res):
            stop = f"{act}:{res.get('stop', 'no_effect')}"
        elif before != after:
            stop = "accepted" if after else "tracker_gone"
        elif looping(keys):
            stop = "loop"
        if stop != "max_steps":
            break
    return {"step": "run", "stop": stop, "steps": len(log), "secs": round(time.time() - t0, 1), "log": log}
