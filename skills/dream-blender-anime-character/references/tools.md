# 共用工具手册

从本文件到 [入口](../tools/dream.py) 只需相对路径。Skill 安装后直接运行该入口。下文命令以仓库根目录为工作目录。所有 Blender 工作在独立后台进程，禁用工程脚本自动执行。未保存的编辑无法从磁盘读取。不要在用户交互窗口里直接运行 studio.py 或测试夹具。

权重、动作、次级运动与骨架动画 FBX 的参数和判读见[动态工具手册](motion.md)。`correctives` 的截面比例、射线与异常标记见[姿态修形](../../dream-blender-anime-correctives/SKILL.md)。`expression` 的表情通道、峰值时差、点距与重建误差见[表情](../../dream-blender-anime-expression/SKILL.md)。

## 新游戏人形

先执行 [prepare 和 stage](production.md)。prepare 在允许的项目根内查找标准，实际打开两份参考，测量控制器并保存实拍。stage 检查记录和文件，不执行项目脚本。基础工具可用 Blender 4.5，母版研究需兼容 Blender 5.2 的版本。

## 从现有控制网起步

[face-base](bases.md) 在新目录保存内置母版的捏脸副本，或对已编辑的副本只读复测。用 [开工选择](origin.md) 记录补图授权、主设和起点。脚本不会调用生图工具、上传或修改母版。

## 按图检查模型

[compare](compare.md) 量轮廓重合率、双向边界距离、局部和独立地标，输出 HTML 对照与 JSON。面部默认按正侧背分别检查，发型需标局部。已有 contour 仍可用于单条边的定向复查。

[hair-preserve](../../dream-blender-anime-hair/references/preserve.md) 读取纯发高模和候选，测六视角可见深度、局部截面和双向表面距离。超差返回 3 并保留热图，先做 H3.1 返修，再重新检查。

