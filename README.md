# Dream Blender Anime

把角色制作拆成 26 个可组合的 Skill，共用一套本地 Blender 工具。拿到角色图跑全流程，用 `$dream-blender-anime-character`。已有素体只换衣服，用 `$dream-blender-anime-clothing`。

**一键能到哪一步**　脚本能生成可编辑的参数化静态初稿，保存后重新打开，输出四视图与检查报告。指定原画的比例解读、版型细化、穿插修正由助手使用 Skill 在项目副本里完成。脚本没有图像识别模型。成品还需要审美复核、UV 整理、绑定和动作测试。

## 第一次制作游戏角色

缺少关键视图且用户还没有选择时，助手会先问是否优先用原设生图补齐。已有图够用就直接使用。自描轮廓仅供分析，补图的像素重合率与角色原设的美术评价分开。见[补图与起点选择](skills/dream-blender-anime-character/references/origin.md)。

“从头制作”允许在新工程里使用已授权的母版。同风格人形默认先试[凛的可编辑面部](skills/dream-blender-anime-character/references/bases.md)，再按目标原设重塑。项目已有专属模型时沿用。用户明确要求空网格、禁止复用或造型结构不兼容时另建。示例数值只演示命令。

~~~text
python dream.py face-base --out Hero/HeadTrial --set eye_height -0.2 --set face_width 0.15
python dream.py face-base --input Hero/HeadTrial/Face.blend --out Hero/qa/head-final
python dream.py face-adjust --input Hero/HeadTrial/Face.blend --plan Hero/cheek.json --out Hero/qa/cheek01
~~~

需要精修时，按[局部调点](skills/dream-blender-anime-head/references/shape.md)准备 cheek.json。助手对照画面选择控制点和保护区，face-adjust 在副本上加独立键并复开核对。正式人形需比较眼睑、颊颏及侧脸曲线，保留修改前后实拍，终版重新量测。工具不能根据一张图自动确定三维点位，也不能代替审美判断。

> $dream-blender-anime-character 用项目现有资料制作这个游戏角色。

完整游戏人形由助手先查项目约定、打开内置母版、实测控制器，写明可迁移的方法与需要重新设计的部分。先备齐同角色 A-Pose 与无发头部三视图，分别量测头脸、素体、发型与穿戴，再复核剧情镜头。助手负责保存证据与返修。已有角色、指定局部或仅评审时沿用原范围。

~~~text
python dream.py prepare --project ProjectRoot --name Hero --out Hero/start
python dream.py stage --start Hero/start --through 1
~~~

两条命令之间要阅读项目原文与实拍，并填写 stages.json 的开工选择、项目与母版。设计资料和游戏工程可以分别传 --project。详见[制作阶段与专项验收](skills/dream-blender-anime-character/references/production.md)。prepare 会查找 Blender 5.2 或更新版本。没有兼容版本时保留规范候选，不能把缺失的母版实测记为完成。doctor 和 demo 只验证基础环境与起稿能力。

## 面部和发型独立对照

完整人形默认先有独立的同角色 A-Pose 参考图，素体与着装分别同姿对照，关键镜头另验神态和持物。新头模默认先备齐中性无发正面、严格侧面和背面，斜侧独立复查。新发型未定路线时，助手会单独问是否使用 [Tripo 参考与 HairMesh 拟合](skills/dream-blender-anime-hair/references/production.md)，先小样再全头。完整人形请按[阶段说明](skills/dream-blender-anime-character/references/production.md)执行 pose-ref、face-ref、hair-route、hair-sample 和 hair，旧计划可用 python dream.py stage --supplement 查看新字段。

选择 [Tripo + HairMesh 完整流程](skills/dream-blender-anime-hair/references/tripo.md)时，先用独立发型多视图生成、等比试戴和 Smart P2 简化。本地修拓扑后用修复版重新精细拆件，整理发流，从真实截面试拟合并铺全头，再转原生和微调。助手在生成、简化、拆件以及其他可能扣点的操作前逐项确认。工具只做本地记录与检查，均不自动上传或扣点。单独发型用 stage --hair-only，截面工具见 [hair-sections](skills/dream-blender-anime-hair/references/card-fitting.md)。

H3 修复后用 [hair-preserve](skills/dream-blender-anime-hair/references/preserve.md) 比较实际的高模、简化版与修复版。打开本地交互热图检查六个机位和同一高度的外层截面。局部塌陷、凸起或发束丢失先返修，更新报告后再核对 H4 上传授权。

