"""
The animated Gantt chart: a self-contained HTML page (canvas, no outside libraries). A time line sweeps across the
working days and each step's bar grows as its machine works on it; hover a bar for the order, its times and due
date (all steps of that order light up); switch rows between machines and orders; colour by customer or on time.
"""

from __future__ import annotations

import json

import numpy as np

PALETTE = [("#2a78d6", "#3987e5"), ("#eb6834", "#d95926"), ("#1baf7a", "#199e70"), ("#eda100", "#c98500"),
           ("#e87ba4", "#d55181"), ("#008300", "#008300"), ("#6250d6", "#9085e9"), ("#e34948", "#e66767")]
OTHER = ("#9b9a95", "#7d7c78")
LATE = ("#d03b3b", "#e66767")
ONTIME = ("#2a78d6", "#3987e5")


def payload(pb, start, mach, cal, customers=None, title=""):
    start, mach = np.asarray(start), np.asarray(mach)
    end = start + pb.dur
    fin = np.array([int(end[o].max()) if len(o) else 0 for o in pb.job_ops])
    late = fin > pb.due
    cust = list(customers) if customers is not None else [""] * pb.J
    order = list(dict.fromkeys(cust))
    col = {c: (PALETTE[i] if i < 8 else OTHER) for i, c in enumerate(order)}
    horizon = int(max(end.max(initial=0), 1))
    days = []
    for d in range(int(np.ceil(horizon / cal.per_day)) + 1):
        day = cal.nth_day(d)
        days.append(day.strftime("%a %d %b"))
    steps = []
    for o in range(pb.O):
        j = int(pb.job_of[o])
        steps.append([int(start[o]), int(end[o]), int(mach[o]), j, pb.op_labels[o]])
    fmt = "%a %d %b %H:%M"
    return {
        "title": title, "per_day": cal.per_day, "days": days, "horizon": horizon,
        "machines": list(pb.machine_names), "orders": list(pb.job_names), "steps": steps,
        "due": [int(x) if x < (1 << 39) else -1 for x in pb.due], "finish": fin.tolist(), "late": late.tolist(),
        "cust": cust, "colCust": [list(col[c]) for c in cust],
        "legend": [[c, list(col[c])] for c in order if c],
        "startTxt": [cal.to_datetime(s).strftime(fmt) for s in start],
        "endTxt": [cal.to_datetime(e, closing=True).strftime(fmt) for e in end],
        "dueTxt": [cal.to_datetime(d, closing=True).strftime("%a %d %b") if d < (1 << 39) else "" for d in pb.due],
        "frozen": [int(o) for o in pb.frozen],
        "down": [[int(m), int(a), int(b)] for (m, a, b) in pb.downtime],
    }


def html(pb, start, mach, cal, customers=None, height=560, dark=False, autoplay=True, seconds=14.0, title="",
         rows="machines"):
    data = payload(pb, start, mach, cal, customers, title)
    data.update({"dark": bool(dark), "autoplay": bool(autoplay), "seconds": float(seconds), "rows": rows})
    js = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")        # names cannot end the script
    return PAGE.replace("__H__", str(int(height))).replace("__DATA__", js)


PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#fcfcfb;--panel:#f3f2ef;--ink:#0b0b0b;--ink2:#52514e;--muted:#8a8984;--line:#e2e0da;--grid:#efede8;--accent:#2a78d6;--down:#c9c6be}
.dark{--bg:#1a1a19;--panel:#242422;--ink:#f0efec;--ink2:#c3c2b7;--muted:#8f8e88;--line:#3a3936;--grid:#2a2a28;--accent:#3987e5;--down:#4a4945}
html,body{margin:0;background:var(--bg);color:var(--ink);font:13px/1.35 "Source Sans Pro","Segoe UI",system-ui,sans-serif}
#wrap{height:__H__px;display:flex;flex-direction:column;border:1px solid var(--line);border-radius:10px;overflow:hidden}
#stage{position:relative;flex:1;min-height:0}
canvas{display:block;width:100%;height:100%}
#tip{position:absolute;pointer-events:none;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:7px 9px;font-size:12px;display:none;max-width:280px;box-shadow:0 4px 14px rgba(0,0,0,.18)}
#tip b{display:block;margin-bottom:2px}
#bar{display:flex;align-items:center;gap:8px;padding:8px 10px;border-top:1px solid var(--line);background:var(--panel);flex-wrap:wrap}
button,select{font:inherit;color:var(--ink);background:var(--bg);border:1px solid var(--line);border-radius:7px;padding:4px 10px;cursor:pointer}
button:hover,select:hover{border-color:var(--accent)}
button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
#scrub{flex:1;min-width:120px;accent-color:var(--accent)}
#now{min-width:150px;color:var(--ink2);font-variant-numeric:tabular-nums}
#legend{display:flex;gap:12px;flex-wrap:wrap;padding:6px 10px;font-size:12px;color:var(--ink2);border-bottom:1px solid var(--line)}
#legend span{display:inline-flex;align-items:center;gap:5px}#legend i{width:11px;height:11px;border-radius:3px;display:inline-block}
</style></head><body><div id="wrap"><div id="legend"></div>
<div id="stage"><canvas id="c" aria-label="Gantt chart of the plan"></canvas><div id="tip"></div></div>
<div id="bar"><button id="play" aria-label="Play or pause">⏸ Pause</button>
<input id="scrub" type="range" min="0" max="1000" value="0" aria-label="Time"><span id="now"></span>
<select id="rows" aria-label="Rows"><option value="machines">Rows: machines</option><option value="orders">Rows: orders</option></select>
<select id="color" aria-label="Colour"><option value="cust">Colour: customer</option><option value="late">Colour: on time / late</option></select>
</div></div>
<script>
const D=__DATA__;if(D.dark)document.documentElement.classList.add('dark');
const $=id=>document.getElementById(id),cv=$('c'),ctx=cv.getContext('2d'),stage=$('stage');
const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
let T=D.autoplay?0:D.horizon,playing=D.autoplay,rows=D.rows,color='cust',hover=-1,last=performance.now();
$('rows').value=rows;
const pick=c=>D.dark?c[1]:c[0];
const LATE=['#d03b3b','#e66767'],ONTIME=['#2a78d6','#3987e5'];
function legend(){const el=$('legend');if(color==='late'){el.innerHTML=`<span><i style="background:${pick(ONTIME)}"></i>on time</span><span><i style="background:${pick(LATE)}"></i>late</span>`;}
 else el.innerHTML=D.legend.map(([n,c])=>`<span><i style="background:${pick(c)}"></i>${n.replace(/&/g,'&amp;').replace(/</g,'&lt;')}</span>`).join('');
 if(D.down.length)el.innerHTML+=`<span><i style="background:${css('--down')}"></i>machine down</span>`;}
legend();
function lay(){const r=stage.getBoundingClientRect(),d=Math.min(devicePixelRatio||1,2);cv.width=r.width*d;cv.height=r.height*d;ctx.setTransform(d,0,0,d,0,0);return r;}
function rowsList(){return rows==='machines'?D.machines:D.orders;}
function rowOf(s){return rows==='machines'?s[2]:s[3];}
let geo=null;
function draw(){
 const r=lay(),W=r.width,H=r.height,L=Math.min(150,Math.max(90,W*0.16)),top=26,bot=6,R=rowsList(),n=R.length;
 const rh=Math.max(6,(H-top-bot)/n),x=t=>L+(W-L-12)*t/D.horizon;
 geo={L,top,rh,x,W,H};
 ctx.fillStyle=css('--bg');ctx.fillRect(0,0,W,H);
 ctx.font='11px "Segoe UI",system-ui,sans-serif';ctx.textBaseline='middle';
 // days
 for(let d=0;d<D.days.length;d++){const xa=x(d*D.per_day);if(xa>W)break;
  ctx.fillStyle=d%2?css('--grid'):css('--bg');ctx.fillRect(xa,top,x((d+1)*D.per_day)-xa,H-top-bot);
  ctx.fillStyle=css('--muted');const lab=D.days[d];if(x((d+1)*D.per_day)-xa>ctx.measureText(lab).width+6)ctx.fillText(lab,xa+4,13);}
 // labels
 ctx.textAlign='right';
 for(let i=0;i<n;i++){const y=top+i*rh;if(rh>=9){ctx.fillStyle=css('--ink2');ctx.fillText(R[i].length>22?R[i].slice(0,21)+'…':R[i],L-8,y+rh/2);}
  ctx.strokeStyle=css('--line');ctx.lineWidth=.5;ctx.beginPath();ctx.moveTo(L,y+rh);ctx.lineTo(W,y+rh);ctx.stroke();}
 ctx.textAlign='left';
 // downtime
 if(rows==='machines')for(const [m,a,b] of D.down){ctx.fillStyle=css('--down');ctx.fillRect(x(a),top+m*rh+1,Math.max(1,x(b)-x(a)),rh-2);}
 // due marks in order view
 if(rows==='orders')for(let j=0;j<n;j++){if(D.due[j]<0)continue;const xd=x(Math.min(D.due[j],D.horizon));ctx.strokeStyle=css('--muted');ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(xd,top+j*rh+1);ctx.lineTo(xd,top+(j+1)*rh-1);ctx.stroke();}
 // bars
 const hj=hover>=0?D.steps[hover][3]:-1;
 for(let o=0;o<D.steps.length;o++){const s=D.steps[o];if(s[0]>=T||s[1]===s[0])continue;
  const e=Math.min(s[1],T),y=top+rowOf(s)*rh,pad=Math.min(2,rh*.15);
  let c=color==='cust'?pick(D.colCust[s[3]]):(D.late[s[3]]?pick(LATE):pick(ONTIME));
  ctx.globalAlpha=hj>=0&&s[3]!==hj?0.28:1;ctx.fillStyle=c;
  const w=Math.max(1,x(e)-x(s[0]));ctx.beginPath();ctx.roundRect?ctx.roundRect(x(s[0]),y+pad,w,rh-2*pad,Math.min(3,rh/4)):ctx.rect(x(s[0]),y+pad,w,rh-2*pad);ctx.fill();
  if(D.frozen.includes(o)){ctx.strokeStyle=css('--ink2');ctx.lineWidth=1;ctx.stroke();}
  ctx.globalAlpha=1;
  if(rh>=14&&w>34){ctx.fillStyle='#fff';const t=rows==='machines'?D.orders[s[3]]:s[4];ctx.save();ctx.beginPath();ctx.rect(x(s[0]),y,w,rh);ctx.clip();ctx.fillText(t,x(s[0])+4,y+rh/2);ctx.restore();}}
 // time line
 if(T<D.horizon){ctx.strokeStyle=css('--accent');ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(x(T),top-4);ctx.lineTo(x(T),H-bot);ctx.stroke();}
}
function fmt(t){const d=Math.floor(t/D.per_day),m=Math.round(t-d*D.per_day);return (D.days[d]||'')+` · ${Math.floor(m/60)}h${String(m%60).padStart(2,'0')} into the shift`;}
function frame(now){const dt=Math.min(.1,(now-last)/1000);last=now;
 if(playing){T=Math.min(D.horizon,T+dt*D.horizon/D.seconds);if(T>=D.horizon){playing=false;$('play').textContent='▶ Play';}}
 $('scrub').value=String(Math.round(1000*T/D.horizon));$('now').textContent=T>=D.horizon?`All done: ${fmt(D.horizon)}`:fmt(T);
 draw();requestAnimationFrame(frame);}
stage.addEventListener('mousemove',ev=>{if(!geo)return;const r=stage.getBoundingClientRect(),mx=ev.clientX-r.left,my=ev.clientY-r.top;
 const row=Math.floor((my-geo.top)/geo.rh),t=(mx-geo.L)/(geo.W-geo.L-12)*D.horizon;hover=-1;
 for(let o=0;o<D.steps.length;o++){const s=D.steps[o];if(rowOf(s)===row&&t>=s[0]&&t<=s[1]&&s[0]<T){hover=o;break;}}
 const tip=$('tip');if(hover<0){tip.style.display='none';return;}const s=D.steps[hover],j=s[3];
 tip.innerHTML=`<b>${D.orders[j].replace(/</g,'&lt;')}${D.cust[j]?' · '+D.cust[j].replace(/</g,'&lt;'):''}</b>${s[4].replace(/</g,'&lt;')} on ${D.machines[s[2]].replace(/</g,'&lt;')}<br>${D.startTxt[hover]} → ${D.endTxt[hover]}`+
  (D.due[j]>=0?`<br>Due ${D.dueTxt[j]}: ${D.late[j]?'⚠️ late':'✅ on time'}`:'')+(D.frozen.includes(hover)?'<br>already started: stays as it is':'');
 tip.style.display='block';tip.style.left=Math.min(mx+14,r.width-290)+'px';tip.style.top=Math.min(my+14,r.height-90)+'px';});
stage.addEventListener('mouseleave',()=>{hover=-1;$('tip').style.display='none';});
$('play').onclick=()=>{if(!playing&&T>=D.horizon)T=0;playing=!playing;$('play').textContent=playing?'⏸ Pause':'▶ Play';};
$('scrub').oninput=ev=>{playing=false;$('play').textContent='▶ Play';T=D.horizon*(+ev.target.value)/1000;};
$('rows').onchange=ev=>{rows=ev.target.value;};
$('color').onchange=ev=>{color=ev.target.value;legend();};
document.addEventListener('keydown',ev=>{if(ev.key===' '){ev.preventDefault();$('play').click();}});
if(!playing)$('play').textContent='▶ Play';
requestAnimationFrame(frame);
</script></body></html>"""
