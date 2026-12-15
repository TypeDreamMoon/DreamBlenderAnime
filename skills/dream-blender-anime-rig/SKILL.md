---
name: dream-blender-anime-rig
description: 制作或复核 Blender 角色骨架、蒙皮、表情和换装动作试穿。用于静态合体后需要动画、滑块极值或接缝回归的任务。
---

# 检查绑定与动作形变

动画属可选阶段。已锁静态比例先留同机位基准，重点跟踪改版区域的极值和回落，检查配件与宿主相对位移，记录失败帧。

1. 明确目标骨架、单位、轴、静止姿势、根骨、骨名与导出变换。检查父逆矩阵、对象缩放和修改器顺序。已有目标骨架先复用，未指定时先记录试验骨架用途。

2. 骨点从肩峰、肘、腕、掌指、髋、膝、踝与前掌找。左右镜像后核验旋转轴。最近表面转权重只作起点，隔离指缝、袖管、裙摆与双腿。检查未赋权、权和、影响数和错误跨侧。

3. 衣服按固定区、弯曲区和自由摆动区拆权。头发挂头骨或分链，验证父子与蒙皮没有重复变换。用[表情](../dream-blender-anime-expression/SKILL.md)同时核对眼白、眼线和闭眼形态。

4. 在副本测试抬臂、屈肘、转腕、抓握、跨步、深蹲、转头、眨眼，取中间帧、极值和回落帧。用 inspect_rig.py --frames 1 12 24 --output motion.json 先排查权重与实际位移。用 audit_body.py --frames 和 check_seams.py 检查。实际姿态没有变化时不得记录为通过。屈曲后局部塌陷或挤压时按[姿态修形](../dream-blender-anime-correctives/SKILL.md)量截面再选择补偿。

5. 写明骨架来源、蒙皮限制、实测帧、未测动作和残余穿插。未绑定的静态模板必须保持这一标记。

## 校准骨轴和测试顺序

以当前中性混合与完整脚部取截面。分清对象父级、骨父级、旧蒙皮和节点目标。用 tail_local 减 head_local 得骨架空间轴，再乘骨架世界矩阵的 3×3 部分并归一化。局部 Y 沿骨，X、Z 还取决于 roll。统一世界轴的转动先换到父骨与静置基底，不能直接写成同名欧拉通道。镜像后逐侧微转核验屈曲、外展与扭转方向。
按[权重](../dream-blender-anime-weights/SKILL.md)核对控制网与求值网。按[动作](../dream-blender-anime-animation/SKILL.md)检查 IK 静止混合、移动目标、换极向、FK 回落及屈肘叠加滚转。形态键驱动与眼骨、下颌骨避免双重驱动。

共用 [工具说明](../dream-blender-anime-character/references/tools.md) 与 [命令入口](../dream-blender-anime-character/tools/dream.py)。相对本文件定位，支持原版 Blender。只在用户授权的范围内执行。
