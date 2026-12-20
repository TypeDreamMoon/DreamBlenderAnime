# 从发流网格和高模直接拟合 HairMesh

H5 完成后优先用这个入口另做 H6 直出小样。保留 H0 至 H5、旧发片、原生工程与已认可的脸、身体、衣装。这里只读本地输入，不调用云端。用户要先看全头对比时允许一次生成全头试验稿，仍标为 H6 直出，不能跳过小样与全头复审。

## 输入和坐标

先读[发型全流程](tripo.md)与[原生编辑](hairmesh.md)。H5 面域告诉工具哪里属于同一发流，H1 提供原始形状。不要用 H9 的外形倒推候选。按实际项目检查旋转、单位、头模原点和人物自己的左右。普通 Python 需 NumPy 和 SciPy，工程输入需兼容 Blender。生成原生版还需要已授权本机 HairMesh 的 Python 包目录，内含 core/hairmesh_io.py。只传可信安装目录，缺少依赖先按[工具确认](../../dream-blender-anime-character/references/providers.md)询问。

从套件根目录运行，安装后将 dream.py 换成[实际入口](../../dream-blender-anime-character/tools/dream.py)。选择最容易出错的一束宽发、一束细发和一个多层交叉区域。下列编号与文件名仅示范格式。

~~~text
python dream.py hair-fit --cage Hero/H5/Flow.blend --mesh Hair --high Hero/H1/Original.fbx --registration Hero/preserve-profile.json --only 2 5 9 --addon "HairMesh安装目录/hairmesh" --out Hero/FitTrial
python dream.py hair-fit --cage Hero/H5/Flow.blend --mesh Hair --high Hero/H1/Original.fbx --registration Hero/preserve-profile.json --freeze Hero/FitTrial --addon "HairMesh安装目录/hairmesh" --out Hero/FitFull
~~~

- Blender 文件读取指定物件的静态控制网。使用 --flow 和 --part 选择整型面属性，默认 Hair.Flow 和 Tripo.PartID。合并、分叉和接缝需在 H5 确认。存在活动变形时在副本另存已核对归属的静态网格。用 --blender 指定对应版本。高模支持 FBX、GLB、OBJ 等静态纯发导出，--registration 读取 hair-preserve 配置的 models.H1 变换，实际高模由 --high 选定。
- 可直接输入项目保存的数值 NPZ，不运行项目脚本。H5 需 xyz、idx、degree、flow、part。xyz 是 N×3，idx 为展平的面顶点索引，degree 为逐面 3 或 4，flow 和 part 是逐面非负整数。三角化输入可将 idx、degree 换成 tri 的 M×3 整数数组。高模需 xyz、tri。两者必须已配准到同一毫米坐标系，NPZ 不再使用 --registration。
- 默认高模和控制网已是世界毫米。若使用头部局部毫米，--offset-mm X Y Z 为局部原点在世界中的毫米位置。读取 .blend 时从世界毫米减掉该值，NPZ 直接按局部读取。输出 spec 与 .hairmesh 加回一次。panels.npz 和 surface.obj 仍为拟合局部毫米。--origin-mm 取同坐标的头部中心以引导闭合截面的背缝，不能代替平移。Blender 导入原生时核对 Y/Z 和场景单位，勿重复加偏移。

## 连续薄片与头皮保护

新候选默认 --mode ribbons。先把相邻截面连成整束，分叉保留独立支路。取每层向外可见的弧线做薄片，末端沿切线收窄并向下层回折。只在原网格相邻、方向和宽度匹配时接合断开的宽束，合并后保存两侧来源。用 --no-join 做对照。可用 --mode classic 复现早期整圈截面追踪，不能混用两种模式的冻结数据。

按已认可的造型先固定主弧、蓬松度、眼角留白和发尾长度。额角和鬓发优先把横向切口藏在盖发下，边缘薄，内层仅填有参考遮挡的缺口。不要把生成模型的每道凹沟、细裂和粘连都转成新片。避免用厚实心壳封住整个头部。

