#!/usr/bin/env node
/* Real Chromium, private loopback fixture. Uses the actual pinned LuCI DOM,
 * poll, RPC parser, actual Vantage kv and integrated staged frontend hooks.
 * Not a full LuCI session nor a physical device. No production I/O. */
const fs=require('fs'),path=require('path'),assert=require('assert'),http=require('http');
const {chromium}=require('playwright');
const root=path.resolve(process.argv[2]);
const lr=path.join(root,'feeds/luci/modules/luci-base/htdocs/luci-static/resources');
const vr=path.join(root,'feeds/vantage/luci-app-vantage/htdocs/luci-static/resources');
const read=p=>fs.readFileSync(p,'utf8');
const luci=read(path.join(lr,'luci.js')),rpcSource=read(path.join(lr,'rpc.js')),kit=read(path.join(vr,'vantage/kit.js'));
const v=read(path.join(vr,'view/vantage/overview.js'));
const standard=read(path.join(root,'package/wood/luci-app-airoha-npu/htdocs/luci-static/resources/view/status/include/27_airoha_npu.js'));
function between(s,a,b){const i=s.indexOf(a),j=s.indexOf(b,i+1);assert(i>=0&&j>i,[a,b]);return s.slice(i,j);}
const domSrc=between(luci,'const DOM = Class.singleton','const Session = Class.singleton');
const pollSrc=between(luci,'const Poll = Class.singleton','const DOM = Class.singleton');
const kvSrc=between(kit,'function kv(','function alsoLine(');
const common=between(v,'/* JRCCP_NPU_SUMMARY_BEGIN */','/* JRCCP_NPU_REFRESH_END */');
const hooks='refreshJrccpNpu(self.el && self.el.npuSummary);\n\t\tpoll.add(function() { return refreshJrccpNpu(self.el && self.el.npuSummary); }, 60);';
assert(v.includes(hooks)&&v.includes('if (!document.hidden) refreshJrccpNpu(self.el && self.el.npuSummary, true);'));
const data={npu_loaded:true,ppe_npu_attached:false,npu_version:'0.5',npu_cores:8,offload_bound:0,npu_clock_hz:720000000,bound_packets:null,bound_bytes:null};
let requests=0,fail=false;
const server=http.createServer((req,res)=>{
 if(req.method==='POST'&&req.url==='/admin/ubus'){
  let b=''; req.on('data',s=>b+=s);req.on('end',()=>{
   const j=JSON.parse(b);assert.deepEqual(j.params,['fixture-session','luci.airoha_npu','getSummary',{}]);
   requests++;res.setHeader('Content-Type','application/json');res.end(JSON.stringify({jsonrpc:'2.0',id:j.id,result:fail?[6]:[0,data]}));
  });
 }else{res.setHeader('Content-Type','text/html');res.end('<html><body><dl id="npu"></dl><div id="standard"></div></body></html>');}
});
(async()=>{
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const opts={headless:true,args:['--no-sandbox','--disable-dev-shm-usage']};
 if(process.env.NPU_CHROMIUM_MODULE){
   const c=(await import(process.env.NPU_CHROMIUM_MODULE)).default;opts.executablePath=await c.executablePath();opts.args=c.args.concat(opts.args);
 }else if(process.env.NPU_CHROMIUM_EXECUTABLE)opts.executablePath=process.env.NPU_CHROMIUM_EXECUTABLE;
 const browser=await chromium.launch(opts),page=await browser.newPage();const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 try{
  await page.goto('http://127.0.0.1:'+server.address().port);
  await page.evaluate(({domSrc,pollSrc,kvSrc,common,rpcSource,standard,hooks})=>{
   const Class={singleton:x=>x},env={pollinterval:5};
   const DOM=new Function('Class',domSrc+'return DOM;')(Class),E=DOM.create.bind(DOM);
   const kv=new Function('E','fmt',kvSrc+'return kv;')(E,{DASH:'-'});
   const Poll=new Function('Class','env',pollSrc+'return Poll;')(Class,env);
   const L={env:{sessionid:'fixture-session'},url:()=>'/admin/ubus',isObject:x=>x&&typeof x==='object',raise:(_,...args)=>{throw new Error(args.join(' '))},bind:(fn,...args)=>fn.bind(...args)};
   const request={post:async(url,body)=>{const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const j=await r.json();return {ok:r.ok,status:r.status,statusText:r.statusText,json:()=>j};}};
   const rpc=new Function('baseclass','request','L','_',rpcSource)({extend:x=>x},request,L,x=>x);
   const clock={time:1000},DateMock={now:()=>clock.time};
   const node=document.getElementById('npu'),self={el:{npuSummary:node}};
   Poll.tick=1;Poll.timer=123; // existing global scheduler missed tick0
   const plugin=new Function('rpc','E','kv','dom','Date','poll','self',common+hooks+'\nreturn {refresh:refreshJrccpNpu,rows:jrccpNpuRows,state:jrccpNpuState};')(rpc,E,kv,DOM,DateMock,Poll,self);
   const std=new Function('baseclass','rpc','E','Date',standard)({extend:x=>x},rpc,E,DateMock);
   window.fixture={plugin,DOM,E,kv,Poll,node,self,std,clock};
  },{domSrc,pollSrc,kvSrc,common,rpcSource,standard,hooks});
  await page.waitForFunction(()=>document.getElementById('npu').innerText.includes('0.5'));
  assert.equal(requests,1);assert((await page.locator('#npu').innerText()).includes('8'));
  assert((await page.locator('#npu').innerText()).includes('未接入')); assert((await page.locator('#npu').innerText()).includes('720.0 MHz'));
  await page.evaluate(()=>{let f=window.fixture;f.Poll.tick=60;f.Poll.step()});
  assert.equal(requests,1); // first poll collision suppressed
  // Actual DOM node replacement, not just object mock; keep last result.
  await page.evaluate(()=>{let f=window.fixture,n=document.createElement('dl');n.id='npu';f.node.replaceWith(n);f.node=n;f.self.el.npuSummary=n;return f.plugin.refresh(n)});
  assert((await page.locator('#npu').innerText()).includes('0.5'));assert.equal(requests,1);
  fail=true;await page.evaluate(()=>{let f=window.fixture;f.clock.time+=60000;return f.plugin.refresh(f.node)});
  assert((await page.locator('#npu').innerText()).includes('0.5'));assert((await page.locator('#npu').innerText()).includes('上次有效值'));
  assert.equal(await page.locator('#npu').getAttribute('data-npu-state'),'stale');
  fail=false;await page.evaluate(()=>{let f=window.fixture;f.clock.time+=60000;return f.plugin.refresh(f.node,true)});
  assert.equal(await page.locator('#npu').getAttribute('data-npu-state'),'current');assert.equal(requests,3);
  console.log('PASS staged Vantage render hook immediate, exact typed synthetic fixture values, real browser DOM replacement, duplicate suppressed, HTTP error retains/stale, resume recovery');
  await page.evaluate(async()=>{let f=window.fixture;f.DOM.content(document.getElementById('standard'),await f.std.render(await f.std.load()))});
  assert((await page.locator('#standard').innerText()).includes('0.5'));assert.equal(requests,4);
  fail=true;await page.evaluate(async()=>{let f=window.fixture;f.clock.time+=60000;f.DOM.content(document.getElementById('standard'),f.std.render(await f.std.load()))});
  assert((await page.locator('#standard').innerText()).includes('上次有效值'));assert((await page.locator('#standard').innerText()).includes('8'));
  assert.equal(requests,5);
  fail=false;Object.assign(data,{ppe_npu_attached:true,offload_bound:5,bound_packets:12345,bound_bytes:678901});
  await page.evaluate(async()=>{let f=window.fixture;f.clock.time+=60000;await f.plugin.refresh(f.node,true);f.DOM.content(document.getElementById('standard'),f.std.render(await f.std.load()));});
  for(const sel of ['#npu','#standard']){
    const s=await page.locator(sel).innerText();assert(s.includes('720.0 MHz')&&s.includes('12345')&&s.includes('678901')&&s.includes('0–5 条'),s);
  }
  assert.equal(requests,7);assert.deepEqual(errors,[]);
  console.log('PASS actual staged standard LuCI first load and failed RPC preserves last valid and labels stale; zero page errors');
 }finally{await browser.close();server.close()}
})().catch(e=>{console.error(e);server.close();process.exit(1)});
