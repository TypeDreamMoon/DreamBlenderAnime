---
name: dream-blender-anime-planning
description: 为 Blender 角色建立或续写 CHARACTER.md。跨会话、多套衣装和旧反馈回归时记录基准、阶段、交付和下一步。
---

# 一名角色共用一份可接续的计划

先按[开工选择](../dream-blender-anime-character/references/origin.md)记录主设、补图方式、答复范围和面部起点，分开记录补图贴合度与原设辨识。新工程不自动排除母版副本。

首次制作完整游戏人形时，先看[游戏角色阶段](../dream-blender-anime-character/references/production.md)。计划写给接手者，stages.json 留下证据路径。由助手填写，避免让用户重复描述。没有查全项目标准时写“待核”，不要直接定为自建骨架或只做出镜片段。

先读当前记录。新角色进入制作时用 [workflow.py](../dream-blender-anime-character/tools/workflow.py) 的 plan 命令初始化。已有其它格式可原地增补或链接，保留作者记录。只读评审不落盘。

```text
python workflow.py plan --file Hero/CHARACTER.md --name Hero --outfit School
python workflow.py log --file Hero/CHARACTER.md --outfit School --stage 版型 --status 返修 --evidence "正面肩线偏高，见 review/front.png" --next "收袖山后重查腕口"
```

- 共用区记设计来源和优先级、身高或世界单位、冻结版本、姿态、机位、色板和整体审美约定。衣装有独立进度，切换时复用共用区。事先不知道的项目写待定。
- 启动时找该衣装最新记录，核实引用的文件和实际资产存在。续做前确认锁定项与最新用户意见一致。收尾时更新摘要，留相对链接、制作范围、已验与未验、下次从哪里继续。
- 收到新反馈，按用户表达 → 受影响视角 → 可观察的验收条件 → 修后复测写入同一文件。未确认的推断单列。以最新意见解释过去的标注。不要将一次个例自动当作其他角色的通用规则。
- 只有实际证据支持才能写通过。技术检查、主观造型及用户是否认可分开记。每次关键阶段结束记录下一步，避免为每次尝试另开版本目录。
