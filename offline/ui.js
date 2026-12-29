// 页面状态与离线存储。推理与评估在独立 Worker 中执行，UI 始终可以更新进度。
const txt=(id,val)=>$(id).textContent=val, stamp=()=>new Date().toISOString(),uid=()=>crypto.randomUUID().replaceAll('-','');
const roles={B:'冷启动',R:'随机补样',F:'反馈选样'},priority={'漏检':90,'错框':70,'误检':60,'转写错误':50,'其他':30};
const state={tab:'home',busy:false,route:{v:cfg.default,previous:null,deploy:uid().slice(0,12)},shot:null,source:null,picture:null,idx:-1};
let db,records=[],times=[],currentTask=null,timing=null,dirty=false,evalReport=null,cancelled=false;
const local={};
function openStore(){
  return new Promise((done,reject)=>{
    const r=indexedDB.open('DocLoopOffline-2026-v1',1);
    r.onupgradeneeded=()=>r.result.createObjectStore('store');
    r.onsuccess=()=>{db=r.result;done()};r.onerror=()=>reject(r.error)
  })
}
async function io(key,value){
  if(!db){if(value!==undefined)local[key]=value;return local[key]}
  return new Promise((ok,fail)=>{
    const t=db.transaction('store',value===undefined?'readonly':'readwrite'),o=t.objectStore('store');
    const r=value===undefined?o.get(key):o.put(value,key);
    t.oncomplete=()=>ok(r.result);
    t.onabort=()=>fail(Error('浏览器无法保存记录。请检查本机存储空间和浏览器权限。'))
  })
}
async function persist(key,v){await io(key,v);return v}
function download(file,content,type='application/json'){
  const a=document.createElement('a'),url=URL.createObjectURL(content instanceof Blob?content:new Blob([content],{type}));
  a.download=file;a.href=url;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000)
}
function report(e){let t=String(e.message||e);if(/Invalid image|decode|source image/.test(t))t='图片无法解码，请选择有效的 JPG、PNG 或 WebP 图片。';
  txt('alert',t.slice(0,350));console.warn(t.slice(0,300))}
function listen(id,fn){$(id).onclick=()=>Promise.resolve().then(fn).catch(report)}
function lock(b){
  state.busy=b;
  document.querySelectorAll('[data-lock],.tabs button').forEach(v=>v.disabled=b);
  $('back').disabled=b||!state.route.previous;
  $('ok').disabled=$('bad').disabled=b||!state.shot;
  $('switch').disabled=b||$('ver').value===state.route.v;
  $('csv').disabled=b||!times.length;
  $('export').disabled=b||(!records.length&&!times.length);
  $('exportLS').disabled=b||!records.some(x=>x.kind!=='正确');
  $('saveEval').disabled=b||!evalReport;
}
async function work(fn){
  if(state.busy)return;
  lock(true);txt('alert','');
  try{await fn()}catch(e){report(e)}finally{lock(false)}
}
function updateRoute(){
  const v=state.route.v;txt('live','本机离线  ·  '+v+' / '+cfg.models[v].dataset);$('ver').value=v;
}
const imageFrom=async f=>{const im=new Image();im.src=URL.createObjectURL(f);
 try{await im.decode();return im}finally{URL.revokeObjectURL(im.src)}};
function renderCanvas(c,img,boxes,sel,editing=false){
  c.hidden=false;const g=c.getContext('2d');
  if(c.width!==img.naturalWidth||c.height!==img.naturalHeight){c.width=img.naturalWidth;c.height=img.naturalHeight}
  g.fillStyle='white';g.fillRect(0,0,c.width,c.height);g.drawImage(img,0,0);
  boxes.forEach(({xyxy:[x,y,r,b]},j)=>{
    const a=j===sel,u=Math.max(1,c.width/410);g.lineWidth=a?2*u:u;g.strokeStyle=a?'#f4a000':'#008370';
    g.strokeRect(x,y,r-x,b-y);
    if(a){g.fillStyle='#ffcd313b';g.fillRect(x,y,r-x,b-y);
      if(editing){const n=Math.max(7,10*c.width/Math.max(1,c.clientWidth));g.fillStyle='#ec8d00';g.fillRect(r-n/2,b-n/2,n,n)}}
  })
}
function point(c,e){
  const r=c.getBoundingClientRect();return [Math.max(0,Math.min(c.width,(e.clientX-r.left)*c.width/r.width)),Math.max(0,Math.min(c.height,(e.clientY-r.top)*c.height/r.height))]
}
const hit=(bs,x,y)=>bs.findIndex(({xyxy:[l,t,r,b]})=>x>=l&&x<=r&&y>=t&&y<=b);
function choose(i){
  if(!state.shot)return;state.idx=i;
  renderCanvas($('page'),state.picture,state.shot.boxes,i);
  txt('where',i<0?'整页':'第 '+(i+1)+' 框');txt('focus',i<0?'可直接提交整页问题':state.shot.boxes[i].text||'空转写');
  [...$('lines').children].forEach((el,j)=>el.classList.toggle('chosen',i===j));$('fix').value=''
}
$('page').onclick=e=>{if(!state.shot||state.busy)return;
  choose(hit(state.shot.boxes,...point($('page'),e)));if(state.idx>=0)$('lines').children[state.idx].scrollIntoView({block:'nearest'})};
