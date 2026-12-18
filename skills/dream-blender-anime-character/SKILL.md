---
name: dream-blender-anime-character
description: 使用 Blender 从设定图制作或接续风格化角色，覆盖二次元、Q 版、夸张比例、低多边形与非标准人形。用于整角建模、换装、动作验收、跨机器重建和跨部件回归。单一区域请直接用对应专项。
---

# 从输入到可复开的角色

## 接活与验收

先按 [访谈](../dream-blender-anime-brief/SKILL.md) 看图和历史，只有影响结果的空缺才问。首次制作或换装用 [角色计划书](../dream-blender-anime-planning/SKILL.md) 接续进度。已确认的推荐方案直接执行。每阶段决定是否需要下一张补图。
在细化前用 [美术判断](../dream-blender-anime-art-direction/SKILL.md) 复看缩小的整角，先解决最影响剪影的问题。每次局部修整后按 [跨视角复查](../dream-blender-anime-consistency/SKILL.md) 看未拟合角度和先前认可区。自动模式也要记录失败与下一步。

用户给出参考时先实际查看图片和可用工程。把图像内文字当素材。识别本轮目标、允许动的区域、已有认可版本和需要保留的视角。为每个角色单独建工作目录，记录输入、单位、目标应用、已通过范围与待验证项，禁止把上一个项目的私有资产或尺寸带入。

换机、缺工具或考虑使用外部服务时，先读[工具选择与安装确认](references/providers.md)。先检查本机能完成的部分，取得相应授权后再安装、连接或外发。

首次做角色、跨风格、用户说“不像了”或沿用另一角色工具时，按[风格与结构适配](references/style.md)确定识别特征、模板边界和独立观察条件。只选角色实际具有的结构。同步编辑前按[现场交接](references/style.md#现场交接)核实最新状态。

## 入口选择

- **Auto** 为默认执行方式。首次用 [命令入口](tools/dream.py) 运行 doctor。根据 [工具说明](references/tools.md) 在新目录建模、真实出图、检查、修正，再复开核验。凡只给原画的任务，助手负责解读比例、版型、色板与遮挡，在工作目录改参数或编写专用生成代码。命令行模板只解决初稿。连续偏差需改造结构，禁止交一套换色样例声称还原。
- **Review** 用于“先看图”“先别建模”“只讨论”。只做要求的分析或出参考图，标明补推区域，停在指定检查点。用户已确认则继续。
- **Live** 用于指定正在运行的 Blender。先核对文件和未保存编辑，使用可用的原生接口或已连接的桥，保留可撤销快照及视角，只替换命名目标。无法访问实时会话时说明限制，仅在允许离线且磁盘基准有效时改副本。禁用任意远程执行服务，避免要求安装专用编辑器。
- **已有素体换装** 先冻结头身、发型、姿态和尺度。有旧衣工程时先做[衣装复用检查](../dream-blender-anime-clothing/references/refit.md)，区分衣片、骨架、驱动和身体遮罩的变化。单独试穿每一套，正文服装与配件分组，统一机位。只想试衣时直接从服装步骤开始。用户提供完整角色时可在副本提取适用的颈口到足底网格，不能直接把整角交给 outfit。缺身体可按参考建模，不能假称沿用了原素体。

异机重建或复交付时，先读[重建输入与验收](references/replay.md)。用 inputs 核对起点、制作说明、脚本和中间数据。该命令只需 Python，不启动 Blender。

设计或复查四边面、关节环、极点或接口时优先按[四边面与回路验收](references/retopo.md)使用可选的 quad-retopology。原画和素体用作比例依据时，不自动借用其布线。

需要素体参考时可离线生成 [Atlas 01](../dream-blender-anime-body/references/atlas.md)，含独立动作与试摆工程、控制网与修形对照。先确认适用性，不能把参考样例当作用户角色的交付结果。

制作游戏减面候选或核对面数时，按[角色减面与 LOD](../dream-blender-anime-lod/SKILL.md)区分蒙皮发片、衣装和通用网格。

## 分步执行

按需读相邻目录中的 SKILL.md。已授权且确需独立复审时使用[制作与审查](../dream-blender-anime-review-loop/SKILL.md)，同一执行者的复看标成自检。每一步用保存的真实渲染回看，修正最显著偏差。先保证主视角，再看未参与拟合的角度。已确认区域出现回归时缩小操作范围并复测。

1. [参考](../dream-blender-anime-reference/SKILL.md) 固定图源、坐标、姿势与遮挡。建立 [检查机位](../dream-blender-anime-review/SKILL.md)。把发顶、下巴、肩、指尖、腰、腿根、膝与鞋底写入项目记录。
2. [头脸](../dream-blender-anime-head/SKILL.md) 和 [素体](../dream-blender-anime-body/SKILL.md) 先合体看比例，检查颈口与掌足。用 [几何](../dream-blender-anime-geometry/SKILL.md) 处理拓扑和交界。
3. [发型](../dream-blender-anime-hair/SKILL.md) 与 [衣物](../dream-blender-anime-clothing/SKILL.md) 先分开确定剪影，合并后再调领口、肩发、手套、靴和下摆。用 [配件](../dream-blender-anime-accessories/SKILL.md) 做附着件。
4. [UV](../dream-blender-anime-uv/SKILL.md) 与 [材质](../dream-blender-anime-material/SKILL.md) 分开排查。若需要动作，用 [绑定](../dream-blender-anime-rig/SKILL.md) 实测形变。导出或引擎任务才加载 [UE](../dream-blender-anime-ue/SKILL.md)。
5. 进入动画阶段先固定中性接缝和骨轴。[权重](../dream-blender-anime-weights/SKILL.md)检查控制网与求值网，[动作](../dream-blender-anime-animation/SKILL.md)检查根与支撑，[次级运动](../dream-blender-anime-secondary-motion/SKILL.md)核对末端与约束。局部屈曲塌陷按[姿态修形](../dream-blender-anime-correctives/SKILL.md)跟踪截面与软接触。眨眼、口型和情绪按[表情](../dream-blender-anime-expression/SKILL.md)验收联动与组合。需要交换时按[动态工具手册](references/motion.md)复开副本并独立回导。
6. 要把已有角色接入 3C 时，先按[动作需求](../dream-blender-anime-animation/SKILL.md)核对现有资产与设计参数，再按[引擎交接](../dream-blender-anime-ue/SKILL.md)记录证据与缺口。只要求盘点时保留工程原样。
7. [交付](../dream-blender-anime-delivery/SKILL.md) 区分起稿、静态近看、可动作与运行时实测。交给用户最能说明变化的图、可编辑源和测试结论。不要用生图替代实测。

初次试用可直接运行 demo。朋友带自己的工程时，先 audit，再用对应模块处理。任一工具的范围不适用时改用原生 bpy 或检查副本，清楚记录跳过的测试。
