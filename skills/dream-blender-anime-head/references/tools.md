# 头部实测

## 参考图行高

使用 match_views.py。以眼和下巴为配准点，鼻尖、嘴和耳根作独立核验点。输入格式见共用 examples/rows.json，坐标从图像顶部起向下为正。校准前先修正歪头。

## 固定机位

render_views.py 首次用 --frame Head --output first，传入当前工程真实物件名。下一轮用 --reuse first/views.json --output next。需要时加 --view 35 10。固定机位下检查无发、带发以及不同眨眼值。

## 眼眶采样

check_head.py 接收 --head Head --output head.json。开口眼眶可增加 --eye L 顶点号 眼白对象 虹膜对象。先沿开放边确认编号。左右眼分别指定。眼线和半透明眉睫会污染遮挡判断。仅在形态键可以写入时加 --blink-key Blink --blinks 0 0.5 0.9。封闭脸或贴片眼不强行套用开口检测。
