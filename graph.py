"""
LANtern — radar topology map generator.

A self-contained, responsive HTML "network radar": the router/gateway sits at
the centre emitting scanning pulses; every device orbits it as a node coloured
by trust (green known / amber new / red unknown). Click a node to open a
Digital Investigation Panel. Pure SVG + CSS/JS — no libraries, no CDN.
"""

from __future__ import annotations

import os
import json
import datetime
import html as _html

TRUST_COLOR = {"known": "#3ad07f", "new": "#ffb020", "unknown": "#ff2b3d"}
ICON = {
    "router": "\U0001F4E1", "pc": "\U0001F5A5", "laptop": "\U0001F4BB",
    "mobile": "\U0001F4F1", "printer": "\U0001F5A8", "tv": "\U0001F4FA",
    "camera": "\U0001F4F7", "iot": "\U0001F4A1", "unknown": "❓",
}


def _esc(s):
    return _html.escape(str(s), quote=True)


def _dev_dict(d):
    friendly = getattr(d, "friendly", "") or ""
    disp = friendly or (d.hostname if d.hostname else d.ip)
    return {
        "ip": d.ip, "mac": d.mac or "—", "vendor": d.vendor or "unknown",
        "host": d.hostname or "—", "type": d.dtype,
        "ports": ", ".join(str(p) for p in d.ports) or "none",
        "trust": getattr(d, "trust", "new"),
        "gw": bool(d.is_gateway),
        "first": getattr(d, "first_seen", "") or "—",
        "last": getattr(d, "last_seen", "") or "—",
        "name": friendly, "disp": disp,
    }


_TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>LANtern · network map</title>
<style>
  :root{--bg0:#04070f;--paper:#dbe4f0;--muted:#6b7688;--red:#ff2b3d;
        --green:#3ad07f;--amber:#ffb020;--cyan:#35e0ff;--gold:#c9a227;
        --glass:rgba(12,20,38,0.6);--brd:rgba(120,160,220,0.16);
        --mono:'Cascadia Code','JetBrains Mono',Consolas,monospace;--ui:'Segoe UI',system-ui,sans-serif;}
  *{box-sizing:border-box;}
  html,body{margin:0;height:100%;overflow:hidden;background:var(--bg0);color:var(--paper);font-family:var(--ui);}
  #net{position:fixed;inset:0;width:100vw;height:100vh;display:block;}
  .link{stroke:var(--cyan);stroke-width:1;opacity:.16;}
  .flow{stroke-width:1.4;stroke-dasharray:3 9;filter:url(#glow);opacity:.7;animation:flow 1.4s linear infinite;}
  @keyframes flow{to{stroke-dashoffset:-24;}}
  .scanline{fill:url(#scan);opacity:.5;}
  .node{cursor:pointer;opacity:0;animation:appear .55s ease-out both;}
  @keyframes appear{from{opacity:0}to{opacity:1}}
  .node .ring{fill:none;stroke-width:2;opacity:.9;}
  .node .disc{fill:#0a1120;stroke-width:1;}
  .node .ic{font-size:17px;}
  .node .lbl{fill:var(--paper);font-family:var(--ui);font-size:12px;font-weight:600;}
  .node .sub{fill:var(--muted);font-family:var(--mono);font-size:9px;}
  .node:hover .ring{opacity:1;stroke-width:3;}
  .hud{position:fixed;pointer-events:none;font-family:var(--mono);z-index:5;}
  #top{top:14px;left:16px;right:16px;display:flex;align-items:center;gap:14px;padding:9px 15px;
       background:var(--glass);border:1px solid var(--brd);border-radius:12px;
       backdrop-filter:blur(9px);-webkit-backdrop-filter:blur(9px);}
  #top .b{font-weight:800;letter-spacing:3px;color:var(--paper);}
  #top .gw{color:var(--muted);} #top .gw b{color:var(--gold);}
  #top .k{color:var(--green);}#top .n{color:var(--amber);}#top .u{color:var(--red);}
  #top .rec{margin-left:auto;color:var(--cyan);font-size:12px;display:flex;align-items:center;gap:6px;}
  #top .rec .blip{width:8px;height:8px;border-radius:50%;background:var(--cyan);box-shadow:0 0 8px var(--cyan);animation:blip 1.2s infinite;}
  @keyframes blip{0%,100%{opacity:1}50%{opacity:.2}}
  #panel{position:fixed;top:70px;right:16px;width:290px;background:var(--glass);
         border:1px solid var(--brd);border-radius:12px;padding:14px 16px;z-index:6;
         backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);display:none;
         font-family:var(--mono);font-size:12px;}
  #panel h3{margin:0 0 4px;font-family:var(--ui);font-size:15px;}
  #panel .row{display:flex;justify-content:space-between;gap:10px;padding:3px 0;border-bottom:1px solid rgba(120,160,220,.08);}
  #panel .row span:first-child{color:var(--muted);}
  #panel .row span:last-child{text-align:right;word-break:break-all;}
  #panel .tag{display:inline-block;padding:2px 8px;border-radius:6px;font-size:10px;font-weight:700;margin-bottom:8px;}
  #ticker{bottom:14px;left:16px;right:16px;padding:7px 13px;background:var(--glass);
          border:1px solid var(--brd);border-radius:10px;color:var(--muted);font-size:11px;
          white-space:nowrap;overflow:hidden;backdrop-filter:blur(9px);-webkit-backdrop-filter:blur(9px);}
</style></head><body>
<svg id="net" preserveAspectRatio="xMidYMid slice">
  <defs>
    <radialGradient id="vign" cx="50%" cy="46%" r="75%">
      <stop offset="0%" stop-color="#0a1526"/><stop offset="62%" stop-color="#060a14"/><stop offset="100%" stop-color="#04070f"/>
    </radialGradient>
    <pattern id="grid" width="42" height="42" patternUnits="userSpaceOnUse">
      <path d="M42 0H0V42" fill="none" stroke="#14243d" stroke-width="1"/></pattern>
    <linearGradient id="scan" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#35e0ff" stop-opacity="0"/>
      <stop offset="50%" stop-color="#35e0ff" stop-opacity=".22"/>
      <stop offset="100%" stop-color="#35e0ff" stop-opacity="0"/></linearGradient>
    <filter id="glow" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="2.6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  </defs>
  <g id="scene"></g>
</svg>
<div class="hud" id="top">
  <span class="b">&#128225; LANtern</span>
  <span class="gw">GATEWAY&nbsp;&raquo;&nbsp;<b>__GW__</b></span>
  <span><span class="k">__K__ trusted</span> &#183; <span class="n">__N__ new</span> &#183; <span class="u">__U__ unknown</span> / __TOTAL__ devices</span>
  <span class="rec"><span class="blip"></span>LIVE &#183; __DATE__</span>
</div>
<div id="panel"></div>
<div class="hud" id="ticker"><span id="tick"></span></div>
<script>
const GW = __GW_JS__;
const DEVS = __DEVS__;
const TC = {known:'#3ad07f', new:'#ffb020', unknown:'#ff2b3d'};
const IC = __ICON__;
const svg=document.getElementById('net'), scene=document.getElementById('scene'), panel=document.getElementById('panel');
function esc(s){return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
function short(s){s=String(s);return s.length>18?s.slice(0,17)+'…':s;}
let _s=99; function rnd(){_s=(_s*1103515245+12345)&0x7fffffff;return _s/0x7fffffff;}

function layout(){
  const W=innerWidth,H=innerHeight,cx=W/2,cy=H/2;
  svg.setAttribute('viewBox',`0 0 ${W} ${H}`); _s=99;
  const P=[];
  P.push(`<rect width="${W}" height="${H}" fill="url(#vign)"/>`);
  P.push(`<rect width="${W}" height="${H}" fill="url(#grid)" opacity=".5"/>`);
  P.push(`<rect class="scanline" x="0" width="${W}" height="70"><animate attributeName="y" from="-70" to="${H}" dur="7s" repeatCount="indefinite"/></rect>`);
  // concentric radar rings
  const maxR=Math.min(W,H)*0.46;
  for(let i=1;i<=4;i++){P.push(`<circle cx="${cx}" cy="${cy}" r="${(maxR*i/4).toFixed(0)}" fill="none" stroke="#173049" stroke-width="1" opacity=".5"/>`);}
  // sweeping radar beam
  P.push(`<g><line x1="${cx}" y1="${cy}" x2="${cx}" y2="${(cy-maxR).toFixed(0)}" stroke="#35e0ff" stroke-width="2" opacity=".35" filter="url(#glow)"><animateTransform attributeName="transform" type="rotate" from="0 ${cx} ${cy}" to="360 ${cx} ${cy}" dur="4s" repeatCount="indefinite"/></line></g>`);
  // discovery pulses from gateway
  for(let i=0;i<3;i++){P.push(`<circle cx="${cx}" cy="${cy}" r="30" fill="none" stroke="#35e0ff" stroke-width="1.5" opacity=".5"><animate attributeName="r" values="30;${maxR.toFixed(0)}" dur="3s" begin="${i}s" repeatCount="indefinite"/><animate attributeName="opacity" values=".5;0" dur="3s" begin="${i}s" repeatCount="indefinite"/></circle>`);}

  const n=DEVS.length;
  const rxO=Math.min(W*0.43,860), ryO=Math.min(H*0.43,400);
  // spread across as many rings as needed so nodes never crowd (~10 per ring)
  const rings = Math.max(1, Math.min(5, Math.ceil(n/10)));
  const fracs=[]; for(let i=0;i<rings;i++) fracs.push(rings===1?0.92:(0.42+0.58*i/(rings-1)));
  // outer rings (bigger circumference) hold proportionally more nodes
  const wsum=fracs.reduce((a,b)=>a+b,0);
  let counts=fracs.map(f=>Math.max(1,Math.round(n*f/wsum)));
  let diff=n-counts.reduce((a,b)=>a+b,0);
  for(let i=counts.length-1;diff!==0 && i>=0;i--){const s=diff>0?1:-1; if(counts[i]+s>=1){counts[i]+=s; diff-=s;}}
  const pos=[];
  for(let r=0;r<rings;r++){const rr=fracs[r], cnt=counts[r], ph=(r%2)*Math.PI/Math.max(1,cnt);
    for(let k=0;k<cnt;k++){const a=-Math.PI/2+ph+2*Math.PI*k/cnt;
      pos.push([cx+Math.cos(a)*rxO*rr, cy+Math.sin(a)*ryO*rr]);}}

  // connections + travelling data packets (device -> router)
  for(let i=0;i<n;i++){const [x,y]=pos[i],c=TC[DEVS[i].trust]||'#ffb020';
    P.push(`<line class="link" x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}"/>`);
    P.push(`<line class="flow" stroke="${c}" x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" style="animation-delay:${((i%7)*0.12).toFixed(2)}s"/>`);
    const pd=(1.6+(i%6)*0.22).toFixed(2), pdel=((i%9)*0.18).toFixed(2);
    P.push(`<circle r="2.6" fill="${c}" filter="url(#glow)"><animate attributeName="cx" from="${x.toFixed(1)}" to="${cx}" dur="${pd}s" begin="${pdel}s" repeatCount="indefinite"/><animate attributeName="cy" from="${y.toFixed(1)}" to="${cy}" dur="${pd}s" begin="${pdel}s" repeatCount="indefinite"/><animate attributeName="opacity" values="0;1;0" dur="${pd}s" begin="${pdel}s" repeatCount="indefinite"/></circle>`);}

  // centre router
  P.push(`<g>
    <circle cx="${cx}" cy="${cy}" r="46" fill="#c9a227" opacity=".16" filter="url(#glow)"><animate attributeName="opacity" values=".1;.3;.1" dur="2.4s" repeatCount="indefinite"/></circle>
    <circle cx="${cx}" cy="${cy}" r="56" fill="none" stroke="#c9a227" stroke-width="1.2" stroke-dasharray="6 8" opacity=".7"><animateTransform attributeName="transform" type="rotate" from="0 ${cx} ${cy}" to="360 ${cx} ${cy}" dur="16s" repeatCount="indefinite"/></circle>
    <circle cx="${cx}" cy="${cy}" r="34" fill="#12100a" stroke="#c9a227" stroke-width="2" filter="url(#glow)"/>
    <text x="${cx}" y="${cy}" dy="8" text-anchor="middle" font-size="24">&#128225;</text>
    <text x="${cx}" y="${cy+50}" text-anchor="middle" font-family="var(--mono)" font-size="11" fill="#c9a227">ROUTER</text>
    <text x="${cx}" y="${cy+64}" text-anchor="middle" font-family="var(--mono)" font-size="10" fill="#6b7688">${esc(GW)}</text>
  </g>`);

  // nodes
  for(let i=0;i<n;i++){const [x,y]=pos[i],d=DEVS[i],c=TC[d.trust]||'#ffb020';
    const inward=x>=cx?'end':'start', lx=x>=cx?x-24:x+24;
    const alert = d.trust==='unknown' ? `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="17" fill="none" stroke="#ff2b3d" stroke-width="1.5"><animate attributeName="r" values="16;32" dur="1.6s" repeatCount="indefinite"/><animate attributeName="opacity" values=".75;0" dur="1.6s" repeatCount="indefinite"/></circle>` : '';
    P.push(`<g class="node" data-i="${i}" style="animation-delay:${(i*0.04).toFixed(2)}s">
      ${alert}
      <circle class="ring" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="17" stroke="${c}"/>
      <circle class="disc" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="15" stroke="${c}"/>
      <text class="ic" x="${x.toFixed(1)}" y="${(y+5).toFixed(1)}" text-anchor="middle">${IC[d.type]||IC.unknown}</text>
      <text class="lbl" x="${lx.toFixed(1)}" y="${(y-1).toFixed(1)}" text-anchor="${inward}">${esc(short(d.disp))}</text>
      <text class="sub" x="${lx.toFixed(1)}" y="${(y+11).toFixed(1)}" text-anchor="${inward}">${esc(d.ip)} &#183; ${esc(d.type).toUpperCase()}</text>
    </g>`);}

  scene.innerHTML=P.join('');
  scene.querySelectorAll('.node').forEach(g=>g.addEventListener('click',()=>showPanel(DEVS[+g.dataset.i])));
}
function showPanel(d){
  const c=TC[d.trust]||'#ffb020';
  panel.style.display='block';
  panel.innerHTML=`<span class="tag" style="background:${c};color:#04070f">${d.trust.toUpperCase()}</span>
    <h3>${IC[d.type]||''} ${esc(d.disp)}</h3>
    <div class="row"><span>IP</span><span>${esc(d.ip)}</span></div>
    <div class="row"><span>MAC</span><span>${esc(d.mac)}</span></div>
    <div class="row"><span>Vendor</span><span>${esc(d.vendor)}</span></div>
    <div class="row"><span>Hostname</span><span>${esc(d.host)}</span></div>
    <div class="row"><span>Type</span><span>${esc(d.type)}</span></div>
    <div class="row"><span>Open ports</span><span>${esc(d.ports)}</span></div>
    <div class="row"><span>First seen</span><span>${esc(d.first)}</span></div>
    <div class="row"><span>Last seen</span><span>${esc(d.last)}</span></div>`;
}
layout(); addEventListener('resize',layout);

const K=__K__,N=__N__,U=__U__;
const lines=[">> lantern radar online",">> sweeping subnet ...",">> "+DEVS.length+" devices mapped",
  (U>0?">> <span style='color:#ff2b3d'>"+U+" unknown device(s) on your network</span>":">> <span style='color:#3ad07f'>no strangers — network clean</span>"),
  ">> click a node for the investigation panel"];
const el=document.getElementById('tick');let li=0,ci=0;
function type(){const l=lines[li];if(ci<=l.length){el.innerHTML=l.slice(0,ci)+"<span style='color:#35e0ff'>_</span>";ci++;setTimeout(type,20);}else{setTimeout(()=>{if(li<lines.length-1){li++;ci=0;type();}else el.innerHTML=l;},1400);}}
type();
</script></body></html>
"""


def build_html(devices, gateway, local_ip="", out_path=None):
    devs = [d for d in devices if not d.is_gateway]
    dd = [_dev_dict(d) for d in devs]
    k = sum(1 for d in devs if getattr(d, "trust", "new") == "known")
    n = sum(1 for d in devs if getattr(d, "trust", "new") == "new")
    u = sum(1 for d in devs if getattr(d, "trust", "new") == "unknown")

    html = (_TEMPLATE
            .replace("__DEVS__", json.dumps(dd).replace("<", "\\u003c"))
            .replace("__ICON__", json.dumps(ICON))
            .replace("__GW_JS__", json.dumps(gateway))
            .replace("__GW__", _esc(gateway))
            .replace("__K__", str(k)).replace("__N__", str(n)).replace("__U__", str(u))
            .replace("__TOTAL__", str(len(devs)))
            .replace("__DATE__", datetime.datetime.now().strftime("%H:%M &middot; %d-%m-%Y")))

    if out_path is None:
        here = os.path.dirname(os.path.abspath(__file__))
        out_dir = os.path.join(here, "reports")
        os.makedirs(out_dir, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        out_path = os.path.join(out_dir, f"lantern-{ts}.html")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(html)
    return out_path
