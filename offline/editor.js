// 队列校正和计时实验共用画框工具。正在编辑的框与原始快照分离。
const canvas=$('edit'),ed={img:null,boxes:[],sel:-1,undo:[],drag:null,ready:false};
function editorMessage(v){$('edit').hidden=true;$('waitPic').hidden=false;txt('waitPic',v);ed.ready=false;ed.img=null;ed.sel=-1;ed.boxes=[];ed.drag=null;ed.undo=[];paintEdit()}
function beginEdit(img,boxes,sel){
  ed.img=img;ed.boxes=structuredClone(boxes);ed.ready=true;ed.sel=sel<boxes.length?sel:-1;ed.undo=[];ed.drag=null;$('waitPic').hidden=true;dirty=false;paintEdit()
}
function paintEdit(live=false){
  if(ed.img)renderCanvas(canvas,ed.img,ed.boxes,ed.sel,true);
  if(live)return;
  txt('picTitle',ed.img?'作业原图  ·  '+ed.boxes.length+' 框':'作业原图');
  $('del').disabled=!ed.ready||ed.sel<0;$('undo').disabled=!ed.ready||!ed.undo.length;
  if(state.tab==='queue'){
    $('boxTarget').replaceChildren(new Option('未选中算式框','-1'),...ed.boxes.map((b,i)=>new Option('第 '+(i+1)+' 框',i)));
    $('boxTarget').value=ed.sel;$('newText').disabled=ed.sel<0||!ed.ready;
    $('newText').value=ed.boxes[ed.sel]?.text||'';
  }
}
function capture(){ed.undo.push({boxes:structuredClone(ed.boxes),sel:ed.sel});if(ed.undo.length>80)ed.undo.shift()}
canvas.onpointerdown=e=>{
  if(!ed.ready||ed.drag||state.busy||e.button!==0)return;
  canvas.setPointerCapture(e.pointerId);
  const [x,y]=point(canvas,e),sel=ed.boxes[ed.sel],r=sel?.xyxy;
  capture();
  if(r&&Math.hypot(x-r[2],y-r[3])<14*canvas.width/canvas.clientWidth)ed.drag={mode:'size',x:r[0],y:r[1]};
  else{
    const k=hit(ed.boxes,x,y);
    if(k<0){ed.sel=ed.boxes.length;ed.boxes.push({xyxy:[x,y,x,y],text:''});ed.drag={mode:'size',x,y,add:true}}
    else{ed.sel=k;ed.drag={mode:'move',x,y,orig:[...ed.boxes[k].xyxy]}}
  }
  ed.drag.pid=e.pointerId;paintEdit()
};
canvas.onpointermove=e=>{
 const d=ed.drag;if(!d||d.pid!==e.pointerId)return;
 const [x,y]=point(canvas,e),b=ed.boxes[ed.sel];
 if(d.mode==='size')b.xyxy=[Math.min(x,d.x),Math.min(y,d.y),Math.max(x,d.x),Math.max(y,d.y)];
 else{
  const [l,t,r,bottom]=d.orig,dx=Math.max(-l,Math.min(x-d.x,canvas.width-r)),dy=Math.max(-t,Math.min(y-d.y,canvas.height-bottom));
  b.xyxy=[l+dx,t+dy,r+dx,bottom+dy]
 }
 d.changed=true;paintEdit(true)
};
canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=e=>{
 const d=ed.drag;if(!d||d.pid!==e.pointerId)return;
 const [x,y,r,b]=ed.boxes[ed.sel].xyxy;
 if(e.type==='pointercancel'||r-x<3||b-y<3){const old=ed.undo.pop();ed.boxes=old.boxes;ed.sel=d.add?-1:old.sel}
 else if(!d.changed)ed.undo.pop();else dirty=true;
 ed.drag=null;paintEdit()
};
listen('del',()=>{if(!ed.ready||ed.sel<0)return;capture();ed.boxes.splice(ed.sel,1);ed.sel=-1;dirty=true;paintEdit()});
listen('undo',()=>{if(!ed.ready||!ed.undo.length)return;Object.assign(ed,ed.undo.pop());dirty=true;paintEdit()});
$('newText').onfocus=()=>{if(ed.sel>=0)capture()};
$('newText').oninput=()=>{if(ed.ready&&ed.sel>=0){ed.boxes[ed.sel].text=$('newText').value;dirty=true;txt('qMsg','尚未保存')}};
$('boxTarget').onchange=()=>{ed.sel=Number($('boxTarget').value);paintEdit()};
function allowLeave(){
  if(state.tab==='study'&&timing){txt('sMsg','请先提交或放弃当前计时页。');return false}
  return !dirty||state.tab!=='queue'||confirm('当前校正尚未保存，确定要离开吗？')
}
async function openTask(id){
 const rows=tasks();currentTask=rows.find(t=>t.id===id)||rows[0];const r=currentTask;
 $('qEmpty').hidden=!!r;$('qWorkspace').hidden=!r;if(!r)return;
 $('queueSelect').replaceChildren(...rows.map(t=>new Option('#'+t.no+'   '+t.kind+'   ·   '+(t.done?'已完成':'待处理')+'   ·   优先级 '+t.priority,t.id)));
 $('queueSelect').value=r.id;txt('qMsg','');editorMessage('正在读取原始图像…');
 const s=r.snapshot,v=r.votes.find(t=>t.snap===s.id)||r.votes[0];
 txt('snapshot',s.filename+'  ·  '+s.model+' / '+s.dataset+'  ·  快照 '+s.id.slice(0,8));
 txt('details',r.votes.map(t=>t.model+'  '+(t.box<0?'整页':'第 '+(t.box+1)+' 框')+'  '+(t.fix||'未填写改正文本')).join('\n'));
 const pic=await imageFrom(await io('image:'+s.raw_sha));
 if(currentTask!==r||state.tab!=='queue')return;
 beginEdit(pic,r.edit||s.boxes,v.box);txt('saveQ',r.done?'更新已完成的校正':'保存校正并完成')
}
$('queueSelect').onchange=()=>{
 const id=$('queueSelect').value;if(!allowLeave()){$('queueSelect').value=currentTask.id;return}
 dirty=false;work(()=>openTask(id))
};
listen('restore',()=>{if(!currentTask||!ed.ready)return;capture();ed.boxes=structuredClone(currentTask.snapshot.boxes);ed.sel=-1;dirty=true;paintEdit()});
listen('saveQ',()=>work(async()=>{
 if(!currentTask||!ed.ready)return;
 const a=structuredClone(records),t=a.find(v=>v.id===currentTask.id);
 t.edit=structuredClone(ed.boxes);t.done=true;t.completed=stamp();records=await persist('records',a);dirty=false;drawQueue();await openTask(t.id);txt('qMsg','已保存 '+t.edit.length+' 个框，原始快照未改变。')
}));
function matched(boxes,truth){
  const used=new Set();
  for(const {xyxy:a} of boxes){
   let k=-1,best=0;
   truth.forEach((b,i)=>{
    if(used.has(i))return;
    const s=Math.max(0,Math.min(a[2],b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[3],b[3])-Math.max(a[1],b[1]));
    const v=s/((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-s);
    if(v>best){best=v;k=i}
   });if(best>=.5)used.add(k)
  }
  return used.size
}
function timingStats(){
 const arr=['manual','pre'].map(k=>{
  const a=times.filter(t=>t.mode===k);if(!a.length)return '';
  const sum=j=>a.reduce((n,t)=>n+t[j],0);
  return (k==='pre'?'校正':'手工')+' '+a.length+' 页，平均 '+(sum('seconds')/a.length).toFixed(2)+' 秒，漏标 '+sum('miss')+' / '+sum('n')
 }).filter(Boolean);
 $('stats').replaceChildren(...arr.map(t=>{const e=document.createElement('p');e.textContent=t;return e}));
 if(!arr.length)txt('stats','还没有计时记录。')
}
function updateStudy(){
 const isPre=(Number($('studyPage').value)+Number($('group').value))%2;
 txt('sGuide',(isPre?'校正 B0 的预标注框。':'从空白页手动画框。')+'每道题连同答案圈成一个框，图像显示后开始计时。')
}
$('group').onchange=$('studyPage').onchange=updateStudy;
function studyControls(){
 for(const k of ['group','person','studyPage','start'])$(k).disabled=!!timing||state.busy;
 for(const k of ['submit','discard'])$(k).disabled=!timing||state.busy
}
listen('start',async()=>{
 if(timing)return;
 const j=Number($('studyPage').value),person=$('person').value.trim(),group=Number($('group').value),page=cfg.pool[j],mode=(j+group)%2?'pre':'manual';
 if(!/^[A-Za-z0-9_\u4E00-\u9FFF][\w\u4E00-\u9FFF-]{0,23}$/.test(person)){txt('sMsg','请输入匿名编号，如 A01 或 B01。');return}
 if(times.some(t=>t.person===person&&t.page===page&&t.mode===mode)){txt('sMsg','该编号已提交本页，请选择下一页。');return}
 await work(async()=>{
  studyControls();editorMessage(mode==='pre'?'正在用 B0 生成预标注…':'正在读取作业…');txt('sMsg','');
  const f=sample(page);let boxes=[];
  if(mode==='pre'){await ensure('B0');boxes=(await call('predict',{image:await f.arrayBuffer(),detOnly:true})).boxes}
  beginEdit(await imageFrom(f),boxes,-1);txt('timer','0.0 s');
  await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
  timing={page,person,group,j,mode,t:performance.now()};
  timing.timer=setInterval(()=>{if(timing)txt('timer',((performance.now()-timing.t)/1000).toFixed(1)+' s')},100)
 });studyControls()
});
listen('submit',async()=>{
 if(!timing||ed.drag)return;
 const t=timing,elapsed=Math.max(.01,Math.round((performance.now()-t.t)/10)/100),truth=cfg.truth[t.page],n=truth.length,hits=matched(ed.boxes,truth);
 clearInterval(t.timer);txt('timer',elapsed.toFixed(2)+' s');
 await work(async()=>{
   studyControls();const r={person:t.person,page:t.page,mode:t.mode,seconds:elapsed,miss:n-hits,n,fp:ed.boxes.length-hits,created:stamp()};
   times=await persist('times',[...times,r]);timing=null;ed.ready=false;dirty=false;paintEdit();timingStats();
   txt('sMsg','第 '+(t.j+1)+' 页已保存。用时 '+elapsed.toFixed(2)+' 秒，漏标 '+r.miss+' / '+n+'，多余框 '+r.fp+' 个。');
   $('studyPage').value=(t.j+1)%cfg.pool.length;updateStudy()
 });studyControls()
});
listen('discard',()=>{
 if(!timing||!confirm('放弃当前页的计时和画框？'))return;
 clearInterval(timing.timer);timing=null;dirty=false;editorMessage('本页已放弃');studyControls();txt('timer','0.0 s');txt('sMsg','本次记录未保存。')
});
listen('csv',()=>{
 const keys=['person','page','mode','seconds','miss','n','fp','created'];
 download('DocLoop-计时记录.csv','\ufeff'+[keys.join(','),...times.map(r=>keys.map(k=>k==='seconds'?r[k].toFixed(2):r[k]).join(','))].join('\r\n')+'\r\n','text/csv;charset=utf-8')
});

