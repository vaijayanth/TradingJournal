"""Render an option-scan JSON (scan.py --json) as one styled HTML page in the TradeIQ design system (light/dark tokens, sortable and filterable tables).
Usage: python option-scan/render_html.py <scan.json> <out.html>   Read-only; places nothing."""
import json
import sys

PAGE = r'''<title>Option Scan</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600;700&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap">
<style>
:root{--bg:#F3F5F8;--surface:#FFFFFF;--surface-2:#ECEFF3;--border:#DCE1E8;--text-primary:#10151C;--text-secondary:#566070;--text-muted:#6F7A8B;--accent:#2359D6;--accent-soft:#E7EEFC;--green:#0E8F62;--green-soft:#E3F5EC;--red:#C62E3C;--red-soft:#FBE7E8;--amber:#B7701B;--amber-soft:#FBF0DF;--font-ui:'IBM Plex Sans',-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;--font-mono:'IBM Plex Mono',ui-monospace,'SF Mono',Consolas,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#090B10;--surface:#10141C;--surface-2:#161C26;--border:#232B38;--text-primary:#E7ECF4;--text-secondary:#A3AEC0;--text-muted:#7A8598;--accent:#4C86FF;--accent-soft:rgba(76,134,255,.12);--green:#2BB583;--green-soft:rgba(43,181,131,.12);--red:#E0505F;--red-soft:rgba(224,80,95,.12);--amber:#E0A23D;--amber-soft:rgba(224,162,61,.12);color-scheme:dark}}
:root[data-theme="dark"]{--bg:#090B10;--surface:#10141C;--surface-2:#161C26;--border:#232B38;--text-primary:#E7ECF4;--text-secondary:#A3AEC0;--text-muted:#7A8598;--accent:#4C86FF;--accent-soft:rgba(76,134,255,.12);--green:#2BB583;--green-soft:rgba(43,181,131,.12);--red:#E0505F;--red-soft:rgba(224,80,95,.12);--amber:#E0A23D;--amber-soft:rgba(224,162,61,.12);color-scheme:dark}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text-primary);font:13px/19px var(--font-ui);padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));padding-block:20px}
.wrap{max-width:1180px;margin:0 auto;display:flex;flex-direction:column;gap:14px}
h1{font:700 22px/28px var(--font-ui);margin:0}h2{font:600 15px/20px var(--font-ui);margin:0}.sub{color:var(--text-muted);font-size:12px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.k{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:12px 14px;min-width:0}.k .l{font:600 11px var(--font-ui);letter-spacing:.04em;text-transform:uppercase;color:var(--text-muted)}.k .v{font:700 22px/28px var(--font-mono);margin-top:2px}.red{color:var(--red)}.amb{color:var(--amber)}.grn{color:var(--green)}
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:14px 16px;min-width:0}.head{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px}.head h2{margin-right:auto}
.chips{display:flex;gap:6px;flex-wrap:wrap}.chip{border:1px solid var(--border);background:var(--surface);color:var(--text-secondary);font:500 12px var(--font-ui);padding:4px 12px;border-radius:20px;cursor:pointer}.chip[aria-pressed=true]{background:var(--accent-soft);color:var(--accent);border-color:var(--accent)}.chip:focus-visible,th button:focus-visible,select:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.tw{overflow-x:auto;border:1px solid var(--border);border-radius:6px}table{border-collapse:collapse;width:100%;min-width:560px}
th{background:var(--surface-2);text-align:left;padding:0;border-bottom:1px solid var(--border);position:sticky;top:0}th button{all:unset;cursor:pointer;display:block;width:100%;box-sizing:border-box;padding:7px 10px;font:600 11px var(--font-ui);letter-spacing:.04em;text-transform:uppercase;color:var(--text-muted)}th button[data-dir]::after{content:attr(data-dir);margin-left:4px;color:var(--accent)}
td{padding:7px 10px;border-bottom:1px solid var(--border);color:var(--text-secondary);font-size:12px;vertical-align:top}tr:last-child td{border-bottom:0}tr:hover td{background:var(--surface-2)}td.n{font-family:var(--font-mono);font-variant-numeric:tabular-nums;text-align:right;white-space:nowrap}.nm{font-weight:600;color:var(--text-primary)}
.b{display:inline-block;font:600 10px/15px var(--font-ui);letter-spacing:.04em;text-transform:uppercase;padding:1px 7px;border-radius:3px;white-space:nowrap}.b.r{background:var(--red-soft);color:var(--red)}.b.a{background:var(--amber-soft);color:var(--amber)}.b.g{background:var(--green-soft);color:var(--green)}.b.i{background:var(--accent-soft);color:var(--accent)}.b.m{background:var(--surface-2);color:var(--text-muted)}
.acts{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}.ac{background:var(--surface);border:1px solid var(--border);border-top:3px solid var(--accent);border-radius:10px;padding:14px 16px;min-width:0}.ac h3{margin:0 0 8px;font:600 13px var(--font-ui);color:var(--text-primary);display:flex;justify-content:space-between}.ac ol{list-style:none;margin:0;padding:0;counter-reset:n}.ac li{counter-increment:n;display:grid;grid-template-columns:22px 1fr;gap:8px;padding:9px 0;border-top:1px solid var(--border)}.ac li:first-child{border-top:0}.ac li::before{content:counter(n);width:20px;height:20px;border-radius:50%;background:var(--accent-soft);color:var(--accent);font:600 11px/20px var(--font-mono);text-align:center}.ac .t{font:600 13px var(--font-mono);color:var(--text-primary)}.ac .d{font-size:12px;color:var(--text-secondary);margin-top:2px}.ac .w{font-size:11px;color:var(--text-muted);margin-top:3px}
.tabs{display:flex;gap:6px;flex-wrap:wrap}.empty{color:var(--text-muted);padding:14px}select{background:var(--surface);color:var(--text-primary);border:1px solid var(--border);border-radius:6px;padding:4px 8px;font:12px var(--font-ui)}
</style>
<div class="wrap">
<div><h1>Option Scan</h1><div class="sub" id="meta"></div></div>
<div class="kpis" id="kpis"></div>
<div><h2 style="margin:0 0 8px">Your actions</h2><div class="acts" id="acts"></div></div>
<div class="card"><div class="head"><h2>F&amp;O ban</h2><span class="sub" id="bansub"></span></div><div class="tw"><table id="ban"></table></div></div>
<div class="card"><div class="head"><h2>Positions: what to do</h2><div class="tabs" id="btabs" role="group" aria-label="Broker"></div><div class="chips" id="ufilt" role="group" aria-label="Urgency"></div></div><div class="tw"><table id="pos"></table></div><div class="sub" id="possub" style="margin-top:6px"></div></div>
<div class="card"><div class="head"><h2>Heikin-Ashi signals</h2><div class="chips" id="sfilt" role="group" aria-label="Signal type"></div><label class="sub" for="side">Idea</label><select id="side"><option value="">All</option><option>BPS</option><option>CS</option></select><label class="sub" for="own">Positions</label><select id="own"><option value="">All</option><option value="held">With open legs</option><option value="free">No open legs</option></select></div><div class="tw"><table id="sig"></table></div><div class="sub" id="sigsub" style="margin-top:6px"></div></div>
</div>
<script id="scan" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('scan').textContent);
const $=id=>document.getElementById(id),esc=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const WHEN=['NOW','TODAY','PLAN','HOLD'],WCLS=['r','a','i','m'];
const sort={};function table(el,cols,rows,key){const s=sort[key]||{};let r=rows.slice();if(s.c!=null){const c=cols[s.c];r.sort((a,b)=>{const x=c.v(a),y=c.v(b);return (typeof x==='number'&&typeof y==='number'?x-y:String(x).localeCompare(String(y)))*(s.d==='▲'?1:-1)})}
 el.innerHTML='<thead><tr>'+cols.map((c,i)=>`<th><button type="button" data-i="${i}" ${s.c===i?`data-dir="${s.d}"`:''}>${c.h}</button></th>`).join('')+'</tr></thead><tbody>'+(r.length?r.map(x=>'<tr>'+cols.map(c=>`<td class="${c.n?'n':''}">${c.f?c.f(x):esc(c.v(x))}</td>`).join('')+'</tr>').join(''):`<tr><td colspan="${cols.length}" class="empty">Nothing here.</td></tr>`)+'</tbody>';
 el.querySelectorAll('th button').forEach(b=>b.onclick=()=>{const i=+b.dataset.i;const cur=sort[key]||{};sort[key]={c:i,d:cur.c===i&&cur.d==='▲'?'▼':'▲'};table(el,cols,rows,key)})}
function chips(el,opts,get,set){el.innerHTML=opts.map(o=>`<button type="button" class="chip" aria-pressed="${get()===o[0]}" data-v="${o[0]}">${o[1]}</button>`).join('');el.querySelectorAll('button').forEach(b=>b.onclick=()=>{set(b.dataset.v);chips(el,opts,get,set)})}
$('meta').textContent=D.at.replace('T',' ').slice(0,16)+' IST · market '+(D.market_open?'open':'closed')+' · last completed session '+D.stats.want+' · '+D.live_src;
const nb=D.ban.symbols||[],cnt=b=>D.actions[b].length,now=b=>D.actions[b].filter(a=>a.urgency===0).length;
const BN={ND:'ND (Dhan)',AZ:'AZ (Zerodha)',DI:'DI (ICICI)'},APP={ND:'Dhan app',AZ:'Kite app',DI:'ICICIdirect'};
$('acts').innerHTML=['ND','AZ','DI'].map(b=>{const rk=a=>/F&O ban/.test(a.action)?0:/Book profit|Spread profit|2x|60%/.test(a.action)?1:2+a.urgency;const L=D.actions[b].slice().sort((x,y)=>rk(x)-rk(y));const top=L.slice(0,4);if(!L.length)return '';
return `<div class="ac"><h3>${BN[b]}<span class="b ${L.some(a=>a.urgency===0)?'r':'a'}">${L.length} legs</span></h3><ol>${top.map(a=>`<li><div><div class="t">${esc(a.leg)}</div><div class="d">${esc(a.action)}</div><div class="w"><span class="b ${WCLS[a.urgency]}">${WHEN[a.urgency]}</span> in the ${APP[b]}</div></div></li>`).join('')}</ol>${L.length>4?`<div class="sub" style="margin-top:6px">+${L.length-4} more in the table below</div>`:''}</div>`}).join('');
$('kpis').innerHTML=[['Instruments scored',Object.keys(D.res).length,''],['F&O ban',nb.length,nb.length?'red':''],['ND legs to act on',cnt('ND'),cnt('ND')?'amb':''],['AZ legs to act on',cnt('AZ'),cnt('AZ')?'amb':''],['DI legs to act on',cnt('DI'),cnt('DI')?'amb':''],['Close NOW (all)',now('ND')+now('AZ')+now('DI'),'red']].map(k=>`<div class="k"><div class="l">${k[0]}</div><div class="v ${k[2]}">${k[1]}</div></div>`).join('');
const held={};for(const b of ['ND','AZ','DI'])for(const a of D.actions[b]){const s=a.leg.split(' ')[0];(held[s]=held[s]||new Set()).add(b)}
$('bansub').textContent='list for '+(D.ban.trade_date||'?')+(D.ban.ok===false?' (could not be fetched)':'');
table($('ban'),[{h:'Stock',v:r=>r,f:r=>`<span class="nm red">${esc(r)}</span>`},{h:'Open legs needing action',v:r=>[...(held[r]||[])].join(' ')||'none'},{h:'Action',v:r=>held[r]?'Close in the broker app':'No position',f:r=>held[r]?'<span class="b r">Close</span> only reducing trades are allowed':'No position'}],nb,'ban');
let br='AZ',uf='all';const BT=[['ND','ND (Dhan)'],['AZ','AZ (Zerodha)'],['DI','DI (ICICI)']];
function drawPos(){chips($('btabs'),BT,()=>br,v=>{br=v;drawPos()});chips($('ufilt'),[['all','All'],['0','Now'],['1','Today'],['2','Plan']],()=>uf,v=>{uf=v;drawPos()});
 const rows=D.actions[br].filter(a=>uf==='all'||String(a.urgency)===uf);
 table($('pos'),[{h:'When',v:a=>a.urgency,f:a=>`<span class="b ${WCLS[a.urgency]}">${WHEN[a.urgency]}</span>`},{h:'Leg',v:a=>a.leg,f:a=>`<span class="nm">${esc(a.leg)}</span>`},{h:'Side',v:a=>a.side},{h:'Action',v:a=>a.action,f:a=>`<b style="color:var(--text-primary)">${esc(a.action)}</b>`}],rows,'pos');
 $('possub').textContent=BT.find(b=>b[0]===br)[1]+' · '+rows.length+' legs'+(br==='AZ'?' · repriced from the last refresh':' · from the last refresh, prices not live')}
drawPos();
const S=[];for(const [k,r] of Object.entries(D.res)){const own=[...(held[k]||[])].join(' ');if(r.flip)S.push({s:k,t:'Flip',d:r.flip.colour+' flip'+(r.flip.clean?'':' (wick)'),a:r.flip.age,idea:r.flip.side+(r.flip.clean?' '+r.flip.size:''),clean:r.flip.clean,own});
 if(r.ema_cross)S.push({s:k,t:'21 EMA',d:'crossed '+r.ema_cross.dir,a:r.ema_cross.age,idea:r.ema_cross.side,clean:true,own});
 for(const l of r.levels)S.push({s:k,t:'Level',d:l.state+' '+l.level+' '+l.at+' ('+l.dist_pct+'%)',a:0,idea:l.side,clean:true,own})}
let st='all';
function drawSig(){chips($('sfilt'),[['all','All'],['Flip','Flip'],['21 EMA','21 EMA'],['Level','Level']],()=>st,v=>{st=v;drawSig()});
 const side=$('side').value,own=$('own').value;let rows=S.filter(x=>(st==='all'||x.t===st)&&(!side||x.idea.startsWith(side))&&(own===''||(own==='held')===!!x.own)&&x.clean);
 table($('sig'),[{h:'Stock',v:x=>x.s,f:x=>`<span class="nm ${nb.includes(x.s)?'red':''}">${esc(x.s)}</span>`},{h:'Signal',v:x=>x.t,f:x=>`<span class="b ${x.t==='Flip'?'g':x.t==='Level'?'a':'i'}">${x.t}</span>`},{h:'Detail',v:x=>x.d},{h:'Age',v:x=>x.a,n:1,f:x=>x.a===0?'latest':x.a+' bar'+(x.a>1?'s':'')+' ago'},{h:'Idea',v:x=>x.idea,f:x=>`<span class="b ${x.idea.startsWith('BPS')?'g':'r'}">${esc(x.idea)}</span>`},{h:'Open legs',v:x=>x.own||'-'}],rows,'sig');
 $('sigsub').textContent=rows.length+' clean signals shown of '+S.length+' (flips with a wick are hidden). Signals are information: the backtests show no edge in the cross or level filters.'}
$('side').onchange=drawSig;$('own').onchange=drawSig;drawSig();
</script>'''

def main(src, out):
    d = json.load(open(src))
    keep = {k: d[k] for k in ("at", "market_open", "stats", "live_src", "ban", "res", "actions")}
    keep["res"] = {k: {"flip": v.get("flip"), "ema_cross": v.get("ema_cross"), "levels": v.get("levels", [])} for k, v in d["res"].items()}
    open(out, "w", encoding="utf-8").write(PAGE.replace("__DATA__", json.dumps(keep, separators=(",", ":")).replace("</", "<\\/")))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
