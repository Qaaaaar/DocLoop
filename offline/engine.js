'use strict';
// 这个 Worker 只接收本页资源。WASM 模块和权重都来自 HTML，不读取任何网络地址。
let env, model;
const asBytes=(s)=>{if(Uint8Array.fromBase64)return Uint8Array.fromBase64(s);
  const a=atob(s), b=new Uint8Array(a.length);for(let i=0;i<a.length;i++) b[i]=a.charCodeAt(i);return b};
async function unzip(s){const stream=new Blob([asBytes(s)]).stream().pipeThrough(new DecompressionStream('gzip'));return new Uint8Array(await new Response(stream).arrayBuffer())}
const sha=async x=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',x)),b=>b.toString(16).padStart(2,'0')).join('');
async function startup(p){
  env=p.meta;
  const glueURL=URL.createObjectURL(new Blob([await unzip(p.glue)],{type:'text/javascript'}));
  ort.env.wasm.numThreads=1;ort.env.wasm.proxy=false;
  const wasmURL=URL.createObjectURL(new Blob([await unzip(p.wasm)],{type:'application/wasm'}));ort.env.wasm.wasmPaths={mjs:glueURL,wasm:wasmURL};
  ort.env.logLevel='error';
  return {ready:true};
}
async function unpack(v,kind,bytes){
  const m=env.models[v], a=await unzip(bytes['F3'+kind]);
  if(v!=='F3'){
    const patch=await unzip(bytes[v+kind]);let k=0;
    for(const [offset,n] of m[kind]){a.set(patch.subarray(k,k+n),offset);k+=n}
    if(k!==patch.length)throw Error('版本数据不完整');
  }
  if(await sha(a)!==m.weights[kind+'.onnx'])throw Error('模型校验失败，请重新获取完整网页');
  return a;
}
function session(bytes){return ort.InferenceSession.create(bytes,{executionProviders:['wasm'],graphOptimizationLevel:'all',enableCpuMemArena:true})}
async function load(p){
  if(!Object.hasOwn(env.models,p.v))throw Error('该模型未通过验证');
  if(model?.v===p.v)return {version:p.v};
  // 先初始化候选版本并试推理。只有两个网络都成功后才替换现有版本。
  const n={v:p.v};
  try{
    n.det=await session(await unpack(p.v,'det',p.bytes));n.rec=await session(await unpack(p.v,'rec',p.bytes));
    await infer(n.det,'images',new Float32Array(3*416*416),[1,3,416,416]);
    await infer(n.rec,'image',new Float32Array(3*48*320),[1,3,48,320]);
  }catch(e){await n.det?.release();await n.rec?.release();throw e}
  const prev=model;model=n;
  if(prev){await prev.det.release();await prev.rec.release()}
  return {version:p.v};
}
async function infer(net,key,arr,dims){
  const input=new ort.Tensor('float32',arr,dims);
  try{const result=await net.run({[key]:input});const y=result[net.outputNames[0]];
    const v={data:y.data,dims:y.dims};y.dispose();return v;
  }finally{input.dispose()}
}
const dec=new TextDecoder();
async function pixels(bytes,check=true){
  const raw_sha=await sha(bytes);if(check&&env.locked.includes(raw_sha))throw Error('该文件属于验证集或锁定测试集，不能作为反馈样本。');
  const bitmap=await createImageBitmap(new Blob([bytes]),{colorSpaceConversion:'none'});
  const w=bitmap.width,h=bitmap.height;
  if(!w||!h||w*h>25000000||Math.max(w,h)>16384){bitmap.close();throw Error('图片过大，请使用 2500 万像素以内的照片。')}
  const g=new OffscreenCanvas(w,h).getContext('2d',{willReadFrequently:true});
  g.fillStyle='white';g.fillRect(0,0,w,h);g.drawImage(bitmap,0,0);bitmap.close();
  const rgba=g.getImageData(0,0,w,h).data;
  g.canvas.width=g.canvas.height=1;
  const suffix=new TextEncoder().encode('('+h+', '+w+', 3)');
  const a=new Uint8Array(w*h*3+suffix.length);
  for(let i=0,k=0;i<rgba.length;i+=4){a[k++]=rgba[i+2];a[k++]=rgba[i+1];a[k++]=rgba[i]}
  a.set(suffix,w*h*3);
  return {a,w,h,raw_sha,hash:check?await sha(a):''};
}
// 定点双线性缩放与原项目 OpenCV 的 8 位图像预处理对齐。检测走 RGB，识别走 BGR。
function axis(src,dst,clip){
  const vals=new Int32Array(dst*4);
  for(let i=0;i<dst;i++){
    let q=Math.fround((i+.5)*(src/dst)-.5),j=Math.floor(q),f=Math.fround(q-j);
    if(clip&&(j<0||j>=src-1))f=0;
    const z=f*2048, c=(z%1===.5)?Math.round(z/2)*2:Math.round(z);
    vals.set([Math.max(0,Math.min(src-1,j)),Math.min(src-1,Math.max(0,j+1)),2048-c,c],i*4)
  }return vals
}
function resize(im,x,y,w,h,tw,th,t,base,ocr){
  const xs=axis(w,tw,true),ys=axis(h,th,false),row=ocr?320:tw,plane=row*th,a=im.a;
  for(let j=0;j<th;j++){
    const u=4*j,b0=ys[u+2],b1=ys[u+3],lo=((ys[u]+y)*im.w+x)*3,hi=((ys[u+1]+y)*im.w+x)*3;
    for(let i=0;i<tw;i++){
      const k=i*4,L=xs[k]*3,R=xs[k+1]*3,a0=xs[k+2],a1=xs[k+3],o=base+j*row+i;
      for(let c=0;c<3;c++){
        const p=(a[lo+L+c]*a0+a[lo+R+c]*a1)>>4, q=(a[hi+L+c]*a0+a[hi+R+c]*a1)>>4;
        const val=(((p*b0)>>16)+((q*b1)>>16)+2)>>2;
        t[o+(ocr?c:2-c)*plane]=ocr?Math.fround(val/127.5)-1:val/255;
      }
    }
  }
}
function overlap(a,b){
  const v=Math.max(0,Math.min(a[2],b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[3],b[3])-Math.max(a[1],b[1]));
  return v/((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-v||1);
}
async function detect(im,cut){
  const side=env.cfg.image,t=new Float32Array(3*side*side);
  resize(im,0,0,im.w,im.h,side,side,t,0,false);
  const {data:z,dims}=await infer(model.det,'images',t,[1,3,side,side]),n=dims[2],candidates=[];
  for(let i=0;i<n;i++){
    const score=z[4*n+i];if(score<=cut)continue;
    const w=z[i+2*n],h=z[i+3*n],x=Math.fround(z[i]-w/2),y=Math.fround(z[i+n]-h/2);
    candidates.push([x,y,Math.fround(x+w),Math.fround(y+h),score])
  }
  candidates.sort((a,b)=>b[4]-a[4]);
  const kept=[],out=[];
  for(const b of candidates){
    if(kept.some(r=>overlap(b,r)>env.cfg.nms))continue;
    kept.push(b);
    const xyxy=b.slice(0,4).map((u,j)=>Math.max(0,Math.min(1,Math.fround(u/side)))*(j%2?im.h:im.w));
    if(Math.min(xyxy[2]-xyxy[0],xyxy[3]-xyxy[1])>=2)out.push({xyxy,score:b[4]});
    if(kept.length>=100)break;
  }
  return out;
}
async function text(im,boxes){
  // 按题裁剪，保留宽高比并右侧补零。CTC 解码先去相邻重复，再丢掉 blank。
  for(let i=0;i<boxes.length;i+=16){
    const batch=boxes.slice(i,i+16),size=3*48*320,t=new Float32Array(batch.length*size);
    batch.forEach((b,k)=>{
      const r=b.xyxy,x=Math.max(0,Math.floor(r[0])),y=Math.max(0,Math.floor(r[1]));
      const w=Math.min(im.w,Math.ceil(r[2]))-x,h=Math.min(im.h,Math.ceil(r[3]))-y;
      resize(im,x,y,w,h,Math.min(320,Math.ceil(48*w/h)),48,t,k*size,true)
    });
    const {data:z,dims:[,frames,classes]}=await infer(model.rec,'image',t,[batch.length,3,48,320]);
    batch.forEach((b,k)=>{
      let prev=-1,str='',sum=0,count=0;
      for(let j=0;j<frames;j++){
        const o=(k*frames+j)*classes;let a=0;
        for(let c=1;c<classes;c++)if(z[o+c]>z[o+a])a=c;
        if(a&&a!==prev){str+=env.chars[a];sum+=z[o+a];count++}prev=a;
      }
      b.text=str;b.confidence=count?sum/count:0;
    })
  }
  return boxes;
}
async function predict(p){
  const im=await pixels(p.image);const t=performance.now(),boxes=await detect(im,env.cfg.conf);
  if(!p.detOnly)await text(im,boxes);
  return {boxes,ms:Math.round(performance.now()-t),hash:im.hash,raw_sha:im.raw_sha,w:im.w,h:im.h,model:model.v,dataset:env.models[model.v].dataset}
}
let lock;
async function evaluate(p){
  // 评估入口仅读锁定页，输出累计评分所需的计数，不向反馈队列提供图像或真值。
  if(model.v!=='B0')throw Error('回放需要 B0');
  if(!lock){
    const raw=await unzip(p.lock);if(await sha(raw)!==env.lockSHA)throw Error('测试锁校验失败');
    lock=JSON.parse(dec.decode(raw));
  }
  const im=await pixels(p.image,false),bytes=await unzip(p.gt);
  if(im.raw_sha!==lock[p.id][0]||await sha(bytes)!==lock[p.id][1])throw Error('测试集图像或标注已改变');
  const gt=JSON.parse(dec.decode(bytes)),d=await detect(im,env.cfg.ap_min_conf);
  const truth=gt.boxes.map(x=>x.xyxy),used=new Set();
  let tp=0,fp=0;
  const curve=d.map(b=>{
    let max=0,ix=-1;
    truth.forEach((x,i)=>{if(!used.has(i)){let v=overlap(x,b.xyxy);if(v>max){max=v;ix=i}}});
    const ok=max>=.5;if(ok)used.add(ix);
    if(b.score>=env.cfg.conf)ok?tp++:fp++;
    return [b.score,+ok]
  });
  const targets=gt.ocr.map(i=>gt.boxes[i]);
  const pred=await text(im,targets.map(b=>({xyxy:b.xyxy})));
  return {n:truth.length,tp,fp,curve,total:targets.length,correct:targets.filter((b,j)=>pred[j].text===b.text).length}
}
onmessage=async ({data:{id,op,p}})=>{
  try{const v=await ({startup,load,predict,evaluate})[op](p);postMessage({id,v})}
  catch(e){postMessage({id,error:String(e.message||e)})}
};


