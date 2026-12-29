const {chromium}=require('playwright'),{pathToFileURL}=require('url'),path=require('path'),fs=require('fs'),assert=require('assert');
const src=process.argv[2]||'demo.html',test=process.argv[3]||'basic',edge=process.argv[4]==='edge';
(async()=>{
 const b=await chromium.launch({executablePath:edge?'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe':'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const p=await b.newPage({viewport:{width:1410,height:925},offline:true,acceptDownloads:true}),issues=[];
 p.setDefaultTimeout(30000);p.on('pageerror',e=>{issues.push(e.message);console.log('error',e.message.slice(0,300))});p.on('console',m=>console.log(m.type(),m.text().slice(0,250)));
 p.on('request',r=>{if(!/^(file:|data:|blob:)/.test(r.url()))issues.push(r.url())});
 const load=async()=>{await p.waitForFunction(()=>document.querySelector('#alert').textContent||document.querySelector('.entry')&&!document.querySelector('#go').disabled);if(await p.innerText('#alert'))throw Error(await p.innerText('#alert'));console.log(await p.innerText('#info'))};
 const shot=async s=>await p.screenshot({path:test+'-'+s+'.png',fullPage:true}),click=q=>p.click(q),tab=k=>click('button[data-tab='+k+']'),idle=()=>p.waitForFunction(()=>!document.querySelector('#go').disabled);
 const dl=async s=>{const wait=p.waitForEvent('download');await click(s);return fs.readFileSync(await (await wait).path(),'utf8')};
 try{
 await p.goto(pathToFileURL(path.resolve(src)).href);await load();
 if(test==='replay'){
   await tab('eval');await click('#play');await p.waitForFunction(()=>document.getElementById('progress').textContent.startsWith('1 /')||document.querySelector('#alert').textContent);console.log('Started'); const ping=setInterval(async()=>console.log(await p.innerText('#progress').catch(()=>'')),30000);ping.unref();
   await p.waitForFunction(()=>!document.querySelector('#saveEval').disabled||document.querySelector('#alert').textContent,null,{timeout:600000});
   clearInterval(ping);console.log(await p.innerText('#evalMsg'));const data=JSON.parse(await dl('#saveEval'));fs.writeFileSync('replay-test.json',JSON.stringify(data));console.log(data.result);assert(data.pages.length===59);await shot('finished');
 }else if(test==='models'){
   for(const v of ['B0','F1','R1','F2','R2','R3','F3']){await p.selectOption('#ver',v);await click('#switch');await load();assert((await p.innerText('#info')).includes(v))}
   for(const k of ['379','59','284']){await p.selectOption('#pick',k);await load();console.log(k,await p.innerText('#total'))}
   await p.setViewportSize({width:390,height:844});await shot('narrow');assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 }else{
   assert.equal(await p.innerText('#total'),'30 框');
   await p.locator('.entry').nth(3).click();await p.fill('#fix','42*28=1176');await click('#bad');await idle();await click('#bad');await idle();
   assert.equal(await p.innerText('#pending'),'1');console.log('duplicate',await p.innerText('#msg'));await shot('home');
   await p.selectOption('#ver','B0');await click('#switch');await load();assert((await p.innerText('#info')).includes('B0'));await click('#back');await load();assert((await p.innerText('#info')).includes('F3'));
   await p.reload();await load();assert.equal(await p.innerText('#pending'),'1');
   await tab('queue');await idle();await shot('queue');assert.equal(await p.inputValue('#newText'),'42*28=171');await p.fill('#newText','42*28=1176');await click('#saveQ');await idle();
   assert.equal(await p.innerText('#badge'),'0');
   const ls=JSON.parse(await dl('#exportLS'));assert(ls[0].annotations[0].result.some(t=>t.value.text?.[0]==='42*28=1176'));const back=JSON.parse(await dl('#export'));assert.equal(back.records.length,1);console.log('stored backup/labels',ls[0].predictions[0].result.length);
   await tab('study');await p.fill('#person','A01');await click('#start');await p.waitForFunction(()=>!document.querySelector('#submit').disabled);const box=await p.locator('#edit').boundingBox();
   await p.mouse.move(box.x+40,box.y+50);await p.mouse.down();await p.mouse.move(box.x+160,box.y+100,{steps:3});await p.mouse.up();console.log(await p.innerText('#picTitle'));
   await click('#submit');await idle();await click('#start');await p.waitForFunction(()=>!document.querySelector('#submit').disabled);await shot('study');await click('#submit');await idle();console.log(await dl('#csv'));
   await tab('eval');await idle();await shot('eval');await click('#play');await p.waitForFunction(()=>document.getElementById('progress').textContent.startsWith('1 /')||document.querySelector('#alert').textContent);await click('#cancel');await idle();assert((await p.innerText('#evalMsg')).includes('已停止'));
   await tab('home');await p.setInputFiles('#file',path.join(process.env.DOCROOT,'data/images/24.jpg'));await load();assert((await p.innerText('#info')).includes('24.jpg'));
   await p.setInputFiles('#file',path.join(process.env.DOCROOT,'data/images/454.jpg'));await idle();console.log('blocked',await p.innerText('#alert'));assert((await p.innerText('#alert')).includes('锁定测试集'));await shot('protected');
 }
 assert.deepEqual(issues,[]);console.log('PASS',test)
 }catch(e){await shot('failed');console.log((await p.innerText('body')).slice(0,480));throw e}finally{await b.close()}
})().catch(e=>{console.error(e.message.slice(0,700));process.exitCode=1})
