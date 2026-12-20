# 从目标材质反推输入

先看当前工程的 .uproject、实际引擎与 MoonToon.uplugin。使用项目自己的实例覆盖、材质父链和启用开关。下文是 UE_Moon 5.8.4 的一套 MoonToon Substrate 实现，路径相对插件根。版本或生成资产不同先核实再沿用。没有访问实例时保留证据路径和待确认项，按独立源图先做。不要从文件名或相同插件版本号推断通道。

## 开工登记

- 逐行记下网格与 LOD、材质槽序号及名字、父材质与实例、实际开关、输入参数、源图与交换图、采样 UV、通道含义及黑白方向、sRGB、压缩和 mip 意图。记录生成版本、导入器、坐标与切线约定。只做本角色需要的项。
- Blender 的 UV 名、属性、节点和材质槽都可能在交换时变化。先按插件读法画出占用表，检查导出是否会合并材质、重排 UV、丢顶点色、重算切线或截断精度。交付独立源图，确认接收端一致再打包。只改材质时锁住认可的几何和贴图定位。
- 优先查 DShader/Materials/Core/M_MoonToon.dsm、M_MoonToonOutline.dsm、DShader/MaterialFunctions/MF_MoonToonBaseInput.dsf 和对应 Shared 或 Features 函数。核实运行的生成材质是否与源码一致。某些着色特性需择一，不能默认同槽同时生效。

## 输入表

| 目标 | 离线准备 | 对照插件与风险 |
|---|---|---|
| 皮肤和布料 | 干净的 Base Color Map。肤色、妆色、唇线、面料与磨损可画在色层。AO、法线和控制量分开 | 当前颜色采样一般开 sRGB，数据图按实际采样器。固定主光、刘海投影、静置衣褶大阴影和描边单列为预览。切线法线核对绿通道与导入设置。 |
| 脸部阈值 | 单独导出方向遮罩源、Face SDF Map 及通道说明。用头部坐标系标明左右和朝前方向 | 见 Docs/FaceSDF.md。核对 Is DFFacialShadow、Face SDF Map Channel 与镜像。新阈值图关 sRGB，按源精度选 G8、BC4 或 R16F。已有非线性旧图先核对解码，切勿直接批量重标。 |
| 眼睑与虹膜 | 分开虹膜固有结构、眼白、眉睫颜色与覆盖范围。标注视差中心、眼部高光及上睑遮罩是否由引擎驱动 | 查 MF_ToonEyeParallax、MF_ToonEyeSparkle 及 Docs/FaceOverlay.md。Enable See Through Overlay 和 Through Hair Part 由眉眼材质与角色设置控制。避免把透发效果画到刘海底色上。 |
| 发丝与高光 | 固有发色、发根、内层色差、发流细纹与高光控制图分别留源。标出根梢方向和图集边界 | 核对 MF_ToonHairHighlightMask.dsf。独立 Hair Highlight Mask 在此版本使用 Color 采样器，RGB 预期 sRGB。启用 Hair Highlight Mask From Global Map 后改读线性共享通道，失去专用的随主光仰角移动的 UV 偏移。两条路径不能直接互换，核对通道和实际取值。 |
| 发梢 | Hair Tip Mask 按 UV0 取独立输入，关 sRGB，注明通道和阈值。保留底色透明度约定 | 见 Docs/HairTipTranslucency.md。顶点与像素阶段都采样。可指向同一份打包图的指定通道，但不能只依赖像素阶段的 Global Mask Map 结果。 |
| 共享控制 | Global Mask Map、2、3 按已确认的开关、UV 和通道定义填值 | 此版本用线性采样，检查各图启用、来源选择、缩放偏移和顶点色替代。禁用或来源选错可能读到全白。没有约定时保留分图，禁止凭经验给 RGBA 硬分用途。 |

### 提前留好 UV 和方向数据

