'use strict';
const fs = require('fs'), assert = require('assert'), vm = require('vm'), path = require('path');
const src = fs.readFileSync(process.argv[2] || path.join(__dirname,'../htdocs/luci-static/resources/view/jrccp-multidial/index.js'),'utf8');
const calls = [], notices = [];
function E(tag, attrs, children) {
    if (Array.isArray(attrs) || typeof attrs === 'string') { children=attrs;attrs={}; }
    attrs=attrs || {};
    const el={tag,attrs,children: Array.isArray(children) ? children : [children],disabled: false};
    if (tag==='select') el.value=(el.children.find(c=>c && c.attrs && c.attrs.selected) || el.children[0]).attrs.value;
    return el;
}
let allow=true, proxy=false;
const context={ E, L:{url:x=>'/cgi-bin/luci/'+x}, _:s=>s, window:{confirm:()=>allow, setTimeout:()=>{}, location:{reload:()=>{}}},
    rpc:{declare:spec=>(...args)=>{
        calls.push([spec.object,spec.method,args]);
        return Promise.resolve(spec.method==='status'?{candidates:[{name:'wan',device:'eth0',up:true}],sessions:[],balance_configured:false,proxy_blocked:proxy}:spec.method==='preview'?{ok:true,preview:'fixtureToken'}:{ok:true,changed:true});
    }},
    ui:{addNotification:(_,msg,kind)=>notices.push([msg,kind])}, view:{extend:x=>x}
};
const v=vm.runInNewContext('(function(){'+src+'})()',context);
function all(root,tag){
    if (!root || typeof root!=='object') return [];
    return (root.tag===tag?[root]:[]).concat((root.children||[]).flatMap(c=>all(c,tag)));
}
(async()=>{
    const data=await v.load();const dom=v.render(data);
    const [wan,count]=all(dom,'select');
    const [apply,off]=all(dom,'button');
    assert.strictEqual(count.value,'1');
    assert.strictEqual(wan.value,'');
    count.value='3';
    await apply.attrs.click();
    assert.strictEqual(calls.length,1); // missing selected WAN is rejected in the frontend
    const [balance]=all(dom,'input');
    assert.strictEqual(balance.checked,false);
    wan.value='wan';allow=false;await apply.attrs.click();assert.strictEqual(calls.length,2);
    assert.strictEqual(calls[1][1],'preview');
    allow=true;await apply.attrs.click();
    assert.deepStrictEqual(JSON.parse(JSON.stringify(calls[2])),['jrccp.multidial','preview',['wan',3,false]]);
    assert.deepStrictEqual(JSON.parse(JSON.stringify(calls[3])),['jrccp.multidial','apply',['wan',3,false,'fixtureToken']]);
    balance.checked=true;
    await apply.attrs.click();
    assert.deepStrictEqual(JSON.parse(JSON.stringify(calls[4])),['jrccp.multidial','preview',['wan',3,true]]);
    assert.deepStrictEqual(JSON.parse(JSON.stringify(calls[5])),['jrccp.multidial','apply',['wan',3,true,'fixtureToken']]);
    await off.attrs.click();
    assert.deepStrictEqual(JSON.parse(JSON.stringify(calls[6])),['jrccp.multidial','preview',['',1,false]]);
    assert.deepStrictEqual(JSON.parse(JSON.stringify(calls[7])),['jrccp.multidial','apply',['',1,false,'fixtureToken']]);
    assert.strictEqual(all(dom,'a').length,3);
    proxy=true; const blocked=v.render(await v.load());
    const [w,c]=all(blocked,'select');w.value='wan';c.value='2';all(blocked,'input')[0].checked=true;
    let len=calls.length; await all(blocked,'button')[0].attrs.click();assert.strictEqual(calls.length,len);
    console.log('PASS LuCI view unified entry, default off, missing source, preview/confirm, explicit balance and proxy refusal, advanced/status nav');
})().catch(e=>{console.error(e);process.exit(1)});
