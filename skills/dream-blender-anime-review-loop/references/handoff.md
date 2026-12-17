# 双会话交接与回执

## 启动

用户明确要求两个会话协作、工具允许时，由当前会话承担一个角色，复用一个独立审查会话。已有审查会话时读回它的实际结论，勿让双方相互新建会话。优先用能发任务并等到最终回复的宿主通道。双方约定一次只审一版，审查期间候选只读。使用新上下文时把主设与冻结项重新带上，避免把制作过程中的结论当成证据。

**制作方交接词**

> 请独立审查本次候选。目标与禁止改动项见约定文件，编号和证据见本轮回执。先打开原设和实拍，按正常观看距离看整体，再看特写与独立角度。动态请检查进入、极值、回落。涉及关节时，指出哪个骨点应当撑出轮廓、周围哪里应当让位，并单列辅助骨的实测依据或未验原因。先记录偏差，再读修改说明和旧问题清单。保留已通过的部分，按编号返还问题与复测办法。需要时给出一张现实结构补图或补图要求，标明推断。只读工程，不改资产，不再派人。请在本会话回传本轮 JSON，明确是否同意通过。

**返修单示例**

> H02，P1，高抬腿的侧视与后视。侧面折根收成一个钩，背面臀下缘跟随大腿上卷。保留大腿前侧承托和其他衣装。下一版让下腹受力分散，固定骨盆看臀下缘。复查平抬、高抬、回落及未用于修形的快跑镜头。

需要新参考时在约定许可内明确谁来生成和保存。审查者可以先只给拍摄要求，由制作会话补图后回交。补图和候选渲染分目录。复审时沿用问题 ID 和原验收条件。若审查者仅回了“收到”，继续等待真实结论，避免反复转发。通道失联先取回最后一份有效报告，恢复不了就标为待独立复审。

## 本地记录

可在角色目录沿用现有计划记录。多轮或跨会话推荐使用随附的 [loop.py](../scripts/loop.py)，Python 3.10+，无第三方依赖。下例从代码仓库运行，单独使用时把 `python dream.py review-loop` 换成 `python <技能目录>/scripts/loop.py`。示例文件名替换为本次真实文件。路径相对运行命令的目录，回执中的路径相对记录目录。

1. 协调者写简短约定文件，列出目标、来源优先级、冻结项、姿态与镜头、独立检查项、预算和允许的补图范围。以新目录保存状态，每阶段一份。首次建模没有旧工程时只传主设，后续可重复 `--reference` 冻结多个输入。
2. 制作方提交可编辑工程和实际证据。overall 为整体，detail 为同机位前后或原设对比，holdout 必须另取角度。rig 追加 `--motion`，包括正常动作和问题区连续片段。不同轮次的文件单独存放。三张图要各自提供新信息，不能拿原设充当实拍。用 `status 记录目录 --blind` 先交约定、票号和证据路径，附上记录目录供解析相对路径。它隐去改动说明和旧分数，图内的注释和文件名仍要由制作方避免暗示。待独立观察后用普通 status 取回 change 和旧清单复查。
3. 审查方返回 JSON，由协调者照录或审查方亲自运行 decide，任选一个写入者。用真实的会话标识作为 maker 和 reviewer，示例简称为 build 与 art。脚本校验标识和文件指纹，无法认证身份或证明看过视频。任何时候只让一个会话写入记录。

```text
python dream.py review-loop init checks/coat --mode model --maker build --reviewer art --brief plan.md --reference design.png --target 90 --floor 8 --rounds 4
python dream.py review-loop submit checks/coat --by build --asset r1/edit.blend --overall r1/full.png --detail r1/side.png --holdout r1/back45.png --change "修正肩袖转折，保留原有衣长"
python dream.py review-loop status checks/coat --blind
python dream.py review-loop status checks/coat
python dream.py review-loop decide checks/coat --by art --report r1/review.json
```

绑定阶段使用独立目录与 `--mode rig`，在 submit 增加 `--motion r1/raise.mp4`。脚本记录文件 SHA-256、评分条件、送审序号和报告，输出 phase。命令执行成功只代表记录成功。

## 审查者回复

以下是演示数据。填入 submit 返回的 pending.ticket。旧问题通过后放入 resolved，值为复测证据，仍不通过的保留在 issues。reason 对应本轮图名、动作与帧段，说明评分依据。keep 写下一轮应保住的优点。每项分数 0–10，无明显问题时 issues 可空。

```json
{
  "ticket": "本轮完整票号",
  "verdict": "revise",
  "scores": {"overall": 9, "structure": 8, "detail": 8, "generalization": 7, "technical": 9},
  "checks": {"viewed": true, "matched": true, "frozen": true, "holdout": true, "reopened": true},
  "reason": "full 的肩线已接近主设。back45 可见门襟离面，侧后方得分受限。复开记录与候选相符。",
  "keep": "肩线、衣长、扣距",
  "issues": [
    {"id":"C01","priority":"P1","where":"back45，第二扣下方","observed":"门襟边缘透出背景","target":"贴合衣身并保留厚度","retest":"同机位侧视及另一侧低角度"}
  ],
  "resolved": {}
}
```

- checks 依次是实际看片、对照条件一致、冻结项无回退、留出视角已复测、候选已复开并核对。必要证据看不到时用 evidence，scores 设为 null，相关检查填 false，列出 P0 或 P1 缺口。只补证据可以引用未改动的同一工程。
- 修后按新 ticket 重新打分。原问题已解决时例如 `"resolved":{"C01":"侧视和反侧低机位均不透底，衣长未变"}`。未通过的 P0/P1 必须继续列出。认可用 approve，也要达到约定阈值。P2 可注明风险随通过版交付。
- make 轮到制作方，review 等待审查方，pass 结束本阶段，stop 保留未通过状态。两轮总分均未超过上轮且没有关闭旧阻塞项时停，或达到送审次数上限时停。best 只指有完整证据、无 P0 的工作候选，可能仍需修。已拒绝的候选不得作为通过版宣传。阈值或目标改变时新建记录。发现旧票、输入被改或证据缺失时核对原件，恢复匹配的快照或另起记录。
