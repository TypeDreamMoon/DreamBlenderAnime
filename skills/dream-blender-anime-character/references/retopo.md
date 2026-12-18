# 四边面与回路验收

这是可选的独立 Skill。优先读取宿主已发现的 quad-retopology 的 SKILL.md。源项目为 YILING0013/quad-retopology，地址为 <https://github.com/YILING0013/quad-retopology>。本套件不复制或自动下载外部脚本。

1. 在工具根目录执行 python dream.py retopo --check，安装后可替换为[实际入口](../tools/dream.py)。显式 --skill-dir 优先，其次检查相邻技能与用户技能目录。发现文件不保证 Blender 内脚本兼容。插件市场里的路径用宿主给出的实际目录。
2. 若缺少，先问“需要我将 quad-retopology 安装到当前用户的技能目录吗？也可以提供已装路径，或只用本地 Blender 手工检查。”说明仓库与范围，按[授权流程](providers.md)确认后才安装。已有残缺目录先保留，不能直接覆盖。拒绝或未答复时继续允许的本地工作，不能记为专项通过。
3. 先核对脚本来源，只有信任且允许执行时调用。默认从当前目标标定轮廓、关节展开侧和折叠侧。只有用户明确指定借鉴别的模型的布线时，才读取外部技能的 references/reference-flow/workflow.md，限制在指定区域。提供体型图、其他角色或本套示例不触发借线。
4. 在工作副本中先排接口边数和极点，再标主环 LOOP_*、开放弧 ARC_*、区域 RG_* 与锁定点 LOCK。按需用独立技能的规划与优化脚本。滑点无法修复错误连接。滑点后避免再次全局平滑或投射。保留源、UV、绑定和对照机位。

~~~text
python dream.py retopo --check
python dream.py retopo --input work.blend --mesh Body --groups "LOOP_*" --arcs "ARC_*" --out qa/control
python dream.py retopo --input work.blend --mesh Body --mode evaluated --metrics --out qa/evaluated
~~~

仅指定实际存在且需要断言的组。每次用新目录，不传 --save。默认 control 检查基础网格与已启用的镜像，base 只看基础网格，evaluated 看完整求值。细分后组成员可能改变，不要直接复用控制网的环线断言。--metrics 另测外部工具的默认质量门槛，未提供目标表面时不声称测过贴合。退出失败时看 loops.json、metrics.json 的具体失败项。报告缺失表示执行或兼容性问题。拓扑连通、线框观感、细分、连续动作和引擎验收分别记录。
