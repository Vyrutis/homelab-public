<script>
(async()=>{const R=[];const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const ok=(n,c)=>R.push((c?'PASS ':'FAIL ')+n);
const ta=document.querySelector('#ctext'),box=()=>document.querySelector('#cmsgs'),txt=()=>box().textContent.replace(/\s+/g,' ');
const go=href=>{const a=document.createElement('a');a.href=href;a.textContent='x';document.body.appendChild(a);a.click();a.remove()};
const type=v=>{ta.value=v;ta.dispatchEvent(new Event('input'))};
try{document.head.insertAdjacentHTML('beforeend','<style>*{transition:none!important}</style>');
await sleep(2500);
ok('chat shows its messages',txt().includes('MSG-alpha'));
ok('compact/clear notes render grey',!!box().querySelector('.sysn'));
// drafts stay in their own chat
type('DRAFT-A');go('/p/beta');ok('draft does not follow to the next chat',ta.value==='');
type('DRAFT-B');go('/p/alpha');ok('draft comes back in its own chat',ta.value==='DRAFT-A');
go('/p/alpha?w=2');ok('another window of the same project has its own draft',ta.value==='');
go('/p/alpha');type('');
// pending prompt stays in its own chat
type('LAST-PROMPT');document.querySelector('#csend').click();await sleep(100);
ok('pending prompt shows where it was sent',txt().includes('LAST-PROMPT'));
go('/p/beta');await sleep(50);
ok('pending prompt not drawn in another chat (at once)',!txt().includes('LAST-PROMPT'));
await sleep(600);ok('pending prompt not drawn in another chat (later)',!txt().includes('LAST-PROMPT'));
// slow answer of the chat you left
go('/p/alpha');await sleep(100);go('/p/beta');await sleep(1800);
ok('late answer of the old chat is dropped',txt().includes('MSG-beta')&&!txt().includes('MSG-alpha'));
// failed send restores into its own chat
go('/p/beta');type('');go('/p/alpha');type('FAILME');document.querySelector('#csend').click();go('/p/beta');await sleep(700);
ok('failed send does not land in the chat you moved to',ta.value==='');
go('/p/alpha');ok('failed send text is back in its own chat',ta.value==='FAILME');type('');
// rename of a window that has no transcript yet is sent by window, not dropped
go('/p/alpha?w=2');await sleep(800);
const row=document.querySelector('#side a.it[href="/p/alpha?w=2"]');
if(!row)ok('window row exists for rename',false);else{
  row.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,button:0}));await sleep(200);
  const inp=document.querySelector('#side input.ren');ok('rename box opens on a fresh window',!!inp);
  if(inp){inp.value='Fresh name';inp.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));await sleep(500);
    const posts=await (await fetch('/__posts')).json();
    ok('rename of a fresh window is saved by project+slot',posts.some(p=>p[0]==='/api/chatmeta'&&p[1].includes('"slot":2')&&p[1].includes('Fresh name')&&!p[1].includes('"id"')))}}

