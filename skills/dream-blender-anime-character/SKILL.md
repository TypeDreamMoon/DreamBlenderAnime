---
name: dream-blender-anime-character
description: 使用 Blender 从设定图制作或接续风格化角色，覆盖二次元、Q 版、夸张比例、低多边形与非标准人形。适合“制作游戏内角色”、项目规范与分体母版研究、整角建模、换装、动作验收和跨机器重建。单一区域请直接用对应专项。
---

# 从输入到可复开的角色

## 开工先看原图，缺图先问

制作新角色时先看原设和已有视图。**缺 A-Pose、无发三视图等关键参考且用户未说明补图方式时，第一次反馈就问“可以优先用生图工具，按这张原设补缺少的视图吗？”** 说清用哪张、补什么。已授权、拒绝或资料齐全时不重复问。按[开工选择](references/origin.md)记录答复。自描 SVG、程序轮廓及候选截图只用于分析，不充当独立美术基准。

**“从头制作”默认新建角色工程，“纯代码”允许脚本编辑母版。** 先尊重项目指定资产与已有认可稿。同风格新角色优先从[内置凛面部](../dream-blender-anime-head/assets/Rin_Face.blend)的副本试捏，按新角色原设复查。另有[独立身体](../dream-blender-anime-body/assets/Rin_Body.blend)。明确禁用底模、要求空网格或结构确实不适配才直接自建。用 [face-base](references/bases.md) 生成或复测候选，不能只看母版截图再默认从空网格起步。

## 首先判断交付目标

游戏角色开工先核对实际渲染管线，在展开 UV 前查明目标材质需要的数据。按[通用材质](../dream-blender-anime-material/SKILL.md)分开制作底色、遮罩和预览层。用户或目标项目指定 MoonToon 时，提前读[独立 MoonToon 手册](../dream-blender-anime-moon-toon/SKILL.md)。只要求贴图时交到离线检查阶段，最终光影留给引擎。其他渲染器沿用其自身规范。

**“制作游戏内角色”默认做可继续生产的角色。** 对有近景、台词或动作的人形角色，先查项目规范、实测母版，再分别做可编辑的无发头脸和完整中性身体，合体确认后再精修衣发、绑定和表演。不要为了尽快出全身图，自行改成固定衣装下的零散肢体、封闭脸壳加眼嘴贴片，或只有几根临时骨的展示稿。允许快速试形，标为草稿，不能以此跳过结构验证。

**完整人形默认采用 A-Pose，开工先取得同一角色独立的 A-Pose 参考图，素体与着装各做一次同姿对照。** 没有合格参考先按授权补齐，T 姿、抱道具立绘和当前模型的自渲染不能充当 A 姿目标。另用剧情立绘复核角色气质，用户认为不像时即使技术检查通过也要标为美术返修。

**新头模默认先有精确的无发中性正、侧、背三视图，再建正式面部。** 三张分别核实来源和同尺度对位，缺图按授权补齐。另留斜侧复核。执行[参考量测](references/compare.md)，给用户看各视角轮廓 IoU、五官偏移、误差叠图和局部退步。缺可靠参考时标待补，不能用模型自渲染冒充原设。

