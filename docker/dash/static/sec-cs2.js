/* CS2 section of the one page (own scope: nothing leaks into the other sections) */
(() => {
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const mapName=m=>(m||'').replace('de_','').replace(/^./,c=>c.toUpperCase());
const img=m=>`url(maps/${m}.jpg)`;
const f1=v=>v==null?'-':v;
let known=new Set(['de_ancient','de_anubis','de_mirage','de_inferno','de_nuke','de_overpass','de_vertigo','de_dust2','de_train']);
const bg=m=>known.has(m)?`style="background-image:${img(m)}"`:'';
const modeName=m=>({competitive:'Competitive',premier:'Premier',wingman:'Wingman'}[m]||m||'');
function hero(d){
  const l=d.live,last=d.matches[0];
  const live=l&&l.map&&l.map_phase&&l.map_phase!=='gameover'&&l.mode;
  const m=live?l.map:last&&last.map;
  const h=$('hero');h.style.backgroundImage=m&&known.has(m)?img(m):'';
  const ms=(l&&l.match_stats)||{};
  h.innerHTML=`<div class="top"><span></span><span class="pill ${live?'live':''}">${live?'Live match':'Idle'}</span></div>
  <div class="dim small" style="color:#fff;opacity:.7">Counter-Strike 2</div>
  ${live?`<div class="score">${l.score_us} : ${l.score_them}</div><div class="meta"><span>${esc(mapName(l.map))}</span><span>${esc(modeName(l.mode))}</span><span>Round ${l.round}</span><span>${esc(l.round_phase||'')}</span></div>
   <div class="livebox"><div>Kills<b>${ms.kills??0}</b></div><div>Deaths<b>${ms.deaths??0}</b></div><div>Assists<b>${ms.assists??0}</b></div><div>Health<b>${l.health??'-'}</b></div><div>Money<b>$${l.money??0}</b></div></div>`
  :last?`<div class="score ${last.result==='win'?'w':last.result==='loss'?'l':''}">${last.score_us} : ${last.score_them}</div><div class="meta"><span>Last match: ${esc(mapName(last.map))}</span><span>${esc(modeName(last.mode))}</span><span>${new Date(last.started_at*1000).toLocaleDateString('en-GB')}</span></div>`
  :'<div class="score">No matches yet</div><div class="meta">Play a match with the game-state config installed.</div>'}`;
}
function tiles(d){
  const t=d.totals;if(!t){$('tiles').innerHTML='';return}
  const tile=(l,v,s)=>`<div class="tile"><div class="lbl">${l}</div><div class="v">${f1(v)}</div><div class="s">${s||'&nbsp;'}</div></div>`;
  const wr=t.matches?Math.round(100*t.wins/t.matches):null;
  $('tiles').innerHTML=tile('Matches',t.matches,`${t.wins}W ${t.losses}L`)+tile('Win rate',wr!=null?wr+'%':null)+tile('K/D',t.kd,`${t.kills} kills / ${t.deaths} deaths`)+tile('Headshots',t.hs!=null?t.hs+'%':null)+tile('ADR',t.adr,'needs demos')+tile('Rating',t.rating,'needs demos');
  $('streak').textContent=d.streak?`${d.streak.n} ${d.streak.kind} streak`:'';
}
function form(d){
  $('form').innerHTML=d.matches.slice(0,15).map(m=>`<i class="${m.result}" title="${esc(mapName(m.map))} ${m.score_us}:${m.score_them}">${m.result==='win'?'W':m.result==='loss'?'L':'T'}</i>`).join('')||'<span class="dim small">No matches yet.</span>';
  const pts=d.matches.slice(0,30).reverse().filter(m=>m.kills!=null&&m.deaths);
  const svg=$('chart');
  if(pts.length<2){svg.innerHTML='<text x="10" y="80" fill="currentColor" fill-opacity=".6" font-size="14">Needs at least two matches with stats.</text>';return}
  const kd=pts.map(m=>m.kills/m.deaths),mx=Math.max(1.6,...kd),X=i=>10+i*(580/(pts.length-1)),Y=v=>140-(v/mx)*125;
  svg.innerHTML=`<line x1="0" x2="600" y1="${Y(1)}" y2="${Y(1)}" stroke="currentColor" stroke-opacity=".2" stroke-dasharray="4 5"/><path d="M${kd.map((v,i)=>X(i)+','+Y(v)).join(' L')}" fill="none" stroke="var(--acc)" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>`+kd.map((v,i)=>`<circle cx="${X(i)}" cy="${Y(v)}" r="4.5" fill="${pts[i].result==='win'?'#7bd3a0':'#f08a8a'}"><title>${mapName(pts[i].map)} ${v.toFixed(2)}</title></circle>`).join('');
}
function rounds(d){
  const s=d.sides,r=d.rounds||{};
  const side=(k,l)=>{const x=s[k];if(!x)return '';const p=Math.round(100*x.won/x.rounds);return `<div class="side ${k.toLowerCase()}"><div class="h"><span>${l}</span><span>${p}% won - ${x.won}/${x.rounds}</span></div><div class="meter"><i style="width:${p}%"></i></div></div>`};
  $('sides').innerHTML=side('CT','Counter-Terrorist side')+side('T','Terrorist side')||'<span class="dim small">No round data yet.</span>';
  if(!r.n){$('rstats').innerHTML='';return}
  const st=(l,v)=>`<div class="stat"><div class="lbl">${l}</div><div class="val">${f1(v)}</div></div>`;
  $('rstats').innerHTML=st('Rounds played',r.n)+st('Kills / round',(r.kills/r.n).toFixed(2))+st('Survival',Math.round(100*(1-r.deaths/r.n))+'%')+st('Bomb plants / defuses',`${r.plants||0} / ${r.defuses||0}`)+(r.equip!=null&&!isNaN(r.equip)?st('Avg. equipment','$'+f1(r.equip)):'');
}
function maps(d){
  $('maps').innerHTML=d.maps.map(m=>{const wr=Math.round(100*m.wins/m.matches);return `<div class="mapc" ${bg(m.map)}><b>${esc(mapName(m.map))}</b><div class="r">${m.wins}W ${m.losses}L - K/D ${f1(m.kd)}</div><div class="meter"><i style="width:${wr}%"></i></div></div>`}).join('')||'<span class="dim small">No maps yet.</span>';
}
function list(d){
  $('list').innerHTML=d.matches.map(m=>`<div class="mrow" data-id="${m.id}"><div class="th" ${bg(m.map)}></div><div class="nm"><b>${esc(mapName(m.map))}</b><small>${esc(modeName(m.mode))} - ${new Date(m.started_at*1000).toLocaleDateString('en-GB')}</small></div><div class="kda">${f1(m.kills)} / ${f1(m.deaths)} / ${f1(m.assists)}${m.adr?'<br>ADR '+Math.round(m.adr):''}</div><div class="sc ${m.result==='win'?'w':m.result==='loss'?'l':''}">${m.score_us}:${m.score_them}</div></div><div class="rounds" id="r${m.id}"></div>`).join('')||'<span class="dim small">No matches yet.</span>';
}
$('list').onclick=async e=>{
  const r=e.target.closest('.mrow');if(!r)return;const box=$('r'+r.dataset.id);
  if(box.classList.toggle('on')&&!box.dataset.done){
    const d=await fetch('api/cs2/match?id='+r.dataset.id).then(x=>x.json());box.dataset.done=1;
    box.innerHTML=d.rounds.length?`<div class="rb">${d.rounds.map(x=>`<i class="${x.winner===x.my_team?'w':'l'} ${x.died?'dead':''}" title="Round ${x.round_no}: ${x.my_team||'?'} side, ${x.kills} kills${x.bomb?', bomb '+x.bomb:''}, start $${x.money_start??'-'}, equipment $${x.equip_value??'-'}">${x.round_no}<span>${x.my_team||''}</span>${x.kills?'<span>'+x.kills+'k</span>':''}</i>`).join('')}</div><div class="legend">Green = round won, red = lost. Outlined = you died. Letters are your side.</div>`:'<span class="dim small">No round data for this match.</span>';
  }};
let first=true;
async function load(){
  const d=await fetch('api/cs2/stats').then(r=>r.json()).catch(()=>null);if(!d)return;
  hero(d);
  if(first){first=false;tiles(d);form(d);rounds(d);maps(d);list(d)}
}
D.poll(load,4000,'cs2');
D.poll(async()=>{const d=await fetch('api/cs2/stats').then(r=>r.json()).catch(()=>null);if(d){tiles(d);form(d);rounds(d);maps(d)}},60000,'cs2');
})();