// a prompt typed in a past chat must never land in the main window
{const oid=DATA.projects.find(x=>x.name==='alpha').chats[0].id;
go('/p/alpha?resume='+oid);await sleep(900);
ok('past chat opens as a resume view',RES===oid&&W===1);
type('PAST-PROMPT');document.querySelector('#csend').click();await sleep(1800);
const ps=(await (await fetch('/__posts')).json()).filter(x=>x[0]==='/api/task'&&x[1].includes('PAST-PROMPT')).map(x=>JSON.parse(x[1]));
ok('past chat prompt goes to a window of its own, with its id',ps.length===1&&ps[0].slot===3&&ps[0].resume===oid);
ok('view follows the chat into that window',W===3&&RES===null&&cur==='alpha');
ok('the prompt is shown in that window',document.querySelector('#cmsgs').textContent.includes('PAST-PROMPT'));
go('/p/beta');await sleep(900);ok('and not in another chat',!document.querySelector('#cmsgs').textContent.includes('PAST-PROMPT'));
// the open past row is highlighted
go('/p/alpha?resume='+oid);await sleep(900);ok('open past chat is highlighted in the list',!!document.querySelector('#side a.ch.cur[data-cid="'+oid+'"]'))}
// to-do list is per chat
go('/p/alpha');await sleep(800);
const tin=document.querySelector('#tin'),tl=()=>document.querySelector('#tlist').textContent.replace(/\s+/g,' ');
tin.value='Check the logs';document.querySelector('#tadd').click();await sleep(500);
ok('to-do item added',tl().includes('Check the logs'));
go('/p/beta');await sleep(1500);ok('to-do list does not follow to another chat',!tl().includes('Check the logs'));
go('/p/alpha');await sleep(1800);ok('to-do list comes back in its own chat',tl().includes('Check the logs'));
document.querySelector('#tlist [data-tk]').click();await sleep(500);
ok('ticking an item is kept',document.querySelector('#tlist .ti.d')!==null&&JSON.stringify(await (await fetch('/api/todos?key=chat-alpha')).json()).includes('"d":true'));
// panels: resize by dragging the edge, collapse past the minimum, double-click resets
const side=document.querySelector('#side'),app=document.querySelector('#app'),rz=document.querySelector('#rzl');
const ptr=(el,t,x)=>el.dispatchEvent(new PointerEvent(t,{clientX:x,clientY:100,pointerId:7,button:0,bubbles:true}));
const L=app.getBoundingClientRect().left;
ptr(rz,'pointerdown',L+270);ptr(rz,'pointermove',L+400);ptr(rz,'pointerup',L+400);await sleep(400);
ok('left panel widens when the edge is dragged',Math.abs(side.getBoundingClientRect().width-400)<3);
ok('width is remembered',localStorage.getItem('sw')==='400');
ptr(rz,'pointerdown',L+400);ptr(rz,'pointermove',L+20);ptr(rz,'pointerup',L+20);await sleep(400);
ok('dragging past the minimum collapses it',app.classList.contains('lc')&&side.getBoundingClientRect().width<2);
document.querySelector('#tgl').click();await sleep(400);ok('button brings it back',!app.classList.contains('lc')&&side.getBoundingClientRect().width>150);
rz.dispatchEvent(new MouseEvent('dblclick',{bubbles:true}));await sleep(400);ok('double-click resets the width',Math.abs(side.getBoundingClientRect().width-270)<3);
const rs=document.querySelector('#rside'),rr=document.querySelector('#rzr'),R0=app.getBoundingClientRect().right;
ptr(rr,'pointerdown',R0-300);ptr(rr,'pointermove',R0-420);ptr(rr,'pointerup',R0-420);await sleep(400);
ok('right panel resizes',Math.abs(rs.getBoundingClientRect().width-420)<3);
document.querySelector('#tgr').click();await sleep(400);ok('right panel collapses',app.classList.contains('rc')&&rs.getBoundingClientRect().width<2);
document.querySelector('#tgr').click();await sleep(300);ok('and opens again',!app.classList.contains('rc'));

// slash suggestions float above the box without moving it
go('/p/alpha');await sleep(1200);
const ct=document.querySelector('#ctext'),top0=ct.getBoundingClientRect().top;
ct.value='/co';ct.dispatchEvent(new Event('input'));await sleep(500);
ok('slash list shows',document.querySelector('#cslash').classList.contains('show'));
ok('slash list does not move the input',Math.abs(ct.getBoundingClientRect().top-top0)<1);
ok('slash list sits above the input',document.querySelector('#cslash').getBoundingClientRect().bottom<=ct.getBoundingClientRect().top+2);

// attached pictures show as thumbnails above the bubble, not as file names
const ub=userBub('look @/home/x/p/.claude-uploads/20261216-shot.png and @/home/x/p/.claude-uploads/notes.txt');
ok('image attachment becomes a thumbnail',ub.imgs.includes('<img')&&ub.imgs.includes('f=20261216-shot.png')&&!ub.body.includes('shot.png'));
ok('other attachments stay as a name',ub.body.includes('[attached: notes.txt]'));
}catch(e){R.push('FAIL script error '+e)}
const pre=document.createElement('pre');pre.id='res';pre.textContent=R.join('\n');document.body.prepend(pre);
})();
</script>
