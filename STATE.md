# 当前断点 · Day 0 · 首轮实验第 1 步受阻（观察）

更新时间 2026-12-15 00:43（UTC+8）。尚未取得任何游戏画面，没有已验证的角色进度，没有脚本。向游戏发送输入 0 次，没有已发出但待确认的动作。

**当前目标**　取得主客户端 `QQSG.exe` 的新画面（PHASE1 首轮实验第 1 步）。

## 最近确认的进展（均为实测）

- 项目根目录 `E:\E_workspace\game_earn\QQSG-GLM54`，本地 Git 基线 `5e70d8f`（任务包原件，未修改）。
- ZCode 能枚举应用与窗口。00:38 前后：`liveupdate.exe`（PID 4716，窗口「QQ三国自动更新程序」，在前台）与 `TenioDL.exe` 正在更新游戏，主客户端未运行（用户亦确认）。
- 抓取管线对非提升进程正常：对 ZCode 自身窗口做 AX+截图成功，289 个元素，2560×1600 窗口输出 1280×800 图像。
- `QQSG.exe` 内嵌清单为 `requestedExecutionLevel="requireAdministrator"`，主客户端必然以管理员权限运行。

## 最后一次尝试（未生效）

对启动器 PID 4716 调用 `getAXStateAndScreenshot` 与 `getAXState`，均报 `capture_app: the target process (pid 4716) runs elevated, so Windows UIPI blocks UI Automation from this non-elevated ZCode`。`list_windows` 不受影响。未尝试任何绕过手段。

## 证据位置

错误原文、窗口枚举结果、对照实验与离线自检见 `REVIEW.md`；完整会话记录留在本机 ZCode。未保存原始截图。

## 待解决

1. 非提升的 ZCode 抓不到提升权限的进程。解法二选一：以管理员身份重启 ZCode；或人工协助模式（用户截图存入 `local/`）。
2. 客户端受 ACE 反外挂保护（`AntiCheatExpert/` 含 InGame、SGuard，另有 `TP3Helper.exe`、`ACE-Helper.exe`、`KeyCrypt.sys`）。合成输入是否被允许、是否会被判违规，需用户与外部团队确认授权范围，确认前不做第 2 步。
3. 登录、实名、验证码、选区、角色创建由用户完成。

## 下一步与预期信号

前提：用户告知更新完成、主客户端已启动；若走自主路线，ZCode 需已以管理员身份运行。

1. 新会话先读 AGENTS.md、SKILL.md 和本文件，不重复初始化。`listApps` 找到 `QQSG.exe`，对它截图一次。**成功信号**：拿到时间新于观察时刻、含登录界面或游戏画面的截图。**失败信号**：报错原文含 `runs elevated`，说明权限未生效，回到待解决 1。
2. 能看到画面后，先说出要观察哪个变化，再在已确认的授权范围内做一次可逆交互（PHASE1 第 2 步）。

## 有效经验

- 报错原文含 `runs elevated` 即为目标进程提升权限：此时非提升 ZCode 只能 `list_windows`，取不到 AX 树和截图。对任一非提升进程抓取成功即可确认管线本身正常。

---

维护约定：完成小目标、切换脚本、遇到阻塞或准备结束时更新本文件，并记最近更新时间和时区。可能重复生效的动作，尝试前先记意图，确认结果后再清除待确认标记。没有变化的内容不反复追加。新会话从核对当前画面开始。
