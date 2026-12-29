function metrics(data){
 const columns=[['map','检测 mAP@0.5'],['exact','整式准确率'],['miss','漏检框数'],['fp','误检框数']];
 $('measure').replaceChildren(...columns.map(([k,name])=>{
   const tr=document.createElement('tr'),format=v=>v===undefined?'—':k==='map'||k==='exact'?(v*100).toFixed(2)+'%':v;
   for(const val of [name,format(cfg.reference[k]),format(data?.[k])]){const cell=document.createElement('td');cell.textContent=val;tr.append(cell)}return tr
 }))
}
function proof(){
 const m=cfg.models.B0;
 for(const [title,value,hash] of [['数据集版本','DB0，冷启动 16 页',m.dataset_sha],['训练配置','config/run.json',m.config_sha],['代码版本','6 个训练源文件的联合摘要',m.code],['测试锁','59 页图像及标签',cfg.lockSHA]]){
   const d=document.createElement('div');d.className='data-card';
   for(const [name,t] of [['small',title],['b',value],['div',hash]]){const a=document.createElement(name);a.textContent=t;if(name==='div')a.className='meta';d.append(a)}
   $('proof').append(d)
 }
 const note=document.createElement('p');note.className='dim';note.textContent='以上是归档版本信息。重放时核对 ONNX 权重、测试锁及每一页的图像和标注摘要。';$('proof').append(note);
 metrics();
}
listen('play',()=>work(async()=>{
 const tic=performance.now();let rows=[];cancelled=false;evalReport=null;metrics();
 txt('progress','0 / 59 页');$('meter').value=0;$('play').hidden=true;$('cancel').hidden=false;
 txt('evalMsg','校验 B0 模型和锁定数据，约需几分钟…');
 try{
   await ensure('B0');
   for(const [i,id] of cfg.testIDs.entries()){
     if(cancelled)break;
     rows.push(await testPage(id,i));$('meter').value=rows.length;txt('progress',rows.length+' / 59 页');
     txt('evalMsg','已处理 '+rows.length+' 页，用时 '+((performance.now()-tic)/1000).toFixed(1)+' 秒。全部完成后显示总分。')
   }
   if(!cancelled){
     const result=score(rows),seconds=+((performance.now()-tic)/1000).toFixed(2);metrics(result);
     evalReport={engine:'ONNX Runtime Web 1.22.0 WASM',created:stamp(),seconds,model:cfg.models.B0,lock_sha:cfg.lockSHA,reference:cfg.reference,result,pages:cfg.testIDs.map((id,i)=>({id,...rows[i]}))};
     const same=['map','exact'].every(k=>Math.abs(result[k]-cfg.reference[k])<.0000001)&&['fp','miss'].every(k=>result[k]===cfg.reference[k]);
     txt('evalMsg','已完成，用时 '+seconds+' 秒。共识对 '+result.correct+' / '+result.total+' 条整式。'+(same?'四项指标与存档一致。':'本机与原实验结果有差异，请对照下表。'));
   }
 }catch(e){if(!cancelled)throw e}
 finally{
  $('play').hidden=false;$('cancel').hidden=true;
  if(cancelled)txt('evalMsg','已停止，未将部分页面当成完整评估。')
 }
}));
listen('cancel',()=>{cancelled=true;txt('evalMsg','正在完成当前页并停止…');$('cancel').hidden=true});
listen('saveEval',()=>{if(evalReport)download('DocLoop-B0-重放结果.json',JSON.stringify(evalReport))});
async function navigate(tab,id){
 if(state.busy||!allowLeave())return;
 await work(async()=>{
  state.tab=tab;dirty=false;
  for(const b of document.querySelectorAll('.tabs button')){
    const name=b.dataset.tab;b.classList.toggle('selected',tab===name);$(name).hidden=tab!==name
  }
  $('parking').append($('editor'));
  if(tab==='queue'){$('qMount').append($('editor'));await openTask(id)}
  if(tab==='study'){$('sMount').append($('editor'));editorMessage('选择编号和组别，载入后开始计时');timingStats();txt('timer','0.0 s');txt('sMsg','');updateStudy()}
  window.scrollTo(0,0)
 });if(tab==='study')studyControls()
}
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>navigate(b.dataset.tab));
listen('toHome',()=>navigate('home'));listen('all',()=>navigate('queue'));
listen('help',()=>$('dialog').showModal());listen('closeHelp',()=>$('dialog').close());
listen('licenses',async()=>download('DocLoop-LICENSES.txt',await decompress(asset('licenses')),'text/plain;charset=utf-8'));
window.addEventListener('beforeunload',e=>{if(timing||dirty&&state.tab==='queue'||state.busy&&state.tab==='eval'){e.preventDefault();e.returnValue=''}});
async function init(){
 cfg.examples.forEach((n,i)=>$('pick').append(new Option('作业 '+'ABCD'[i],n)));
 ['B0','F1','F2','F3','R1','R2','R3'].filter(v=>cfg.models[v]).forEach(v=>$('ver').append(new Option(v+'  '+roles[v[0]],v)));
 cfg.pool.forEach((n,j)=>$('studyPage').append(new Option('第 '+(j+1)+' 页',j)));
 proof();lock(true);
 try{
  await openStore();records=await io('records')||[];times=await io('times')||[];
  const r=await io('route');if(r&&cfg.models[r.v])state.route=r
 }catch(e){db=null;txt('storage','浏览器未开放本地存储，记录仅本次有效，请在关闭前导出。');$('storage').className='err'}
 updateRoute();drawQueue();lock(false);await recognize()
}
init().catch(report)