本版本启用 Kajiya Tangent From UV2 UV3 路径时，头朝前向量或头发切线使用零起始 UV1.xy 与 UV2.x。启用 Outline Smooth Normal From UV2 UV3 时，外壳读取 UV2.y 与 UV3.xy。核对编码空间、解码和组件覆盖。两个功能共用 UV2 的不同分量，整层覆盖会破坏另一组数据。不要凭开关里的数字决定索引，或把数据 UV 自动归一化、铺回 0–1、改成光照图。回读接缝两侧面角、左右镜像和不同 LOD 的实际值。头部朝向还可能由 MoonToonActorComponent 的骨骼坐标系提供。

### 面部 SDF 的两条制作路径

- 水平阈值方案先用同一脸 UV 画不同水平光角下的受光区域，记录角度、明暗极性与镜像。查 Tools/FaceSDF 下的烘焙和编码工具。Face SDF Extended Payload 可改变精度，双通道平均需对应的 R+G 开关和无损通道。NoL Mask 可让局部回到真实受光，Soft Map 控制阴影内部渐变。只按启用的特性准备，避免任意占用保留通道。
- 全角度方案先核对 Use Face SDF Full Angle 和 Tools/SDF360/README.md。按头部坐标约定组织方位和仰角的方向遮罩，保留方向网格、距离编码与边界填充等元数据。此实现的距离图集用线性、双线性过滤、Clamp，默认优先 NoMipmaps 防串格。不能与水平阈值图混用。
- 没有方向依据时交付候选源和待补方向。静止发片投影、单张脸部 AO、彩色阴影图都不能直接当 Face SDF。用户只要源贴图时，保留引擎扫光调整待办。

### 发梢和描边

核对 UV 岛边距和接缝。每个发梢三角形的所有顶点都应在真实采样后达到阈值，避免重画时误推单个顶点。可用二值遮罩加底色透明度，或用梢端渐变加 Root / End Opacity，按实例选一种清楚的透明度来源。按各自材质槽保留主体、重画和描边所需参数。遮罩全黑可能表示有意禁用，需标注。图像统计不能证明顶点采样正确。

## 检查贴图文件

用 check_maps.py --template 生成示例文本。保留本次实际使用的行。未证实的参数、着色开关、贴图和回读计划写在 pending，避免猜测。已知只用于 Blender 展示的图在 preview_only 列相对文件路径，工具按文件摘要排除同内容副本。清单和文件放同一目录或其子目录，用正斜线。不要把调试截图列作贴图。

- profile 取 MoonToon-Substrate 表示核对本手册对应的采样约定。确认其他版本读法不同时用 custom 并在 evidence 指明插件版本、父材质和差异依据。此时跳过内置参数、sRGB 和 UV0 规则，保留文件与通道检查。
- maps 逐项写 slot、file、parameter、kind、channel、uv、uv_index、srgb。slot 包含网格和材质槽标识，uv 是源层名，uv_index 是零起始导出序号，srgb 是接收端预期的布尔值。可附 source、switch、compression、mip、meaning 等说明，按需用 sha256 锁定版本。若需记录同一打包图的多个作用，每个实用通道独立一行。
- base 对应 Base Color Map，color 供其他颜色输入，normal 用于法线。三类都读 RGB 或 RGBA。face_sdf 对应 Face SDF Map，可用单通道或已配置的 RG 平均方案。sdf360、data、global、hair_tip、hair_highlight 各选 R/G/B/A 之一。灰度 PNG 用 R。hair_tip 填实际 threshold，工具统计达到阈值的源纹素占比。global 映射 Global Mask Map、Global Mask Map 2 或 Global Mask Map 3，具体作用和开关另记。
- 支持单帧 8 位灰度、灰度加 Alpha、RGB、RGBA 和 16 位灰度 PNG。16 位多通道、EXR、数组等另用保精度的工具核对，不为过检降低资产精度。输出为源通道数值与灰度图，不包含引擎采样解码。退出码 0 表示检查项未发现错误，仍需查 warnings 与 pending。1 表示贴图或绑定错误，2 表示清单、环境或执行错误。不要用源像素统计推断模型真实覆盖率。
