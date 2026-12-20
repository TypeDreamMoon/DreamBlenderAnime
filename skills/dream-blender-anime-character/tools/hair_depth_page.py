"""Local depth inspector with a scrub-able scanline. No external scripts or requests."""
from base64 import b64encode
from html import escape
import json
import numpy as np


def page(report,arrays,out):
    n=report['resolution']
    limits=report['limits']
    pairs=report['comparisons']
    views=list(next(iter(pairs.values()))['views'])
    names=dict(front='正面',left='角色左侧',back='背面',right='角色右侧',rear_left='左后斜视',rear_right='右后斜视',
               depth='深度超限',silhouette='剪影超限',surface='表面距离超限')
    def options(items):
        return ''.join(f'<option value="{escape(k)}">{escape(names.get(k,k))}</option>' for k in items)
    warnings=[' '.join(names.get(t,t) for t in x.split()) for x in report['failures']]
    def encode(data):
        # Frame-normalized signed depth. Zero is reserved for empty pixels.
        packed=np.where(np.isfinite(data),np.rint(data/report['span_mm']*32766)+32768,0)
        return b64encode(packed.astype('<u2').tobytes()).decode('ascii')
    encoded={k+'_'+v:encode(arrays[k+'_'+v]) for k in report['models'] for v in views}
    target=max(k for k in pairs if k.startswith('H1-H'))
    first=next(iter(pairs[target]['regions'].values()))
    rows=[]
    for pair,data in pairs.items():
        for name,r in data['regions'].items():
            rows.append(f'<tr><td>{pair}</td><td>{escape(name)}</td><td>{r["p95_mm"]:.2f}</td>'
                        f'<td>{r["lost_pct"]:.2f}%</td><td>{r["bulge_pct"]:.2f}%</td>'
                        f'<td>{r["silhouette_pct"]:.2f}%</td><td>{r["jump_growth_mm"]:.1f}</td>'
                        f'<td>{r["lost_mm3"]/1000:.2f} / {r["bulge_mm3"]/1000:.2f}</td></tr>')
    title='需返修' if report['failures'] else '量测在约定范围内，仍需看图'
    safe=json.dumps(report,ensure_ascii=True,allow_nan=False).replace('<',r'\u003c')
    html=f"""<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>发型保形复查</title><style>
body{{margin:auto;max-width:1060px;background:#f6f7fa;color:#222b41;font:15px/1.6 system-ui;padding:24px}}
h1{{font-size:26px;margin:0}}h2{{font-size:18px}}small{{color:#53607b}}select,button{{font:inherit;padding:5px 9px;background:white;border:1px solid #c5ccd9;border-radius:6px}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:center}}canvas{{width:100%;background:white;border-radius:8px;display:block}}
#heat{{cursor:crosshair}}table{{border-collapse:collapse;width:100%;background:white;font-variant-numeric:tabular-nums}}td,th{{padding:7px 10px;border-bottom:1px solid #e5e9f0;text-align:right}}td:first-child,th:first-child{{text-align:left}}
@media(max-width:700px){{.grid{{display:block}}table{{font-size:12px}}td,th{{padding:5px}}}}input{{width:100%}}.scroll{{overflow:auto}}</style>
<h1>发型保形复查 · {title}</h1>
<small>区域与整图按共同可见采样点统计。误差超过 {limits['tolerance_mm']:g} mm 的点占比上限为 {limits['max_over_pct']:g}%，剪影差异上限为 {limits['max_silhouette_pct']:g}%，双向表面 P95 上限为 {limits['surface_p95_mm']:g} mm。</small>
<p>{escape(' · '.join(warnings))}</p>
<p>比较 <select id="pair">{options(pairs)}</select>　视角 <select id="view">{options(views)}</select>　<button id="peak">定位偏差密集区</button></p>
<div class="grid"><section><canvas width="{n}" height="{n}" id="heat"></canvas>
<b style="color:#c72624">红色内退</b>　<b style="color:#075db1">蓝色外凸</b>　<b style="color:#7040af">紫色缺失</b>　<b style="color:#169a78">绿色新增</b></section>
<section><h2>同一高度的可见外表面</h2><div id="legend"></div>
<canvas id="chart" width="620" height="320"></canvas>
<input id="row" aria-label="截面行号" type="range" min="0" max="{n-1}" value="{(first['box_px'][1]+first['box_px'][3])//2}">
<div id="value"></div><p id="stat"></p><small>移动指针查看像素，拖动滑杆切换截面。黑框为指定区域。曲线越高越靠近相机，遮挡换层也会改变读数。</small></section></div>
<h2>保护区 · 各阶段对照</h2><div class="scroll"><table><thead><tr><th>模型</th><th>区域</th><th>P95 mm</th><th>内退</th><th>外凸</th><th>剪影差</th><th>最大跳变增量 mm</th><th>内退 / 外凸 cm³</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p>H1 为高模，H2 为简化版，H3 为当前修复版，H5 至 H9 为发流、拟合与展示阶段，before 为可选的对照版。剪影差为两侧不重合面积占并集的比例。跳变按相邻像素的可见深度差计算。内退和外凸体积是该视角的深度差乘采样面积，遮挡换层也会影响体积估算，各视角不相加。</p>
<p>仅按高模与当前候选的比较决定量测状态。<a href="preserve.json">完整数据与文件指纹</a></p>
<script>const report={safe},packed={json.dumps(encoded)};"""
    html+="""const el=k=>document.getElementById(k),pair=el('pair'),view=el('view'),row=el('row'),heat=el('heat'),plot=el('chart');
const g=heat.getContext('2d'),ctx=plot.getContext('2d'),n=heat.width,span=report.span_mm;
let pic,scan=[],px=Math.floor(n/2);
function draw(){
 if(!pic || scan.length!==2)return;
 const y=+row.value, obj=report.comparisons[pair.value];
 g.drawImage(pic,0,0);g.strokeStyle='#1b2540';g.lineWidth=1.6;
 for(let r of Object.values(obj.regions)){if(r.view!==view.value)continue;let [x,t,u,b]=r.box_px;g.strokeRect(x,t,u-x,b-t)}
 g.fillStyle='#17213b99';g.fillRect(0,y,n,1);g.fillRect(px,y-5,1,11);
 ctx.clearRect(0,0,620,320);ctx.fillStyle='#657391';ctx.font='15px system-ui';
 for(let i=1;i<=5;i++){let Y=i*50+10;ctx.fillText(((160-Y)*span/300).toFixed(0),4,Y+4);ctx.fillStyle='#dce1ea';ctx.fillRect(48,Y,568,1);ctx.fillStyle='#657391'}
 ctx.fillText('mm',5,23);ctx.fillRect(48+px*566/n,5,1,305);
 let vals=[];
 scan.forEach((s,k)=>{ctx.beginPath();ctx.strokeStyle=k?'#ce531d':'#165eab';ctx.lineWidth=2.5;let on=false;
 for(let i=0;i<n;i++){let z=s[n*y+i];if(!z){on=false;continue}let X=48+i*566/n,Y=160-(z-32768)*300/32766;
 if(on)ctx.lineTo(X,Y);else ctx.moveTo(X,Y);on=true}ctx.stroke();vals.push(s[n*y+px])});
 el('value').textContent='像素 ('+px+', '+y+') · '+(vals.every(Boolean)?'当前减基准 '+((vals[1]-vals[0])*span/32766).toFixed(2)+' mm':'无共同可见面');
}
function show(){
 const [a,b]=pair.value.split('-'),v=view.value,obj=report.comparisons[pair.value],stats=obj.views[v];
 el('legend').innerHTML='<b style="color:#165eab">'+a+'</b>　<b style="color:#ce531d">'+b+'</b>';
 el('stat').textContent='本视角深度差 P95 '+stats.p95_mm.toFixed(2)+' mm · 剪影差 '+stats.silhouette_pct.toFixed(2)+'%　整模型双向表面 P95 '+Object.values(obj.surface).map(q=>q.p95_mm.toFixed(2)).join(' / ')+' mm';
 scan=[a,b].map(k=>{let x=atob(packed[k+'_'+v]),s=new Uint16Array(n*n);for(let i=0;i<s.length;i++)s[i]=x.charCodeAt(2*i)+256*x.charCodeAt(2*i+1);return s});
 el('stat').textContent+=' · 新增横向深度跳变 '+stats.crosswise_px+' px';
 if(stats.exposure_pct!=null)el('stat').textContent+=' · 额外露肤 '+stats.exposure_pct.toFixed(2)+'%';
 const png=new Image();pic=null;png.onload=()=>{if(stats===report.comparisons[pair.value].views[view.value]){pic=png;draw()}};png.src=stats.map
}
heat.onpointermove=e=>{const r=heat.getBoundingClientRect();px=Math.max(0,Math.min(n-1,Math.floor((e.clientX-r.left)*n/r.width)));row.value=Math.floor((e.clientY-r.top)*n/r.height);draw()};
el('peak').onclick=()=>{let [l,t,r,b]=report.comparisons[pair.value].views[view.value].hotspot.box_px;px=Math.floor((l+r)/2);row.value=(t+b)/2;draw()};
pair.onchange=view.onchange=show;row.oninput=draw;pair.value=Object.keys(report.comparisons).filter(k=>k.startsWith('H1-H')).sort().pop();view.value=Object.values(report.comparisons[pair.value].regions)[0].view;show();
</script></html>"""
    (out/'index.html').write_text(html,encoding='utf8')
