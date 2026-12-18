# HairMesh 引导网与原生工程

## 选对编辑对象

先看当前文件和插件状态。原生工程保留项目根、组、曲线、锚点和墙面（两条导线之间的曲面）。Live 预览网格会被插件重算。改原生造型时动控制点，用插件导出新项目或另存带项目根的工程。展示网格常另有材质、蒙皮和驱动器，直接改它不会自动回写。已有曲线时先读取原工程，保留参考图、头模、ID、方向和共享关系。

以下 API 针对可选的 HairMesh 1.2.0。其他版本先核对实际注册的操作和扩展路径。只处理展示网格时无需依赖插件。要定位原生扩展，在已启用插件的 Blender 内查看 `bpy.app.binary_path` 和 `bpy.context.preferences.addons.keys()`。用实际模块名在 `sys.modules` 中找到模块的 `__file__`，其父目录即下文的 `$addon`。

## 把主束做成连续网

1. 把根到梢的纵向曲线排成列，横截面排成行。相邻列生成墙面。宽束用中间列塑形，浅拱可以从零额外鼓度起步。让引导线方向一致，检查法线和镜像后的面序。
2. 要接合的发片共用锚点与整段导线 ID。只在一段并行时，按分叉处把相邻面板都切段，沿共享区传播切点，切口两边复用同一排锚点。相邻截面位置对齐后再采样。仅坐标接近的飘发、内衬和回折不自动焊接。
3. 插件的墙面数、视觉主束数、UV 岛数和最终四边面数分别统计。要减少碎发，先改主束分组、轮廓和色带。要减面，先改采样密度。

已有发片需要反向拟合时，先查每条边线的方向、弧长和共用尖端。插件的网格转换沿曲线生成网格，逆向要单独拟合。见[从参考网格到发片、整束编辑和实时贴图](card-fitting.md)。

## 可选工具 · 新建规则发片

[build_panels.py](../../dream-blender-anime-character/tools/build_panels.py) 适合已确定截面点、要**新建**薄片引导网的任务。普通 Python 需能导入 NumPy，传入本机可信的 `hairmesh` 包目录，里面应有 `core/hairmesh_io.py`。脚本调用插件核心，输出不带头模、贴图或绑定的新 `.hairmesh`，不替换现有文件。

用与目标头模共用原点的 Blender 局部坐标，数值为毫米、Z 朝上。以下两片共用 `b → e → h`。数值只示范数据结构，按角色重取点。

```json
{
  "step_mm": 5,
  "points_mm": {
    "a": [30, -71, 172], "b": [38, -73, 172], "c": [45, -70, 172],
    "d": [39, -79, 125], "e": [49, -81, 125], "f": [59, -77, 125],
    "g": [46, -69, 62],  "h": [50, -71, 62],  "i": [55, -68, 62]
  },
  "panels": [
    {"group": "长鬓", "name": "内侧", "rows": [["a","b"],["d","e"],["g","h"]]},
    {"group": "长鬓", "name": "外侧", "rows": [["b","c"],["e","f"],["h","i"]]}
  ]
}
```

- `rows` 是等列数的二维点名表，每行至少两点，每列至少两点。整条共边按相同次序引用相同点名。局部共边先切段。只在截面头尾相接时复用端点。独立细束用独立点名。尖端逐渐收窄，保留有限宽度。
- `group` 省略时按面板名分组。`flip` 为可选布尔值，用于翻面。`step_mm` 控制项目采样步长，省略时由插件决定。每对相邻列之间沿宽度只做一段。需要隆起或转折时增设有位置依据的列。
- 在可写临时目录运行，`$skill` 指此技能目录，`$addon` 指扩展包目录，`$spec` 指输入 JSON，`$out` 是新项目路径。

```powershell
$ErrorActionPreference = 'Stop'
& python -B (Join-Path $skill '../dream-blender-anime-character/tools/build_panels.py') --addon $addon $spec $out
if ($LASTEXITCODE -ne 0) { throw 'HairMesh 引导网生成失败' }
```

脚本会把导线重新读回并取样，检查部分非法连接、零宽行和异常数值。输入点名相同才共享。网格自交、穿脸和法线仍要在场景中复查。含特殊管束、闭环或插件修改器的原稿直接用原生工具编辑。

## 导入与验证

- 核对 Blender 场景单位及参考物高度。HairMesh 核心是 Y 向上，Blender 到核心的轴变换为 `(x, z, -y)`，回到 Blender 为 `(x, -z, y)`。上述脚本已完成轴变换。若项目点位以毫米计、每 Blender 单位等于一米，导入比例为 `0.001`，由根对象应用一次。无头参考的项目自动缩放可能取 1。
- 在单独的 Blender 进程或目标副本上先确认 `hasattr(bpy.context.scene, "hairmesh")` 和 `bpy.ops.hairmesh.import_project.poll()`，检查已有项目根。未注册时检查启动配置，`--factory-startup` 可能跳过用户扩展。不要在有未保存工程的会话里重置场景。
- 可选扩展 1.2.0 的导入示例适用于已经加载头模、尚无 HairMesh 根的副本。`project_path` 指刚导出的项目。

```python
import bpy
ctx = bpy.context
ctx.scene.hairmesh.live_preview = True
result = bpy.ops.hairmesh.import_project(
    filepath=str(project_path), scale_mode="MANUAL", scale=0.001,
    import_head=False, curve_objects=False,
)
if "FINISHED" not in result:
    raise RuntimeError(result)
```

复开副本，在物体模式选中 HairMesh 根，用 F3 搜索 `Toggle HairMesh Tool`，在 N 面板按组编辑。抽一条共边移动中间点，确认两侧都跟随，复位后几何回到原处。若通过脚本改动核心项目，按当前插件的保存及刷新接口更新依赖，核对外部项目和场景内的导线关系。

## 传递到展示版

以稳定的曲线 ID、列、区间与参数记录采样来源。展示版已经有形态键时，先明确当前基准形与保存的混合态。传递所有形态共有的位移时同步修改 Basis 和相关键，保持相对位移。只修特定姿态时改对应键或补偿键。复查每个驱动端点。如果只能靠空间近邻回写，核对局部坐标、单位、最大距离、重合点歧义和覆盖率。拓扑变化后重新建立映射。对比原生版和展示版使用相同造型状态，单独说明采样、贴图或手工修形带来的差异。
