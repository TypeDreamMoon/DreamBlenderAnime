# 已绑定角色的动态工具

从仓库根目录运行示例，安装后用[共用入口](../tools/dream.py)的实际路径替代 dream.py。需要原版 Blender 4.5、可信的磁盘 .blend、场景对象的精确名称和未占用的输出目录。可加 --blender 指定程序。后台进程禁用脚本自动运行，4 线程。自定义 Python 驱动、外链、缓存缺失时先核对实际求值。不会改写输入文件。

## 蒙皮

```text
python dream.py weights --input rig.blend --armature Rig --limit 4 --out scan
python dream.py weights --input rig.blend --armature Rig --mesh Body Coat --normalize --limit 4 --out fix
```

不指定 --mesh 时检查活动视图层可见网格。weights.json 的 meshes 为控制网，evaluated 为当前帧修改器之后的网格。分别检查 review、evaluated_review。unassigned、non_unit、over_limit、invalid、locked_conflict 分别表示无变形权重、总和误差大于 0.00001、超出上限、非法权值和锁组冲突。sample_indices 每类最多列 12 个点，求值索引可能与原网不同。按全部正权重计算，excluded_groups 含遮罩和非变形组。刚性件和蒙皮掩码需人工复核。

--normalize 只处理指定的单用户本地控制网。锁组先占预算，其余按权值降序保留，同权时取较小组号。未赋权、非法值和无法兼顾的锁组不自动修。保留非变形组。多重蒙皮、骨父级、封套或遮罩混合等情况拒绝自动修改。weights.json 记录原始计数与改动点数，normalized.blend 为副本，另开进程生成 reopened.json 检查残留与求值网。

## 片段、循环与支撑

```text
python dream.py motion --input take.blend --armature Rig --root root --clip Walk --companion Face Face_Walk --mesh Body --track HairTip --contact foot.L 5 12 --sole Heel.L 5 12 --ground 0 0.0001 --out step
```

默认按骨架活动 Action 范围逐整数帧求值，含首尾。也可 --range 5 18 显式取段，允许测无活动 Action 的场景。--clip 和可重复的 --companion OBJECT ACTION 仅供匹配的单槽对象动作，切换时遇到活动 NLA 轨道会拒绝。只在后台内存切换。动作切换不能自动清理其他对象旧预演，核对 actions 中的物体、形态键和 NLA 列表。未绑定动作的驱动与约束也可能影响结果。

- motion.json 的 root_path 为逐帧世界骨头坐标，root_delta 为首尾差，root_distance 为累计路程，root_step_seam 为首尾两个步进向量的差长。距离用场景 BU，Z 向上。按项目校准值另行换算。
- meshes 中 world 和 root_relative 为相对采样首帧的最大对应顶点位移，后者先消除根变换，仍含其他骨整体运动。空网和点数变化返回 null。同点数换序仍可能失配。loop 报首尾局部旋转最大角差、去根后的关节头最大距离及骨名。不可把只有根移动、无表情或静止片段判为动作通过。
- --contact 可重复，取支撑区间骨头相对首点的水平漂移峰值、累计路程与高度跨度。--sole 可重复，取区间首帧指定鞋件的最低顶点并按索引追踪水平漂移，另报全件每帧最低高度的范围。空网或点数变化标 invalid。--ground Z EPS 按每帧最低点离地绝对值不超过 EPS 列出 contact_frames，低于容差下界列入 below_frames。指定真实地面与容差，不要用抬脚样本自行拟合地面。单个鞋件不能代表整只脚。

### 按移动速度复核滑步

```text
python dream.py motion --input take.blend --armature Rig --root root --clip Walk --sole Heel.L 5 12 --ground 0 0.001 --speed-xy 0 -1.6 --out walk-speed
```

示例假定 1 BU 为 1 米，前向为世界 −Y，控制器以 1.6 米/秒直行。把目标速度换算到当前场景的世界 XY 轴与 BU/秒。先回放确认支撑窗，脚跟落地、全脚支撑和蹬地可分开测。

- range 含首尾，duration_s 为帧差除以实际帧率。playback_range 取预览区间或场景播放区间。root_velocity_xy 为采样期间根骨的平均水平速度，root_speed_xy 为该向量的长度。变向折返时不能用它代表沿路径的平均速率。
- --speed-xy 配合 --contact 或 --sole 使用。每帧保留原始摆动，用目标速度替换上述平均根速度，避免已有根位移被重复计算。drift_xy 保留原始测量。predicted_drift_xy 是相对支撑首点的预测水平漂移峰值，predicted_step_xy 是相邻帧的预测水平位移峰值，标记后一个帧号。
- 配合 --ground 时，peak_ground_error 取支撑窗内鞋件逐帧最低点到地面的最大绝对高度差。滚足时首帧最低顶点可能已经离地。转向、加减速、斜坡或运行时 IK 需结合实际轨迹与接触点复查。

## 次级骨

```text
python dream.py secondary --input take.blend --armature Rig --root root --track HairTip Strap --out inspect
python dream.py secondary --input take.blend --armature Rig --root root --track HairTip --lag 2 --gain 0.35 --out trial
```

secondary.json 中 curve_deg 为相对第一帧的父空间角差，每帧一个非负值。swing_deg 和 step_deg 给峰值及帧，end_deg 和 last_step_deg 区分是否归位与是否仍在动。角差不保留方向，根骨的测量在骨架空间。motion 也支持 --track。

--lag 仅用于未打键、无约束、解锁、继承父旋转的四元数子骨与单槽本地 Action，无 NLA。选中多骨时不能互为祖先。将若干帧前相对当前的世界朝向差换到子骨局部，球面插值取 gain 比例，在复制的动作上逐帧打键。开头沿用首帧，不自动闭环。保存 follow.blend 并复开核对曲线。试样不解算平移惯性、碰撞和布料，避免非均匀缩放和依赖回路。

## 骨架动画 FBX

```text
python dream.py skeletal-fbx --input take.blend --armature Rig --root root --mesh Body --limit 4 --range 5 13 --out exchange
```

不指定 --mesh 时只导骨架。支持与 motion 相同的 --clip 和 --companion。选中明确对象，保留全部骨，要求单根与非负起始帧。使用 -Y 前、Z 上、当前单位、每帧采样、关闭简化和附加末端骨，只输出当前求值片段。动画区间前一帧临时切静置，避免默认变换写成动作首姿。保留控制网，不应用修改器。需要几何节点、遮罩裁剪、定标、删控制器、材质或面捕联动时，先在独立导出副本定制。

skeletal.fbx、skeletal-fbx.json 和 source.npz 供核对。另开空场景零偏移导入，readback.json 比较名称、父级、静置矩阵、帧率和范围、逐帧世界骨头与基底，矩阵最大元素误差及骨头距离限值为 0.0001，帧率差限值为 0.001。网格只复查顶点数和权重异常，不验证逐点权值等价。坐标转换或非单位缩放可能触发误差，按目标单位检查。无有效运动、蒙皮异常、回读不符会返回非零。独立蒙皮骨架重挂、引擎实际导入另验。

其他测量命令正常退出表示完成测量。回看原工程与副本、极值和失败帧，按目标阈值判读。验证实现可运行 python tests/motion_smoke.py --blender "Blender程序路径" --out .tmp/motion-check。
