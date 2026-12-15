---
name: dream-blender-anime-weights
description: 检查 Blender 游戏角色的蒙皮漏权、权重总和、骨影响超限和锁定冲突，在授权副本中归一化，验收换装和遮罩区域的权重。
---

# 从控制网到求值网格核对蒙皮

1. 按[骨架](../dream-blender-anime-rig/SKILL.md)核对当前姿态、父逆、旧修改器和节点内引用。先在完整控制网分区，保留被遮罩的脚趾、内层和接缝。区分刚性骨父级、变形骨组、造型组和遮罩。先定目标引擎的骨影响上限。
2. 先跑 weights。以原始顶点号定位异常，分别看左右指缝、内袖、膝间和鞋帮。对照 evaluated 中节点增点与细分混权。若原网正常而求值超限，在实际导出网格核对，避免无依据地裁掉原网权重。
3. 仅在获准改蒙皮时对明确的网格使用 --normalize。保留锁组，优先保留较大影响，检查 reopened.json 中仍未解决的点。漏权需按邻域、语义和接缝手工处理。不可仅凭空间最近把另一根手指或对侧衣物绑过来。
4. 按[动作](../dream-blender-anime-animation/SKILL.md)复测伸屈、扭转与回落。共边要看法线和位置，衣发分开检查纯 FK 和叠加摆动。交付副本及失败顶点、帧与限制。

命令与结果字段见[动态工具手册](../dream-blender-anime-character/references/motion.md)，使用相邻的[共用入口](../dream-blender-anime-character/tools/dream.py)。
