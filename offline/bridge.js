'use strict';
const $=id=>document.getElementById(id),cfg=JSON.parse($('manifest').textContent),asset=id=>$('b-'+id).textContent;
function base64(s){
  if(Uint8Array.fromBase64)return Uint8Array.fromBase64(s);
  const v=atob(s),b=new Uint8Array(v.length);for(let i=0;i<v.length;i++)b[i]=v.charCodeAt(i);return b
}
async function decompress(s){return new Response(new Blob([base64(s)]).stream().pipeThrough(new DecompressionStream('gzip'))).text()}
let worker,seq=0,active=null,waiters=new Map();
function call(op,p){
  let id=++seq;return new Promise((resolve,reject)=>{
    waiters.set(id,{resolve,reject});worker.postMessage({id,op,p})
  })
}
function stopEngine(){
  for(const w of waiters.values())w.reject(Error('操作已取消'));waiters.clear();
  worker?.terminate();worker=null;active=null
}
async function boot(){
  if(worker)return;
  if(!window.Worker||!window.OffscreenCanvas||!window.DecompressionStream||!crypto.subtle)throw Error('当前浏览器不支持本地推理。请用新版 Chrome 或 Edge 直接打开下载后的 HTML。');
  const ort=(await decompress(asset('ort'))).replace(/\/\/# sourceMappingURL=.*$/m,'');
  const url=URL.createObjectURL(new Blob([ort,'\n',$('engine').textContent],{type:'text/javascript'}));
  worker=new Worker(url);URL.revokeObjectURL(url);
  worker.onmessage=({data:d})=>{const w=waiters.get(d.id);if(!w)return;waiters.delete(d.id);d.error?w.reject(Error(d.error)):w.resolve(d.v)};
  worker.onerror=()=>stopEngine();
  await call('startup',{meta:cfg,glue:asset('glue'),wasm:asset('wasm')});
}
async function ensure(v){
  await boot();if(active===v)return;
  const bytes={};for(const name of new Set(['F3',v]))for(const s of ['det','rec'])bytes[name+s]=asset(name+s);
  const result=await call('load',{v,bytes});active=result.version
}
function sample(id){if(!cfg.pool.includes(id))throw Error('样例不在候选池内');return new Blob([base64(asset('sample'+id))],{type:'image/jpeg'})}
function score(rows){
 const curve=rows.flatMap(r=>r.curve).sort((a,b)=>b[0]-a[0]),sum=k=>rows.reduce((a,r)=>a+r[k],0);
 const n=sum('n'),total=sum('total'),correct=sum('correct');
 let tp=0;const ap=new Float64Array(101);
 curve.forEach(([,ok],idx)=>{tp+=ok;const prec=tp/(idx+1);for(let j=0;j<=100&&tp/n>=j*.01;j++)if(prec>ap[j])ap[j]=prec});
 return {map:ap.reduce((a,b)=>a+b,0)/101,exact:correct/total,n,total,correct,miss:n-sum('tp'),fp:sum('fp')}
}
async function testPage(id,i){
 return call('evaluate',{image:base64(asset('t'+id)),gt:asset('g'+id),id,lock:i===0?asset('lock'):null})
}

