'use strict';
const $ = id => document.getElementById(id);
const demo = location.protocol === 'file:' || new URLSearchParams(location.search).has('demo');
const colors = ['#69dfb0','#77aeff','#fdba74','#ce9bff','#ff8394','#5cd9ef'];
const names = ['Shoulder pan','Shoulder lift','Elbow','Wrist flex','Wrist roll','Gripper'];
let state, last = 0, historyData = [], draft = [], poses = [], scenarios = [];
let sim = 'IDLE', tick = 0, elapsed = 0, plan = [], pose = [0,-30,65,-10,5,20];
let db = {poses:[],scenarios:[],episodes:[]};
if (demo) {
  try { db = JSON.parse(localStorage.getItem('roboweb-demo-v1')) || db; } catch {}
}
$('mode').textContent = demo ? 'ДЕМО · без робота' : 'API · SO-101';
const message = s => $('msg').textContent = s;
const fresh = () => state && performance.now()-last < 2000;
const ready = () => fresh() && state.safety === 'OK';
const idle = () => ready() && state.fsm === 'IDLE';
function saveDemo(){
  try { localStorage.setItem('roboweb-demo-v1', JSON.stringify(db)); }
  catch { message('Данные доступны только до закрытия страницы'); }
}
function simulate(path,method,body){
  const [key,id] = path.split('/');
  if(method==='GET') return db[key];
  if(key==='control' || path.endsWith('/run')){
    if(id==='stop'){sim='IDLE'; plan=[]; elapsed=0;}
    else if(id==='pause') sim='PAUSED';
    else {
      if(sim==='IDLE'){
        elapsed=0;
        plan=key==='scenarios' ? db.scenarios.find(s=>s.id===+id).pose_ids.map(n=>db.poses.find(p=>p.id===n).joints) : [];
      }
      sim='RUNNING';
    }
    demoFrame(false);
    return;
  }
  if(method==='DELETE'){
    if(db.scenarios.some(s=>s.pose_ids.includes(+id))) throw Error('Поза используется в сценарии');
    db.poses=db.poses.filter(p=>p.id!==+id);
  } else {
    db[key].push({id:Date.now(),...body,...(key==='poses'?{joints:pose.slice()}: {})});
  }
  saveDemo();
}
async function api(path,method='GET',body){
  if(demo) return simulate(path,method,body);
  const r = await fetch('/api/'+path,{method,signal:AbortSignal.timeout(4500),cache:'no-store',
    headers:method==='GET'?{}:{'Content-Type':'application/json','X-RoboWeb':'1'},
    body:body && JSON.stringify(body)});
  const data = await r.text();
  if(!r.ok) throw Error('HTTP '+r.status+' '+data.slice(0,160));
  return data ? JSON.parse(data) : null;
}
async function attempt(fn){
  message('');
  try { await fn(); } catch(e) {message(e.message+' · Проверьте состояние ячейки');}
}
function limits(){
  $('link').textContent = fresh()?'● Данные поступают':'● Нет свежих данных';
  $('link').style.color=fresh()?colors[0]:colors[4];
  $('fsm').textContent=fresh()?state.fsm:'UNKNOWN';
  $('guard').textContent=fresh()?'Защита · '+state.safety:'Телеметрия устарела';
  $('rate').textContent=fresh()?state.hz+' Гц':'';
  $('start').disabled=!(idle() || ready() && state.fsm==='PAUSED');
  $('start').textContent=fresh() && state.fsm==='PAUSED'?'▶ Продолжить':'▶ Старт';
  $('pause').disabled=!(fresh() && state.fsm==='RUNNING');
  $('capture').querySelector('button').disabled=!idle();
  document.querySelectorAll('.run').forEach(b=>b.disabled=!idle());
  if(!fresh()) $('joints').replaceChildren();
}
async function command(path){
  const motion=path.endsWith('/run')||path.endsWith('/start');
  if(motion && !demo && !confirm('Подтвердите запуск. Рабочая зона свободна?')) return;
  if(motion && !idle() && !(path.endsWith('/start') && ready() && state.fsm==='PAUSED')) throw Error('Запуск недоступен');
  await api(path,'POST',{});
  message('Запрос принят · '+path);
}
for(const action of ['start','pause','stop']) $(action).onclick=()=>attempt(()=>command('control/'+action));
function row(parent,values,color){
  const tr=parent.insertRow();
  values.forEach((v,i)=>{const td=tr.insertCell();td.textContent=v;if(!i && color)td.style.color=color;});
}
function receive(s){
  if(!Array.isArray(s.joints)||s.joints.length!==6||!s.joints.every(j=>j && Number.isFinite(j.deg))) throw Error('Некорректный снимок');
  state=s; last=performance.now(); historyData.push({at:last,j:s.joints});
  historyData=historyData.filter(x=>last-x.at<=10000).slice(-200);
  $('joints').replaceChildren();
  s.joints.forEach((j,i)=>row($('joints'),[names[i],j.deg.toFixed(1),j.ma??'—',j.c??'—'],colors[i]));
  limits(); plot();
}
function plot(){
  const ctx=$('plot').getContext('2d'), k=$('metric').value;
  const vals=historyData.flatMap(x=>x.j.map(j=>j[k])).filter(Number.isFinite);
  const lo=Math.floor(Math.min(0,...vals)), hi=Math.ceil(Math.max(1,...vals));
  ctx.clearRect(0,0,660,266);ctx.font='15px monospace';ctx.fillStyle='#98a8ba';
  for(let i=0;i<5;i++){
    ctx.fillText(Math.round(hi-(hi-lo)*i/4),8,24+i*51);
    ctx.fillRect(60,19+i*51,580,1);
  }
  ctx.fillText('−10 с',60,250);ctx.fillText('сейчас',585,250);
  colors.forEach((color,i)=>{
    ctx.strokeStyle=color;ctx.lineWidth=2.5;ctx.beginPath();let gap=true;
    for(const x of historyData){
      const v=x.j[i][k];
      if(!Number.isFinite(v)){gap=true;continue;}
      ctx[gap?'moveTo':'lineTo'](640-(last-x.at)*.058,19+(hi-v)*204/(hi-lo));gap=false;
    }
    ctx.stroke();
  });
}
$('metric').onchange=plot;
function entry(target,label,buttons){
  const div=document.createElement('div'), span=document.createElement('span');
  div.className='entry';span.textContent=label;div.append(span);
  for(const [text,fn,cls] of buttons){
    const b=document.createElement('button');b.textContent=text;b.className=cls||'';
    b.onclick=()=>attempt(fn);div.append(b);
  }
  $(target).append(div);
}
function display(){
  for(const key of ['poses','steps','scenarios']) $(key).replaceChildren();
  for(const p of poses) entry('poses',p.name,[['+ Добавить',()=>{draft.push(p.id);display();}],
    ['Удалить',async()=>{
      if(!confirm('Удалить позу '+p.name+'?'))return;
      await api('poses/'+p.id,'DELETE');draft=draft.filter(x=>x!==p.id);await refresh();
    }]]);
  draft.forEach((id,i)=>entry('steps',(i+1)+'. '+(poses.find(p=>p.id===id)?.name??'?'),[
    ['↑',()=>{if(i)draft.splice(i-1,0,draft.splice(i,1)[0]);display();}],
    ['×',()=>{draft.splice(i,1);display();}]]));
  for(const s of scenarios) entry('scenarios',s.name+' · '+s.pose_ids.map(id=>poses.find(p=>p.id===id)?.name??'?').join(' → '),
    [['▶ Запустить',()=>command('scenarios/'+s.id+'/run'),'run']]);
  if(!poses.length)$('poses').textContent='Поз пока нет';
  if(!scenarios.length)$('scenarios').textContent='Сценариев пока нет';
  limits();
}
for(const [id,key] of [['capture','poses'],['create','scenarios']]){
  $(id).onsubmit=e=>{
    e.preventDefault();
    attempt(async()=>{
      const input=$(id).querySelector('input'), name=input.value.trim();
      if(!name) throw Error('Введите название');
      if(id==='create'&&!draft.length)throw Error('Добавьте позы');
      if(id==='capture'&&!idle())throw Error('Нет свежих данных в IDLE');
      await api(key,'POST',id==='capture'?{name}:{name,pose_ids:draft.slice()});
      input.value='';if(id==='create')draft=[];await refresh();
    });
  };
}
async function refresh(){
  if(!$('teach').hidden){
    [poses,scenarios]=await Promise.all([api('poses'),api('scenarios')]);display();
  } else if(!$('journal').hidden){
    const list=await api('episodes');$('episodes').replaceChildren();
    for(const e of list)row($('episodes'),[new Date(e.at).toLocaleString(),e.success?'Успех':'Неудача',e.duration,e.safety_events]);
    if(!list.length)row($('episodes'),['Нет завершённых циклов']);
  }
}
$('reload').onclick=()=>attempt(refresh);
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{
  document.querySelectorAll('section').forEach(s=>s.hidden=s.id!==b.dataset.page);
  document.querySelectorAll('nav button').forEach(t=>t.classList.toggle('active',t===b));
  attempt(refresh);
});
document.querySelector('nav button').click();
for(const [id,title] of [['overhead','Astra Pro · сверху'],['wrist','C270 · запястье']]){
  const panel=document.createElement('article');
  const label=document.createElement('b');label.textContent=title;
  const view=document.createElement(demo?'canvas':'img');view.id=id;
  panel.append(label,view);$('cams').append(panel);
  if(demo){view.width=600;view.height=300;}
  else {
    view.alt='Видеопоток недоступен';
    view.onerror=()=>{setTimeout(()=>view.src='/api/cameras/'+id,3500);};
    view.src='/api/cameras/'+id;
  }
}
function drawCamera(id){
  const c=$(id).getContext('2d');
  c.clearRect(0,0,600,300);c.fillStyle='#21313c';
  for(let x=10;x<600;x+=20)for(let y=10;y<300;y+=20)c.fillRect(x,y,2,2);
  c.fillStyle='#e69351';c.fillRect(380+pose[0],110,58,58);
  function stroke(x,y,a,b,w,color){
    c.beginPath();c.moveTo(x,y);c.lineTo(a,b);c.lineWidth=w;c.lineCap='round';c.strokeStyle=color;c.stroke();
  }
  if(id==='overhead'){
    let x=185,y=260,angle=-1.9+pose[0]/50;
    for(const n of [1,2,3]){
      angle+=pose[n]/65+.46;
      const a=x+Math.cos(angle)*95,b=y+Math.sin(angle)*95;
      stroke(x,y,a,b,30,'#819bab');stroke(x,y,a,b,20,'#c0d0da');
      stroke(x,y,x,y,43,'#354d61');stroke(x,y,x,y,16,colors[0]);x=a;y=b;
    }
  } else {
    for(const side of [-1,1]){
      const x=300+side*(45+pose[5]);
      stroke(300+side*230,300,x,160,40,'#8ba4b5');
      stroke(x,160,x,96,24,'#c0d0da');
    }
    stroke(280,140,320,140,2,colors[0]);stroke(300,120,300,160,2,colors[0]);
  }
  c.font='15px monospace';c.fillStyle='#91b6cd';c.fillText('SIMULATION / '+id.toUpperCase(),20,28);
}
function demoFrame(advance=true){
  if(advance && sim==='RUNNING'){
    const n=Math.floor(elapsed/20);
    const target=plan[n] || pose.map((_,i)=>Math.sin(elapsed*.075+i)*32);
    pose=pose.map((v,i)=>v+(target[i]-v)/(plan.length?20-elapsed%20:4));
    if(++elapsed >= (plan.length*20||80)){
      db.episodes.unshift({at:new Date().toISOString(),duration:elapsed/10,success:true,safety_events:0});
      sim='IDLE';elapsed=0;plan=[];saveDemo();if(!$('journal').hidden)attempt(refresh);
    }
  }
  tick++;
  receive({fsm:sim,safety:'OK',hz:30,joints:pose.map((deg,i)=>({deg,ma:Math.round(140+80*Math.sin(i+tick/12)),c:30+i}))});
  drawCamera('overhead');drawCamera('wrist');
}
if(demo){
  const b=document.createElement('button');b.textContent='Изменить демопозу';
  b.onclick=()=>{if(idle()){pose=pose.map((_,i)=>Math.round(40*Math.sin(tick+i)));demoFrame(false);}};
  $('capture').before(b);demoFrame();setInterval(demoFrame,100);
} else {
  const events=new EventSource('/api/telemetry');
  events.onmessage=e=>{try{receive(JSON.parse(e.data));}catch{state=null;limits();}};
  events.onerror=()=>{state=null;limits();};
}
setInterval(limits,300);