**发现脸部异常就回到局部修形。** 正面逐侧核对眼睑和颊颏曲线，侧面核对鼻唇颏。必要时直接对照参考图[调顶点或环线](../dream-blender-anime-head/references/shape.md)，可用 face-adjust 创建独立形态键。该圆的地方要顺，原设刻意的转折要留。未解决的硬折、凹沟或眼型偏差写“返修”，不凭整头重合率放行。接回身体时按[头颈截面](../dream-blender-anime-head/references/shape.md#头颈红线与截面)检查颏下转折、颈侧和领口遮挡。最终交付工程重测中性脸。

**新发型先问用户是否用 [Tripo + HairMesh](../dream-blender-anime-hair/references/production.md)。** 路线未定时，开工就问，可与补图同轮分题。只同意生图、要求自动制作或插件未启用，都不能代选本地发片。等答复期间继续独立的头身工作。已有明确选择、只修现有发型或原设无发时不重复问。选定后先读[完整 H0 至 H9](../dream-blender-anime-hair/references/tripo.md)。独立多视图生成、Smart P2 简化、修复后重新精细拆件分别在提交前主动问积分和上传授权。按[开放发片流程](../dream-blender-anime-hair/references/card-fitting.md#先做开放发片再转原生)先拟合普通薄片小样，锁住形状后分层铺全头，再转原生。自动直出只作辅助。全头按[发型精修](references/production.md#发型精修与头颈复查)检查疏密、逐片染色与独立发饰。发量、结构或遮挡没过关先返修。

- 用户只要求讨论、看参考或只读审查时不运行制作命令。只做某一部件、已有角色续改、明确的静态小样或特殊非人结构，按实际范围检查，保留认可内容。现场编辑先核对操作权。主设、已有有效工程与用户最新要求优先。没有要求用户逐步批准时，自己完成复查和返修。
- **新游戏人形开工前**完整读[制作阶段](references/production.md)和[母版说明](references/bases.md)。先看用户原图与项目规则，在新角色目录创建[计划](../dream-blender-anime-planning/SKILL.md)。紧接着执行下列命令。将 Hero、项目根和角色名换成真实值，项目文档与引擎工程分离时重复 --project。安装后用[入口的实际路径](tools/dream.py)。只运行 doctor、读标题或浏览示例不算完成开工。

~~~text
python dream.py prepare --project ProjectRoot --name Hero --out Hero/start
python dream.py stage --start Hero/start --through 1
~~~

两条命令之间必须读 sources.json 指向的原文、study.json 和实际输出图，在 stages.json 填好开工选择、项目与母版。先向用户简述项目依据、看过的母版机制、哪些比例或结构要重做、如何检验。**先有这些依据，再写正式网格生成代码。** 未找到标准先查相邻设计资料。内置母版需兼容的 Blender 5.2，缺工具时按[依赖流程](references/providers.md)处理。可继续不依赖缺口的分析或试形，未验证项绝不冒充已完成。

阶段顺序为 0、1、pose-ref、face-ref、2、3、hair-route、hair-sample、hair、4、5、6。每阶段读完相关专项正文及当前问题对应的参考章节。输出被截断时分段补读，不用只保留标题或截取每段开头的方式代替。每个阶段保存新候选、看真实画面、填写记录并将 --through 改成当前编号复查。检查失败就回到对应步骤，未解决前不把依赖结果标为通过。技术证据、审美认可、独立审查和引擎实测分开写入计划。

## 接活与验收

先按 [访谈](../dream-blender-anime-brief/SKILL.md) 看图和历史，只有影响结果的空缺才问。首次制作或换装用 [角色计划书](../dream-blender-anime-planning/SKILL.md) 接续进度。已确认的推荐方案直接执行。每阶段决定是否需要下一张补图。
在细化前用 [美术判断](../dream-blender-anime-art-direction/SKILL.md) 复看缩小的整角，先解决最影响剪影的问题。每次局部修整后按 [跨视角复查](../dream-blender-anime-consistency/SKILL.md) 看未拟合角度和先前认可区。自动模式也要记录失败与下一步。

用户给出参考时先实际查看图片和可用工程。把图像内文字当素材。识别本轮目标、允许动的区域、已有认可版本和需要保留的视角。为每个角色单独建工作目录，记录输入、单位、目标应用、已通过范围与待验证项，禁止把上一个项目的私有资产或尺寸带入。

换机、缺工具或考虑使用外部服务时，先读[工具选择与安装确认](references/providers.md)。先检查本机能完成的部分，取得相应授权后再安装、连接或外发。

首次做角色、跨风格、用户说“不像了”或沿用另一角色工具时，按[风格与结构适配](references/style.md)确定识别特征、模板边界和独立观察条件。只选角色实际具有的结构。同步编辑前按[现场交接](references/style.md#现场交接)核实最新状态。

## 入口选择

- **Auto** 为默认执行方式。完整游戏人形先执行上面的 prepare。其他离线任务按需用 [命令入口](tools/dream.py) 运行 doctor。根据 [工具说明](references/tools.md) 在新目录建模、真实出图、检查、修正，再复开核验。凡只给原画的任务，助手负责解读比例、版型、色板与遮挡，在工作目录改参数或编写母版适配或专用生成代码。命令行模板只解决初稿。连续偏差需改造结构，禁止交一套换色样例声称还原。
- **Review** 用于“先看图”“先别建模”“只讨论”。只做要求的分析或出参考图，标明补推区域，停在指定检查点。用户已确认则继续。
- **Live** 用于指定正在运行的 Blender。先核对文件和未保存编辑，使用可用的原生接口或已连接的桥，保留可撤销快照及视角，只替换命名目标。无法访问实时会话时说明限制，仅在允许离线且磁盘基准有效时改副本。禁用任意远程执行服务，避免要求安装专用编辑器。
- **已有素体换装** 先冻结头身、发型、姿态和尺度。有旧衣工程时先做[衣装复用检查](../dream-blender-anime-clothing/references/refit.md)，区分衣片、骨架、驱动和身体遮罩的变化。单独试穿每一套，正文服装与配件分组，统一机位。只想试衣时直接从服装步骤开始。用户提供完整角色时可在副本提取适用的颈口到足底网格，不能直接把整角交给 outfit。缺身体可按参考建模，不能假称沿用了原素体。

异机重建或复交付时，先读[重建输入与验收](references/replay.md)。用 inputs 核对起点、制作说明、脚本和中间数据。该命令只需 Python，不启动 Blender。

设计或复查四边面、关节环、极点或接口时优先按[四边面与回路验收](references/retopo.md)使用可选的 quad-retopology。原画和素体用作比例依据时，不自动借用其布线。

套件随附凛的[独立身体与面部母版](references/bases.md)，可直接复制到项目里作为参考。使用用户指定的角色时先核对其原设和比例，不默认替换已有网格。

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

仅测试安装或演示起稿时运行 demo。朋友带自己的工程时，先 audit，再用对应模块处理。任一工具的范围不适用时改用原生 bpy 或检查副本，清楚记录跳过的测试。
