'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const nativeRoot=process.argv[2];
if(process.argv[3]||process.argv[4]){
 assert(process.argv[3] && process.argv[4], 'supply both actual menu files');
 const nm=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
 const jm=JSON.parse(fs.readFileSync(process.argv[4],'utf8'));
 assert(!Object.keys(nm).some(k=>k==='admin/network/mwan3'||k.startsWith('admin/network/mwan3/')),'duplicate native config menu');
 for(const page of ['globals','interface','member','policy','rule','notify']){
  const entry=nm['admin/network/jrccp-multidial/'+page];
  assert(entry && entry.action && entry.action.path==='mwan3/network/'+page,page+' native submenu');
  assert(entry.depends.acl.includes('luci-app-mwan3'),page+' ACL');
 }
 for(const page of ['overview','detail','diagnostics','troubleshooting'])
  assert(nm['admin/status/mwan3/'+page],page+' native status menu');
 assert(jm['admin/network/jrccp-multidial'].action.type==='firstchild');
 assert(jm['admin/network/jrccp-multidial/overview'].action.path==='jrccp-multidial/index');
 console.log('PASS actual menus one config parent, native advanced/status and ACLs retained');
}
function E(tag,attrs,children) {
    if(Array.isArray(tag)) return {children:tag};
    if(typeof attrs==='string'||Array.isArray(attrs)) {children=attrs;attrs={};}
    return {tag,attrs:attrs||{},children:Array.isArray(children)?children:[children]};
}
function all(n,tag) {
    if(!n||typeof n!=='object') return [];
    return (n.tag===tag?[n]:[]).concat((n.children||[]).flatMap(x=>all(x,tag)));
}
(async()=>{
 for(const page of ['globals','interface','member','policy','rule','notify']){
  // Execute actual content (including LuCI jsmin output) rather than match
  // whitespace-sensitive source snippets.
  const source=fs.readFileSync(path.join(nativeRoot,page+'.js'),'utf8');
  for(const managed of [false,true]){
   const uci={load:async()=>{},sections:()=>managed?[{'.name':'fixture',jrccp_owner:'jrccp-multidial-mwan3-v1'}]:[{'.name':'other',custom:'untouched'}]};
   let map;
   const opt={value:()=>{},depends:()=>{}};
   const f={Map:class{constructor(){map=this;} section(){return {option:()=>Object.create(opt)}} render(){return this;}}};
   const c={E,_:s=>s,L:{resolveDefault:async x=>x,hasViewPermission:()=>true},uci,mdUci:uci,fs:{stat:async()=>({}),read:async()=>'',exec_direct:async()=>''},form:f,
     view:{extend:o=>{if(!('handleSave'in o))o.handleSave=()=>{};if(!('handleSaveApply'in o))o.handleSaveApply=()=>{};if(!('handleReset'in o))o.handleReset=()=>{};return o;}}};
   vm.createContext(c);vm.runInContext('String.prototype.format=function(){return this;}',c);
   const obj=vm.runInContext('(function(){'+source+'})()',c);
   const data=await obj.load();
   assert.strictEqual(obj.jrccpManaged,managed,page);
   assert.strictEqual(obj.handleSave===null,managed,page);
   if(page!=='notify'){
      assert.strictEqual(obj.handleSaveApply===null,managed,page);
      assert.strictEqual(obj.handleReset===null,managed,page);
      const rendered=obj.render(data);
      assert(map && rendered===map,page+': native map did not render');
      assert.strictEqual(map.readonly===true,managed,page+': actual rendered Map readonly');
   } else {
      // Notify's stock page already has no SaveApply/Reset; verify textarea
      // disabled behavior rather than only button visibility.
      const rendered=obj.render(data);
      const fields=all(rendered,'textarea');
      assert.strictEqual(fields.length,1,page);
      assert.strictEqual(fields[0].attrs.disabled===true,managed,page+': actual textarea disabled');
   }
  }
  console.log('PASS native',page,'managed readonly / unmanaged editable (semantic)');
 }
})().catch(e=>{console.error(e);process.exit(1)});