[hair-fit](../../dream-blender-anime-hair/references/fit.md) 可从 H5 和 H1 生成试稿，原生直出用于对比。制作时按[开放发片流程](../../dream-blender-anime-hair/references/card-fitting.md#先做开放发片再转原生)锁住小样并铺全头后再转原生。

[hair-sections](../../dream-blender-anime-hair/references/card-fitting.md) 读取面域拆件与发流编号，按世界毫米截取带来源的分区横截面。选 Tripo+HairMesh 时按[H0 至 H9](../../dream-blender-anime-hair/references/tripo.md)完整验证。stage --before 仅核对本地授权记录，无云端操作。

## 输入契约

- `doctor` 检查后台 Blender 版本与 NumPy。选择程序的顺序为显式 `--blender`、BLENDER_BIN、PATH、系统常见目录。真正的保存、图形与导出可用性看 smoke.py。
- `demo` 从空场景建立通用分件人台、脸、头发和衣服。用于结构起稿与安装验证。人物是分件网格，有开放边和叠压，未做连续全身布线或蒙皮。头发示例用三次曲线采样后生成截面网格。控制参数和起稿方法见 [人台](../tools/mannequin.py)、[曲线与截面](../tools/forms.py)。
- `outfit` 读取一个对称、直立、双臂向下约 35 至 50 度的完整颈口到脚底网格。双手远离躯干，双脚落在同一平面，中线近似左右包围盒中心，双腿略分。至少 300 顶点，宽高比 0.53 至 1.04，深高比 0.08 至 0.32。OBJ 仅解析顶点和面，文件只放身体。BLEND 读取指定对象当前帧求值结果。全身带头、装饰或非 A 姿时先在副本提取并校正。不可用时按其拓扑单独建衣。
- 版型按颈口到脚底 1410 的内部尺计算，测量身体水平截面及斜臂截面，生成后恢复原世界尺度和偏移。pattern.json 中的数字是归一化值。世界坐标等于内部坐标乘 draft_unit_in_scene 再加 origin。它们不代表角色的实际身高。模板见 [wardrobe.py](../tools/wardrobe.py)。
- [base.json](../examples/base.json) 定义参数。style 选 sailor、utility、cardigan、trench。松量 ease_mm 为 2 至 30，衣长 length 为 0.7 至 1.25，下摆 hem_flare 为 0.8 至 1.4。发长 hair_length 为 0.5 至 1.15，眼睛 eye_scale 为 0.76 至 1.16，只对 demo 生效。色值取六位 sRGB。具体样式只使用相关字段。极端组合需重测。单次 --style 优先于 --config。批量 [outfits.py](../tools/outfits.py) 接收 --config-dir，目录下以款式名命名 JSON，未提供的款式使用基础参数。
- `audit` 和 `export` 只读已保存工程。导出使用当前视图层的可见对象，默认包括试穿副本。仅对本工具生成的文件可使用 --outfit-only 筛选服装。FBX 和 GLB 关闭动画导出，静态交换后仍需回导核验。工程材质不可假定无损转换。FBX 外部贴图需另带。

## 核验输出

1. demo 和 outfit 将设置、版型与 character.blend 保存到新目录，再用另一个进程复开。缺少输出或异常会返回非零。--views all 生成正面 front、斜面 turn、侧面 side 和背面 back。--views front 仅正面，none 跳过预览。--size 是 128 至 4096 的方图边长。Workbench 预览材质色，不代表节点或引擎渲染。
2. audit.json 按当前视图层可见 Mesh 记录原控制网 UV 和求值后三角数。missing_images 只筛常规外链文件。--overlaps 测各物件内部活动 UV 上的正面积相交三角对。超过 8 万三角、极高堆叠或预算不足时返回 null，必须分组复核。未开启时无该字段。跨对象、其他通道和修改器新增的 UV 仍需单独查。uv_review 与 missing_uv 分开。共享岛、UDIM、镜像按设计判断。
3. `--pair Body Coat` 可重复。contact_pairs 记录指定两物件求值面的相交对数和第二物件相关面心范围。试穿默认检查 Fit.Body 与服饰。肩袖尚未挖袖窿，会出现内部相交。需检查交界，尤其腋下、手腕与脚踝。几何相交不等于可见破面。零相交不能排除相切、共面或整体包含。程序成功退出表示完成测量，具体结论看报告和视图。
4. 若要可复核的像素对比，首次保存 views.json 后持续复用。先记录确认的输入、输出、机位、姿势和不可改变项，复开回看用户指定的局部。正式交付以原骨架、完整贴图和实际动作为准。

## 已有换装工程

用 `python dream.py wardrobe-check --input wardrobe.blend --body Body --target next.blend --collection Jacket --out output/wardrobe-check` 查源衣件使用的骨链和目标身体的对应条件。按[复用与局部改线](../../dream-blender-anime-clothing/references/refit.md)判读，原工程保持只读。

用 `python dream.py wardrobe-motion --input run.blend --mesh Coat --mesh Lining --reference 1 --range 2 32 --out output/motion-check` 查活动时间线的逐帧求值。先在副本选择目标套装、动作和导出细节，保持所选衣件在当前视图层可见。参考帧可以在采样范围外。命令在后台禁用自动脚本，仅记录能求值的通道。

查看 `wardrobe-motion.json` 的 `changed_frames`、`empty_frames`、`modifier_modes_differ` 和 `changing_channels`。报告成功写出仍可能标记 `review`。索引签名覆盖点数、边、面角顺序与面大小，无法证明对称点语义、渲染细分或导入后的拆点映射。相对键记录未静音通道原值，绝对键记录求值时间。参考值可能非零，变化也不证明有可见位移。另查顶点组遮罩、相对基键、实际网格与导出回读。

## 专项脚本

普通 Python 可以运行 [match_views.py](../tools/match_views.py) 加 [rows.json](../examples/rows.json)，或 [check_front.py](../tools/check_front.py) 加 --profile 标注配置与含 v、f、region 的网格 JSON。参考 [身体测量](../../dream-blender-anime-body/references/checks.md)。可选 [build_panels.py](../tools/build_panels.py) 专为已有 HairMesh 1.2.x 的项目准备，另需外部 Python 的 NumPy 和用户已有插件。其他命令无此依赖。

Blender 专项脚本按以下格式启动。每次选一个脚本并替换 -- 之后的参数，视图和报告使用未占用的输出位置。

```text
blender --background --factory-startup --disable-autoexec scene.blend --python-exit-code 9 -P skills/dream-blender-anime-character/tools/audit_body.py -- --list
```

| 脚本 | 参数示例 | 用途 |
| --- | --- | --- |
| [audit_body.py](../tools/audit_body.py) | --body Body --against Coat --frames 1,8,18:28 | 拓扑、自交、接触，--seam 另测开放边 |
| [check_head.py](../tools/check_head.py) | --head Head --output head.json | 头部含 UV，眼孔和眨眼须另传真实对象 |
| [pose_targets.py](../tools/pose_targets.py) | Blender Python 模块 | 先用 positions(obj) 读求值世界坐标，再传 solve_pose(obj, ids, targets, limit=local_limit, tolerance=world_epsilon)，返回局部偏移和最大回代误差。compare_fixed(before, after, ids, tolerance) 检查同序锁定点。见[姿态修形](../../dream-blender-anime-correctives/SKILL.md) |
| [audit_flow.py](../tools/audit_flow.py) | --mesh Fringe --chain 5 14 23 32 --frames 1 30 --report flow.json | 逐帧量求值边线的转角和边长比，可传 --reference 和 --rest-rig，见[判读方法](../../dream-blender-anime-hair/references/checks.md#沿发流检查折回) |
| [audit_hair.py](../tools/audit_hair.py) | --hair "Fringe*" --against Head --report hair.json | 发片相交、折面，可传 --poses，空参数列对象 |
| [render_views.py](../tools/render_views.py) | --frame Head --view 0 0 --view 35 5 --output first | 复用时改成 --reuse first/views.json --output next |
| [check_seams.py](../tools/check_seams.py) | --pair Head Body --bind-frame 1 --frames 10 30 --match-mm 0.02 | 在中性帧配对开放共边，跟踪动作区间的间隙与法线。省略 --bind-frame 时按采样首帧配对 |
| [inspect_rig.py](../tools/inspect_rig.py) | --frames 1 12 24 --limit 4 --output motion.json | 权重和求值位移，顶点数变化返回 null |

帧检查需有动作。最大世界位移包含刚体变换，不能证明蒙皮正确。输入必须可信并且有使用权。检查结果留在本地工作区。

接缝测量默认取场景单位。若导出另有统一标尺，用 `--mm-per-unit` 指定每 BU 的毫米数，例如 1 BU 对应 80 厘米时填 800。这一数值同时影响配对容差和测量。先核实 `matched_edges` 与去重后的 `matched_vertices` 是否覆盖整段。用 `--expect-edges`、`--max-gap-mm` 和 `--max-angle-deg` 分别指定预期边数与两类上限。报告中每项的 `corner_median_at_peak` 是该项最大值所在帧的匹配边端点读数中位数，保留每条边的两个角，便于识别局部异常。

## 角色记录和三图轮廓

[workflow.py](../tools/workflow.py) 的 plan / log 参数见 [计划书](../../dream-blender-anime-planning/SKILL.md)。配版可在 config 指定 shoulder_shape，auto 对 sailor 和 trench 用 tailored 支撑截面，soft 保留圆润过渡。衣服模板仍需按图校准和裁袖窿。

```text
blender -b --factory-startup --disable-autoexec --python-exit-code 9 -P workflow.py -- contour --profile probes.json --ref art.png --before old.png --after new.png --out result.json
```

也可用装有 Pillow 的 Python 直接运行 python workflow.py contour。三张图先锁机位、等比配准并用纯色背景的 sRGB 图。配置示例

```json
{"size":[512,768],"probes":[{"name":"left sleeve","role":"holdout","edge":"top","at":[100,120,140],"range":[100,380],"threshold":18}]}
```

top / bottom 按列找上缘或下缘，left / right 按行找左缘或右缘。原点左上，range 包含两端。默认取各图左上背景，可用 background 指定坐标，连续 run 个像素通道最大差达到 threshold 才计入，默认 3 点和 16 灰阶。可用 rgb 三组通道区间替代背景法。结果为模型减参考的坐标差，单位像素。只统计三图均命中的位置，regressed 列绝对偏差变大的坐标。没有有效样本的组返回失败。灰色背景接近面料明度时可在 rgb 之外加 channel_delta，如 [2,0,5] 要求蓝比红至少高 5。用真实图抽查后再固定条件。报告用新文件名，必要时换取样窗重查遮挡。
