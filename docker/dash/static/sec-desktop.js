/* Desktop section of the one page (own scope: nothing leaks into the other sections) */
(() => {
const $=id=>document.getElementById(id);
const j=(u,o)=>fetch(u,o).then(r=>r.json());
const post=(u,b)=>j(u,{method:'POST',headers:{'X-Dash':'1'},body:JSON.stringify(b)});
let up=null,logs=[];
const say=t=>{logs.unshift(new Date().toLocaleTimeString('en-GB')+'  '+t);$('log').innerHTML=logs.slice(0,8).map(x=>`<div>${x.replace(/[&<>]/g,'')}</div>`).join('')};
async function status(){
  const d=await j('api/desktop').catch(()=>({up:null}));up=d.up;
  $('kdot').className='dot '+(up===true?'ok':up===false?'bad':'warn');
  $('ktxt').textContent=up===true?'Desktop is on':up===false?'Desktop is off':'Status unknown';
  $('bwake').hidden=up===true;$('boff').hidden=up===false;$('bwake').disabled=false;$('bwake').querySelector('b').textContent=up===true?'Already on':'Wake up';$('bwake').querySelector('span').textContent=up===true?'The desktop is running':'Sends a Wake-on-LAN packet';$('bterm').style.opacity=up===false?.45:1;
}
async function act(a){say(a==='wake'?'Wake sent...':'Shutdown requested...');
  const r=await post('api/desktop/'+a,{}).catch(e=>({message:'error: '+e}));
  say(r.message);[4000,15000,30000,60000].forEach(t=>setTimeout(status,t))}
$('bwake').onclick=()=>act('wake');
$('boff').onclick=async()=>{if(await D.confirm('Shut down the desktop?','Shut down'))act('off')};
let termUrl='';
termUrl='term/';j('api/config').then(c=>{$('tpop').href=c.terminal});
$('bterm').onclick=()=>{const f=$('tframe');if(!f.src||f.src==='about:blank')f.src=termUrl;$('termcard').hidden=false;D.scrollTo($('termcard'),{pad:16});setTimeout(()=>f.focus(),300)};
$('tclose').onclick=()=>{$('tframe').src='about:blank';$('termcard').hidden=true;D.scrollTo($('sec-desktop'))};
D.poll(status,10000,'desktop');
})();