function display(){
  const a=state.shot;
  txt('total',a.boxes.length+' 框');txt('info',state.source.name+'  ·  '+a.w+' × '+a.h+'  ·  '+a.model+'  ·  '+a.ms+' ms  ·  快照 '+a.id.slice(0,8));
  $('lines').replaceChildren();$('lines').scrollTop=0;
  for(const [i,b] of a.boxes.entries()){
    const btn=document.createElement('button');btn.className='entry';
    const n=document.createElement('i'),t=document.createElement('b'),p=document.createElement('span');
    n.textContent=i+1;t.textContent=b.text||'—';p.textContent=(b.confidence*100).toFixed(1)+'%';p.className='badge'+(b.confidence<.9?' amber':'');
    btn.append(n,t,p);btn.onclick=()=>choose(i);$('lines').append(btn)
  }
  if(!a.boxes.length){const v=document.createElement('div');v.className='empty';v.textContent='没有检测到算式，可以上报整页漏检。';$('lines').append(v)}
  choose(-1);
}
const fromSample=i=>({key:i,name:'作业 '+('ABCD'[cfg.examples.indexOf(i)]),blob:sample(i)});
function selectSource(){
  $('pick').querySelector('option[value="own"]')?.remove();
  if(state.source&&!state.source.key)$('pick').append(new Option('本地图片','own'));
  $('pick').value=state.source?.key|| (state.source?'own':cfg.examples[0])
}
async function recognize(src=state.source||fromSample(cfg.examples[0]),version=state.route.v){
  await work(async()=>{
    const changed=version!==state.route.v;
    txt('msg','');$('loading').hidden=false;
    try{
      if(src.blob.size>14*1024*1024)throw Error('图片过大，请选择小于 14 MB 的图片。');
      txt('loadText',active===version?'正在识别算式…':'正在校验并加载 '+version+' …');
      await ensure(version);txt('loadText','正在识别算式…');
      const result=await call('predict',{image:await src.blob.arrayBuffer()});
      const picture=await imageFrom(src.blob);
      if(changed)state.route=await persist('route',{v:version,previous:state.route.v,deploy:uid().slice(0,12),utc:stamp()});
      state.source=src;state.picture=picture;
      state.shot={...result,id:uid(),created:stamp(),deployment:state.route.deploy,filename:src.name};
      display();if(changed)txt('msg','已切换到 '+version+'，当前图像已重新识别。');
    }finally{$('loading').hidden=true;selectSource();updateRoute()}
  })
}
$('ver').onchange=()=>lock(state.busy);
listen('switch',()=>recognize(state.source||undefined,$('ver').value));listen('back',()=>recognize(state.source||undefined,state.route.previous));
listen('go',()=>recognize());listen('upload',()=>$('file').click());
$('pick').onchange=()=>{if($('pick').value!=='own')recognize(fromSample($('pick').value))};
function opened(f){
 if(!f||state.busy||state.tab!=='home')return;
 if(!/^image\/(jpeg|webp|png)$/.test(f.type))return report('请选择 JPG、PNG 或 WebP 图片。');
 recognize({key:null,blob:f,name:f.name})
}
$('file').onchange=e=>{opened(e.target.files[0]);e.target.value=''};
document.ondragover=e=>e.preventDefault();document.ondrop=e=>{e.preventDefault();opened(e.dataTransfer.files[0])};
document.onpaste=e=>{if(e.clipboardData?.files.length)opened(e.clipboardData.files[0])};
function tasks(){return records.filter(r=>r.kind!=='正确').sort((a,b)=>a.done-b.done||b.priority-a.priority||b.no-a.no)}
function drawQueue(){
 const items=tasks(),n=items.filter(r=>!r.done).length;
 txt('badge',n);txt('pending',n);txt('doneCount','已完成 '+(items.length-n));txt('queueCount',n+' 条待处理');
 $('recent').replaceChildren();
 if(!items.length){$('recent').className='dim';txt('recent','标记有误后，可在这里打开任务并校正。')}
 else{
  $('recent').className='small-list';
  items.slice(0,3).forEach(r=>{const b=document.createElement('button'),t=document.createElement('b'),k=document.createElement('span');
    t.textContent='#'+r.no+'  '+r.kind;k.className='badge'+(r.done?'':' amber');k.textContent=r.done?'已完成':'待校正';b.append(t,k);
    b.onclick=()=>navigate('queue',r.id);$('recent').append(b)})
 }
}
// 每张图片同一错误只建立一个任务。同一快照重复点击不增加票数，跨快照合并并保留历史。
async function feedback(good){await work(async()=>{
  const s=state.shot,kind=good?'正确':$('kind').value,id=s.hash+'-'+kind;
  const items=structuredClone(records),old=items.find(r=>r.id===id);
  if(old?.votes.some(v=>v.snap===s.id&&v.box===state.idx)){
    txt('msg',good?'此处已标记正确。':'已记录该问题，仍为任务 #'+old.no+'。');return
  }
  const vote={snap:s.id,created:stamp(),box:state.idx,fix:good?'':$('fix').value.trim(),model:s.model};
  const row=old||{id,kind,no:good?0:tasks().length+1,priority:priority[kind]||0,done:false,votes:[],snapshot:s};
  if(!old)items.push(row);
  if(!row.votes.some(v=>v.snap===s.id)&&old){
    if(!good)row.priority=Math.min(100,row.priority+3);
    if(row.done){row.done=false;row.snapshot=s;row.edit=null}
  }
  await persist('image:'+s.raw_sha,state.source.blob.slice(0,state.source.blob.size,state.source.blob.type));await persist('shot:'+s.id,s);
  row.votes.push(vote);row.updated=stamp();records=await persist('records',items);drawQueue();
  txt('msg',good?'已记录正确反馈。':(old?'已合并到本地任务 #':'已生成本地任务 #')+row.no+'，可在回流队列校正。')
})}
listen('ok',()=>feedback(true));listen('bad',()=>feedback(false));
const dataURL=b=>new Promise((ok,fail)=>{const r=new FileReader();r.onload=()=>ok(r.result);r.onerror=fail;r.readAsDataURL(b)});
async function backup(){
  const snapshots={},images={};
  for(const r of records)for(const v of r.votes){const snap=await io('shot:'+v.snap);snapshots[snap.id]=snap;
    if(!images[snap.raw_sha])images[snap.raw_sha]=await dataURL(await io('image:'+snap.raw_sha))}
  download('DocLoop-反馈备份.json',JSON.stringify({schema:'DocLoop-offline-1',exported:stamp(),records,images,snapshots,times}))
}
function toLS(bs,w,h){
 return bs.flatMap((b,i)=>{
   const [x,y,r,t]=b.xyxy,base={id:'b'+String(i).padStart(4,'0'),to_name:'sheet',original_width:w,original_height:h,image_rotation:0};
   const a={x:100*x/w,y:100*y/h,width:100*(r-x)/w,height:100*(t-y)/h,rotation:0};
   const rows=[{...base,from_name:'expr',type:'rectanglelabels',value:{...a,rectanglelabels:['算式']}}];
   if(b.text)rows.push({...base,from_name:'transcript',type:'textarea',value:{...a,text:[b.text]}});
   return rows
 })
}
async function exportLabel(){
  const list=[];
  for(const r of tasks()){
    const s=r.snapshot,im=await io('image:'+s.raw_sha);
    const note=r.kind+' · 优先级 '+r.priority+' · '+r.votes.map(v=>(v.box<0?'整页':'第'+(v.box+1)+'框')+' '+v.fix).join(' / ');
    list.push({data:{image:await dataURL(im),key:s.hash,event:r.id,snapshot:s.id,note},
      predictions:[{model_version:s.model,score:s.boxes.reduce((n,b)=>n+b.score,0)/Math.max(1,s.boxes.length),result:toLS(s.boxes,s.w,s.h)}],
      annotations:r.done?[{result:toLS(r.edit,s.w,s.h)}]:[]})
  }
  download('DocLoop-标注任务.json',JSON.stringify(list))
}
listen('export',()=>work(backup));listen('exportLS',()=>work(exportLabel));
listen('origin',async()=>{const b=await io('image:'+currentTask.snapshot.raw_sha);download('DocLoop-'+currentTask.no+'.'+({'image/png':'png','image/webp':'webp'}[b.type]||'jpg'),b)});