- 全头时可传 --head Head.npz 和 --origin-mm X Y Z。输入仅含静置头模 xyz 和 tri，坐标与 H5 拟合空间一致，原点要在头内。按头部凸包和 H1 的方向覆盖生成独立内衬与顶层盖发。--lining-count 控制周向份数。仅适合 Z 向上、面朝 −Y 的常规人形，额发上掀、大面积剃发和头盔等情况先不使用。独立的 Inner 片不登记为 H5 发束，保留上次手调时另存副本。检查眼眶、耳根和分缝，不能以遮住更多皮肤为唯一目标。
- 使用 --addon 时先在临时副本上重建，逐片检查两条对角。仅对疑似翻折的片尝试重分布和局部顺弧，采纳风险减少的结果，不移动冻结发流。再重建整个原生工程核对。fit.json 中 joined 保存接合记录，native_repairs 记录试修结果及控制点变化。控制点重排后坐标差不等于表面偏差，仍要看实际曲面。冻结时跨分区接合的两侧一并选取。
- 拟合很碎或表面扭曲时，先调 --min-length-mm 排除短返回段，再结合 --overlap-mm、--fair 与主束轴向试样。按实际头部尺度换算。每次复查是否丢掉有意的细丝，以及是否扩大了眼前遮挡。使用新目录，保留首轮对照。

## 调整和结果

1. 连续模式由主方向估计根梢，经典模式结合网格测地距离与长轴，默认靠上的一端为根。按共边交点追踪各层轮廓和多条支路，保留非对称截面、棱线和窄尖。复杂束会拆成多个控制网。极短段、反向、急弯与支路切换要检查。对照图有意悬空时，勿自动焊合相邻束。
2. H1 约束使用附近三角形的最近点、法线和捕获距离。它是局部匹配，薄层或邻束过近时可能误配。--capture-mm、--pull、--max-shift-mm 控制参考吸附，--fair 控制纵向顺滑，--overlap-mm 控制边缘外延上限。原始网格存在误差时需要限制吸附并检查头皮、缝隙、交叉。
3. --pitch-mm 控制截面密度。按几何近似误差在纵向和横向分别增点，--error-mm 是目标，--max-rows 与 --max-rails 限制数量。--step-mm 控制插件实际重采样。沿长、跨宽的误差是控制网简化估计，不能代替插件重建后的测量。达到预算仍超差时局部加密或拆区。不要为每个发束套用统一拱形。
4. --hints 接收按发流编号命名的 JSON。例如 {"2":{"root":[0,0,100],"tip":[30,-20,-60],"group":"鬓发","options":{"error_mm":0.45,"max_rails":16}}}。也可单独指定 axis 方向覆盖自动测地截面，正向为根到梢。不要同时依赖 axis 和端点。--freeze 指向工具的既有试验目录，默认锁定其中全部分区，--keep 2 5 可只锁选定分区。不可对已冻结区再指定提示。发流冻结只作用于之前的控制网，不会读取用户在插件里另做的手调。原生手调通过新副本和同束导线单独保留。
5. 用 --addon 时写入 Hair.hairmesh、原生核心重采样的 surface.obj 和 wall-audit.json。按[原生工程](hairmesh.md)导入、移动共享点、复位、另存、复开。省略 --addon 只导出中间控制网。spec.json 为命名控制点，panels-map.json 按来源列发片。fit.json 记录源文件摘要、编号、来源面、短段、截面、控制网误差及警告。覆盖编号不保证每一根细丝都拟合正确。
6. 退出码 3 表示有发流未产出或实际采样的四边面在两种对角下均有翻折风险，直出仍保留供比较。wall-audit 中 both 为两种对角均异常，either 为至少一种，行号从零起。面片名可回查来源。独立核对 Blender 的实际三角化、法线、穿脸和穿衣。退出码 0 只说明生成完成，不能直接定稿。其他非零需核对错误，不能覆盖旧目录重试。

## H6 到 H9 持续复查

把 H1、H5、上一版和直出放在同尺度同机位，统一灯光材质，展示正侧背、两侧斜前和斜后、俯仰以及额前、耳侧、后脑局部。首轮禁止用手工补片掩盖自动拟合失败。用[高模保形](preserve.md)分别检查 H5、H6、H7、H8、H9 和已认可版。对照实际可见面，另看头皮穿出、交叠、过细分支与发尾连续性。通过小样才扩大范围。优先修变差的分支、接缝、导线和遮挡，再复测，不要把每个分件都重画一遍。