H5 分区完成后默认先按[开放发片流程](skills/dream-blender-anime-hair/references/card-fitting.md#先做开放发片再转原生)对照 H1 高模和 H5 截面，拟合主束、细梢和交叠小样。保留通过的控制网，分层铺全头后再转原生 HairMesh。分别复查高模保形、原生转换偏差和成品与原设的差异。

需要试验或对照时可用 [hair-fit 自动拟合](skills/dream-blender-anime-hair/references/fit.md) 或 [hair-fit --guides 主弧稿](skills/dream-blender-anime-hair/references/guides.md)。保留独立试稿，检查长弧连续性与细节密度。支持 --head 头模约束，hair-preserve 可加 --scalp 检查额外露肤。

[参考量测工具](skills/dream-blender-anime-character/references/compare.md)使用 Python 的 NumPy 与 Pillow，SciPy 可选。助手准备同机位原图、实拍、可见部件蒙版和地标，按视角给出轮廓重合率、边界误差、五官偏移和局部退步。在工具包根目录运行以下命令。

~~~text
python dream.py compare --profile Hero/body.json --model Hero/Body.blend --out Hero/qa/body01
python dream.py compare --profile Hero/look.json --model Hero/Look.blend --out Hero/qa/look01
python dream.py compare --profile Hero/face.json --model Hero/Face.blend --out Hero/qa/face01
python dream.py compare --profile Hero/hair.json --model Hero/Hair.blend --out Hero/qa/hair01
~~~

## 先确定目标渲染管线

- 开工先查实际渲染器、引擎分支和目标材质，再分配 UV、顶点色与方向数据。prepare 只读取项目声明。通用[材质](skills/dream-blender-anime-material/SKILL.md)分开固有色、独立控制遮罩和预览光影。以引擎为目标时，Blender 样片用于美术对照，最终光影在目标管线验收。
- 使用 UE_Moon 与 MoonToon 的角色可单独调用 [dream-blender-anime-moon-toon](skills/dream-blender-anime-moon-toon/SKILL.md)。例如“请用 $dream-blender-anime-moon-toon 只做贴图和遮罩，核对面部 SDF、发梢和高光的数据通道，暂不进引擎。”可单独复制这一整个 Skill 目录。其他角色无需 MoonToon，套件不附引擎、插件或项目资产。
- 专项里的 [check_maps.py](skills/dream-blender-anime-moon-toon/scripts/check_maps.py) 可用 --template 查看清单。离线 PNG 检查和 tests/moon_toon.py 使用现有 Pillow 环境。核对预览层、颜色空间、通道与文件后仍需单独验证真实导入和扫光。

## 换角色或换机器

主入口支持风格化人物。按[画风与结构](skills/dream-blender-anime-character/references/style.md)选检查方式。Q 版、低模、硬壳和非标准人形需要各自的比例与结构。内置 demo 和 outfit 只覆盖有限人形与服装模板，其他设计由助手在项目副本定制。新角色不能直接沿用旧角色的顶点号、骨长和驱动参数。

Tripo Studio MCP、HairMesh、VEd 和引擎按交付选用，包内含[操作与授权说明](skills/dream-blender-anime-character/references/providers.md)及[发片拟合方法](skills/dream-blender-anime-hair/references/card-fitting.md)。安装器只处理本套 Skill。需要安装、启用、登录、上传素材或消耗点数时分别核对授权。可选择本地方案，注明原生插件或云端步骤的缺口。

私有角色数据与通用工具分开迁移。先按[重建说明](skills/dream-blender-anime-character/references/replay.md)固定输入和制作步骤，用 python dream.py inputs check 核对已声明的文件，再重建和对照。清单核对无需 Blender，也不会执行项目脚本。

四边面专项可接入 [quad-retopology 检查入口](skills/dream-blender-anime-character/references/retopo.md)。运行 python dream.py retopo --check 只检查文件，缺少时助手会先问是否安装。外部 Skill 不随本包分发。

## 使用方式

把角色原图和希望保留的工程一起提供。助手先检查姿态、遮挡和参考冲突，按需集中问一次。可直接回复「按推荐来，标准精度，必要时补图，先做静态」。每名角色一份 CHARACTER.md，续作时带上这份记录。具体版型在项目里编写或复用，除随包提供的两份素体外，其他项目资产需要另行提供。要复现定制服装需另带角色工程和版型源码。

已装过旧版时，先运行 `python install.py --upgrade --check`，再运行 `python install.py --upgrade`。安装器只替换指纹匹配的原版，在技能目录旁备份。发现自行修改的版本会停止，保留自定义内容后手动合并。

## 发给朋友怎么用

解压后进入包含本文件的文件夹。在有 Python 3.10+ 和 Blender 4.5 的电脑上运行以下命令。Windows 原版 Blender 4.5.3 已实测。主流程使用 Python 标准库和 Blender 自带模块，无需安装额外插件或专用编辑器。

```text
python install.py --check
python install.py
python dream.py doctor
python dream.py demo --out output/first --overlaps
```

安装器将全部 Skill 放在 `$CODEX_HOME/skills`，未设置时使用 `~/.codex/skills`。可以用 `--dest` 直接指定技能目录。重复安装跳过相同内容，发现同名差异会停止。命令行独立使用可跳过安装。

找不到 Blender 时，给每条建模命令加 `--blender "Blender可执行文件的完整路径"`，或设置当前会话的 `BLENDER_BIN`。优先使用与输入文件版本相同或更新的 Blender。渲染需要可用的图形环境，纯数据检查用 `--views none`。每次指定新的输出目录，避免覆盖之前的结果。

安装后在新会话里附上自己的原图和工程，任选一句开始。

> $dream-blender-anime-character 按附件自动做一版可编辑的二次元角色。先看原图，锁定主要比例和配色，做完自己转四面检查并继续修，给我工程、实拍图和没通过的地方。

> $dream-blender-anime-clothing 用附件里已定的 A 姿素体和服装参考换装。保留头、身体、发型、骨架和原文件，单独做衣服。先确认大轮廓，再检查领口、肩袖、手腕、腰带、下摆和鞋底。修完复开验收。

> $dream-blender-anime-character 先只看参考。帮我按原图整理正侧背和缺少的斜视图，标明推断部位，先别改模型。

## 随包提供的分体素体

凛的[身体素体](skills/dream-blender-anime-body/assets/Rin_Body.blend)和[面部素体](skills/dream-blender-anime-head/assets/Rin_Face.blend)分别位于 body、head 技能的 assets 目录。复制到工作目录后直接打开，无需额外资源包。两份文件用 Blender 5.2.1 保存和验证。基础工具的 4.5 测试不涵盖打开新版素体。

两份文件保留骨架、蒙皮、UV、修形与表情控制，已移除所有图片贴图和动作片段。依赖透明贴图的眉睫等面片默认隐藏。查看[控制器、面片和颈口说明](skills/dream-blender-anime-character/references/bases.md)。修改请用副本，打包器和安装器会核对内置原件的 SHA-256。

## 角色减面与 LOD

用 [dream-blender-anime-lod](skills/dream-blender-anime-lod/SKILL.md) 梳理预算，区分发片重采样、服装修饰层调整和普通网格减线。[发片选排](skills/dream-blender-anime-lod/references/strips.md)可以对当前动作的多帧生成多档嵌套计划。网格重建、形变复核、引擎切档与性能验收各自记录。

## 制作与独立复审

> $dream-blender-anime-review-loop 请用两个会话做角色建模。主会话制作，另一个独立审查。保留原设和已定脸型，需要时补结构参考。按同机位对照返修到 90 分，最多四轮。

已有绑定时可把任务换成“复查屈膝，保留走跑”。制作方与审查方共用目标和证据，审查方独立判断。只有得到授权且宿主支持时才开独立会话。不能分工时保留待审状态。默认单项至少 8/10，审查者明确认可且主要问题已关闭，才能通过。详见[评分表](skills/dream-blender-anime-review-loop/references/rubric.md)和[交接方式](skills/dream-blender-anime-review-loop/references/handoff.md)。

可从仓库运行 `python dream.py review-loop --help`，也可独立使用技能内的记录脚本。脚本只管理版本证据和评审结论，不调用模型、不自动启动会话。套件自测包含 `python tests/review_loop.py`。

## 素体升级后继续用原来的衣服

已经有衣服的工程可以先检查复用条件。命令读取两个保存过的工程，写一份 JSON 报告，原工程保持不变。

```text
python dream.py wardrobe-check --input wardrobe.blend --body Body --target latest.blend --collection Jacket --out output/refit
```

把示例里的 Body 和 Jacket 换成源身体对象名和衣装集合名。多个集合可以重复传入。报告列出身体点面索引、衣件 UV 与权重、实际使用的骨链和驱动引用。按[换装预检与局部改线](skills/dream-blender-anime-clothing/references/refit.md)判断是否要重连或局部修整，合身程度仍须用真实动作验证。

## 跑步试衣与游戏交接

先按[动作试衣](skills/dream-blender-anime-clothing/references/motion.md)看肩、肘、腕和衣摆。需要把衣服送进游戏时，在副本保存目标套装、动作和导出细节。把下面的衣片名和帧范围换成实际值。

```text
python dream.py wardrobe-motion --input run.blend --mesh Coat --mesh Lapel --reference 1 --range 1 32 --out output/animated
```

检查报告里的 `changed_frames` 和 `changing_channels`，找出动作中改变点序的衣片和需要迁移的修形。骨架和动画能回读后，按[共骨架换装验收](skills/dream-blender-anime-ue/references/wardrobe.md)继续核对实际形变、走跑混合与游戏画面。命令只测源场景，不会自动接入引擎。

## 已有素体试衣

需要从颈口到脚底的单个 A 姿身体，去掉头、发、服装与其他物体。OBJ 默认 Y 向上、正面朝 +Z，Z 向上且朝 -Y 时加 `--axis Z`。Blender 工程用 Z 向上且朝 -Y 的网格并指定对象名。更多输入限制见 [工具手册](skills/dream-blender-anime-character/references/tools.md)。

```text
python dream.py outfit --input body.obj --style sailor --out output/sailor --overlaps
python dream.py outfit --input source.blend --body Body --style trench --out output/coat
python skills/dream-blender-anime-character/tools/outfits.py --input body.obj --out output/wardrobe
```

第三条默认依次生成水手服、机能外套、开衫。可加 `--styles cardigan trench` 自选。批量命令使用随包的款式配色，单次命令可加 `--config skills/dream-blender-anime-character/examples/cardigan.json`。在 [examples](skills/dream-blender-anime-character/examples) 复制一份改色板、松量与长度。不要直接修改安装目录里的模板。

**保留原角色**　试衣结果里的 Fit.Body 是只用于对位的灰模副本，不含原始骨架、贴图、UV 或表情。回到原工程的工作副本，按原世界坐标追加 Dream.Outfit、Dream.Details 与 Dream.Footwear 集合。在 DCC 内先裁袖窿、连接肩袖，处理被服装覆盖的内层与权重，再做动态试穿。只导衣服可加 `--outfit-only`。

```text
python dream.py audit --input output/sailor/character.blend --out output/check --overlaps
python dream.py export --input output/sailor/character.blend --format glb --outfit-only --out output/exchange
```

## 目录与职责

| 要做什么 | 指定的 Skill 后缀 | 应该看到的结果 |
| --- | --- | --- |
| 开工与接续 | [brief](skills/dream-blender-anime-brief/SKILL.md) · [planning](skills/dream-blender-anime-planning/SKILL.md) | 参考缺口、关键取舍、每角色计划书 |
| 造型与复查 | [art-direction](skills/dream-blender-anime-art-direction/SKILL.md) · [consistency](skills/dream-blender-anime-consistency/SKILL.md) | 三档远近、同机位轮廓和未参与调形的视角 |
| 自动跑整角 | [character](skills/dream-blender-anime-character/SKILL.md) | 输入、冻结项、可编辑工程与实测范围 |
| 双会话返修 | [review-loop](skills/dream-blender-anime-review-loop/SKILL.md) | 分工、评分、按需补参考、复审与停止记录 |
| 定稿与校准 | [reference](skills/dream-blender-anime-reference/SKILL.md) · [review](skills/dream-blender-anime-review/SKILL.md) | 注册基准、独立检查点与同机位回看 |
| 角色本体 | [head](skills/dream-blender-anime-head/SKILL.md) · [body](skills/dream-blender-anime-body/SKILL.md) · [hair](skills/dream-blender-anime-hair/SKILL.md) | 头身、掌足、分层发束与斜角检查 |
| 换装 | [clothing](skills/dream-blender-anime-clothing/SKILL.md) · [accessories](skills/dream-blender-anime-accessories/SKILL.md) | 试穿、贴合与附着关系 |
| 校形与外观 | [geometry](skills/dream-blender-anime-geometry/SKILL.md) · [uv](skills/dream-blender-anime-uv/SKILL.md) · [material](skills/dream-blender-anime-material/SKILL.md) | 分离几何、法线与贴图根因 |
| 动态制作 | [weights](skills/dream-blender-anime-weights/SKILL.md) · [animation](skills/dream-blender-anime-animation/SKILL.md) · [secondary-motion](skills/dream-blender-anime-secondary-motion/SKILL.md) | 控制网和求值网权重、根运动、接地与次级骨摆动 |
| 姿态与表演 | [correctives](skills/dream-blender-anime-correctives/SKILL.md) · [expression](skills/dream-blender-anime-expression/SKILL.md) | 关节截面与接触、表情联动和通道组合误差 |
| 可选渲染管线 | [moon-toon](skills/dream-blender-anime-moon-toon/SKILL.md) | UE_Moon 角色材质输入与实机复核 |
| 形变与交接 | [rig](skills/dream-blender-anime-rig/SKILL.md) · [ue](skills/dream-blender-anime-ue/SKILL.md) · [delivery](skills/dream-blender-anime-delivery/SKILL.md) | 动作实测、回导与可移植性说明 |

所有名字以 `dream-blender-anime-` 开头。套件命令由 [character/tools](skills/dream-blender-anime-character/tools) 统一调度，修形与表情脚本也可从各自技能目录直接运行，安装时保留相邻目录关系。根目录的 dream.py 只是快捷入口。完整用法见 [工具手册](skills/dream-blender-anime-character/references/tools.md)。

## 已绑定角色

按[动态工具手册](skills/dream-blender-anime-character/references/motion.md)使用 weights、motion、secondary 和 skeletal-fbx。骨架名、对象、动作、地面与帧范围取自当前角色。默认只测量，归一化和延迟试样另存副本。骨架 FBX 使用独立进程回读，静态 export 仍关闭动画。

关节塌陷用 [correctives](skills/dream-blender-anime-correctives/SKILL.md) 对照弯曲、极值和回落时的截面。制作眨眼、笑容和发音时用 [expression](skills/dream-blender-anime-expression/SKILL.md) 查看帧间联动，已有线性重建副本时可逐点对照。两条命令只测已保存的活动动画栈，参数取自当前工程。

```text
python dream.py correctives --input take.blend --armature Rig --mesh Body --section thigh.L 0.9 --section shin.L 0.1 --range 1 24 --out output/bend
python dream.py expression --input take.blend --object Face --channels Smile Blink.L --pair Smile Blink.L --range 1 24 --out output/face
```

## 接入 3C 前的两项检查

```text
blender -b --factory-startup --disable-autoexec take.blend --python-exit-code 9 -P skills/dream-blender-anime-character/tools/check_seams.py -- --pair Head Body --bind-frame 1 --frames 8 28
python dream.py motion --input take.blend --armature Rig --root root --clip Walk --sole Heel.L 5 12 --ground 0 0.001 --speed-xy 0 -1.6 --out output/walk
```

第一条用中性帧固定头身开放边的对应关系，再看表情和转头时是否开缝。第二条按世界 XY 速度（BU/秒）估算直行时的支撑脚漂移。对象名、帧、地面与速度都要按实际场景替换。详见[测量口径](skills/dream-blender-anime-character/references/motion.md)和[引擎交接清单](skills/dream-blender-anime-ue/SKILL.md)。

## 自测和分享

```text
python tests/inputs.py
python tests/comparison.py
python tests/face_base.py --blender "Blender 5.2 可执行文件的完整路径"
python tests/production.py --blender "Blender 5.2 可执行文件的完整路径"
python tests/smoke.py --blender "Blender可执行文件的完整路径" --out .tmp/verify
python release.py --out dist/DreamBlenderAnime.zip
```

自测会在指定的新目录内隔离安装，检查出图、拒绝覆盖、几何和 UV 样例、中性帧配对、目标速度下的滑步估算、关节截面、表情时差与网格误差、试衣与 GLB / FBX 回导。用 Blender 5.2.1 单独运行 `blender -b --factory-startup --disable-autoexec --python-exit-code 9 -P tests/bases.py` 检查随包素体和实际变形。打包器按文件清单输出，模型只收录两份已校验的素体，不包含测试结果、第三方插件或其他本地项目。对外分享前确认素材授权。
