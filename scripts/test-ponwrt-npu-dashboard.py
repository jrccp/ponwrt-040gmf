#!/usr/bin/env python3
"""Regression of actual staged RPC and both rendered summaries; no hardware access."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

root=Path(sys.argv[1])
npu=root/'package/wood/luci-app-airoha-npu'
backend=npu/'root/usr/libexec/rpcd/luci.airoha_npu'
include=npu/'htdocs/luci-static/resources/view/status/include/27_airoha_npu.js'
view=root/'feeds/vantage/luci-app-vantage/htdocs/luci-static/resources/view/vantage/overview.js'
acl=json.loads((npu/'root/usr/share/rpcd/acl.d/luci-app-airoha-npu-summary.json').read_text())
checks=0
def check(cond,label):
    global checks
    assert cond,label
    checks+=1
    print('PASS',label)

with tempfile.TemporaryDirectory(prefix='npu-summary-fixture-') as d:
    temp=Path(d); drivers=temp/'drivers'; ppe=temp/'ppe'; clock=temp/'clk_rate'
    ppe.mkdir(); drivers.mkdir()
    # Use actual staged original RPC; substitute only test data roots and
    # unrelated OpenWrt function library import. No actual sysfs/debugfs/devmem.
    source=backend.read_text()
    for old,new in [('. /lib/functions.sh',': # test fixture'),('local drivers="/sys/bus/platform/drivers"',f'local drivers="{drivers}"'),('local ppe="/sys/kernel/debug/ppe"',f'local ppe="{ppe}"'),('local clock="/sys/kernel/debug/clk/npu/clk_rate"',f'local clock="{clock}"')]:
        assert source.count(old)==1,old
        source=source.replace(old,new,1)
    mock=temp/'rpc'; mock.write_text(source)
    def rpc():
        p=subprocess.run(['sh',str(mock),'call','getSummary'],capture_output=True,text=True,check=True)
        return json.loads(p.stdout)
    methods=json.loads(subprocess.run(['sh',str(mock),'list'],capture_output=True,text=True,check=True).stdout)
    check(methods['getSummary']=={},'actual RPC advertises one fixed no-arg getSummary')
    check(set(methods)=={'getSummary','getStatus','getPpeEntries','getTokenInfo','getFrameEngine'},'only five fixed read-only methods registered')
    for method in ('setGovernor','setMaxFreq','setOverclock'):
        denied=json.loads(subprocess.run(['sh',str(mock),'call',method],input='{}\n',capture_output=True,text=True,check=True).stdout)
        check(denied=={'error':'Invalid method'},'removed write RPC rejected: '+method)
    native_acl=json.loads((npu/'root/usr/share/rpcd/acl.d/luci-app-airoha-npu.json').read_text())['luci-app-airoha-npu']
    check('write' not in native_acl and set(native_acl['read']['ubus']['luci.airoha_npu'])==set(methods)-{'getSummary'},'original SoC ACL now read-only')
    native_view=(npu/'htdocs/luci-static/resources/view/airoha_npu/status.js').read_text()
    check(not any(x in native_view for x in ('setGovernor','setMaxFreq','setOverclock','renderOcControls','renderGovSelect','renderMaxFreqSelect')) and 'airoha-npu-governor-value' in native_view and 'airoha-npu-maxfreq-value' in native_view,'hardware controls removed, governor/frequency displayed read-only')

    check(acl=={'luci-app-airoha-npu-summary':{'description':'Read only compact NPU/PPE dashboard summary','read':{'ubus':{'luci.airoha_npu':['getSummary']}}}},'separate narrow read-only ACL')
    check(rpc()==dict(npu_loaded=False,ppe_npu_attached=None,npu_version=None,npu_cores=None,offload_bound=None,npu_clock_hz=None,bound_packets=None,bound_bytes=None),'known unbound driver vs unreadable PPE, firmware unknown')
    device=drivers/'airoha-npu'/'1e900000.npu'; device.mkdir(parents=True)
    (device/'fw_version').write_text('0.5\n')
    (device/'num_cores').write_text('8\n')
    clock.write_text('720000000\n')
    (ppe/'config').write_text('npu_attached: 1\ngdm2_fwd_cfg: 02000003\n')
    (ppe/'bind').write_text('0000a BND IPv4 HNAPT orig=private tuple packets=10 bytes=1000\n0000b BND IPv6 5T orig=another tuple packets=20 bytes=2000\n')
    state=rpc()
    check(state==dict(npu_loaded=True,ppe_npu_attached=True,npu_version='0.5',npu_cores=8,offload_bound=2,npu_clock_hz=720000000,bound_packets=30,bound_bytes=3000),'attached driver/PPE, cached driver version and exact BND count; no addresses returned')
    (ppe/'bind').write_text('0000a BND IPv4 HNAPT orig=private tuple\n')
    s=rpc(); check(s['offload_bound']==1 and s['bound_packets'] is None and s['bound_bytes'] is None,'missing stats not interpreted as zero')
    (ppe/'bind').write_text('0000a BND IPv4 HNAPT packets=9007199254740992 bytes=1000\n')
    s=rpc(); check(s['offload_bound']==1 and s['bound_packets'] is None,'overflow fails closed')
    (ppe/'bind').write_text('0000a BND IPv4 HNAPT packets=2 bytes=200 packets=3\n')
    s=rpc(); check(s['offload_bound']==1 and s['bound_packets'] is None,'ambiguous duplicate stats fail closed')
    (ppe/'bind').write_text('')
    s=rpc();check(s['offload_bound']==0 and s['bound_packets']==0 and s['bound_bytes']==0,'attached readable empty BND table correctly zero')
    clock.write_text('720000000\nINVALID')
    check(rpc()['npu_clock_hz'] is None,'malformed clock not inserted')
    clock.write_text('720000000\n')
    (ppe/'config').write_text('npu_attached: 0\n')
    s=rpc(); check(s['offload_bound']==0 and s['bound_packets'] is None and s['bound_bytes'] is None,'detached stats unavailable rather than false zero')
    (ppe/'config').write_text('npu_attached: 0\n')
    (ppe/'bind').write_text('unsupported format\n')
    s=rpc()
    check(s['npu_loaded'] is True and s['ppe_npu_attached'] is False and s['offload_bound'] is None,'driver bound but PPE detached and malformed table unknown')
    (ppe/'config').write_text('npu_attached: 1\nnpu_attached: 0\n')
    check(rpc()['ppe_npu_attached'] is None,'ambiguous PPE config unknown')
    (device/'fw_version').write_text('0.5\n"bad"\n')
    (device/'num_cores').write_text('-1\n')
    s=rpc()
    check(s['npu_version'] is None and s['npu_cores'] is None,'malformed kernel fields never inserted into JSON')
    (device/'fw_version').write_text('0.5\n')
    (drivers/'airoha-npu'/'2.npu').mkdir()
    s=rpc()
    check(s['npu_loaded'] is True and s['npu_version'] is None,'multiple bound devices not assigned arbitrary version')
    (drivers/'airoha-npu'/'2.npu').rmdir()
    (ppe/'bind').unlink(); (ppe/'config').unlink()
    s=rpc()
    check(s['offload_bound'] is None and s['ppe_npu_attached'] is None,'missing debugfs not misreported zero')

    # Execute actual standard include and the exact Vantage shared/refresh
    # functions in a DOM/RPC fixture; use no fabricated full dashboard source.
    js=temp/'test.js'
    js.write_text(r'''
const fs=require('fs'), assert=require('assert');
const [stdPath, vtPath]=process.argv.slice(2);
const std=fs.readFileSync(stdPath,'utf8'), vt=fs.readFileSync(vtPath,'utf8');
const mk=(tag,attr,children)=>({tag,attr,children});
const dom={content(n,children){n.children=children}};
const kv=(label,value)=>({label,value});
let calls=0, fail=false, now=100, response={npu_loaded:true,ppe_npu_attached:false,offload_bound:0,npu_version:'0.5',npu_cores:8,npu_clock_hz:720000000,bound_packets:null,bound_bytes:null};
const rpc={declare(o){
  assert.equal(o.object,'luci.airoha_npu'); assert.equal(o.method,'getSummary');
  assert.equal(o.reject,true); assert.equal(o.nobatch,true);
  return function(){calls++; return fail?Promise.reject(new Error('offline')):Promise.resolve(response);};
}};
const document={hidden:false};
const DateMock={now:()=>now};
const view=new Function('baseclass','rpc','E','Date',std)({extend:o=>o},rpc,mk,DateMock);
const vcommon=vt.slice(vt.indexOf('/* JRCCP_NPU_SUMMARY_BEGIN */'),vt.indexOf('/* JRCCP_NPU_SUMMARY_END */'));
const vrefresh=vt.slice(vt.indexOf('/* JRCCP_NPU_REFRESH_BEGIN */'),vt.indexOf('/* JRCCP_NPU_REFRESH_END */'));
assert(vcommon.length>500&&vrefresh.length>250);
const v=new Function('rpc','E','doc','document','dom','kv','Date',vcommon+vrefresh+'\nreturn {rows:jrccpNpuRows,refresh:refreshJrccpNpu,state:jrccpNpuState};')(rpc,mk,null,document,dom,kv,DateMock);
function flat(o){return JSON.stringify(o);}
(async()=>{
  assert.equal((await view.load()).offload_bound,0); assert.equal(calls,1);
  assert(flat(view.render(response)).includes('"0"')); assert(flat(view.render(response)).includes('720.0 MHz'));
  now+=5000; await view.load(); assert.equal(calls,1); console.log('PASS standard poll cache avoids repeated RPC within 60s');
  now+=55000; fail=true; assert.equal((await view.load()).offload_bound,0); assert.equal(calls,2);
  assert(flat(view.render(response)).includes('上次有效值'));
  now+=10; await view.load(); assert.equal(calls,2); console.log('PASS standard failed RPC retains last valid with stale marker and throttled');
  let rows=v.rows({npu_loaded:true,ppe_npu_attached:false,offload_bound:0,npu_version:'0.5',npu_cores:8});
  assert.equal(rows[0][1],'已绑定'); assert.equal(rows[1][1],'未接入'); assert.equal(rows[2][1],'0'); assert.equal(rows[4][1],'8');
  rows=v.rows({npu_loaded:'true',ppe_npu_attached:0,offload_bound:null,npu_version:'<script>',npu_cores:-1});
  assert(rows.every(r=>r[1]==='未知'));
  rows=v.rows({npu_loaded:true,ppe_npu_attached:true,offload_bound:5,npu_clock_hz:720000000,bound_packets:123,bound_bytes:4567},[0,2,5]);
  assert.equal(rows[5][1],'720.0 MHz'); assert(rows[6][1].includes('0–5 条')); assert.equal(rows[7][1],'123'); assert.equal(rows[8][1],'4567');
  rows=v.rows({ppe_npu_attached:false,bound_packets:123,bound_bytes:4567},[]);assert.equal(rows[7][1],'未知'); console.log('PASS strict typed fields and unknown values in Vantage shared renderer');
  let node={setAttribute(k,v){this[k]=v}}; fail=false; let before=calls;
  await Promise.all([v.refresh(node),v.refresh(node)]); assert.equal(calls,before+1);
  assert(flat(node.children).includes('0.5')); document.hidden=true; await v.refresh(node); assert.equal(calls,before+1);
  document.hidden=false; fail=true; now+=60000; await v.refresh(node); assert(flat(node.children).includes('上次有效值'));
  assert(flat(node.children).includes('0.5')); assert.equal(node['data-npu-state'],'stale');
  const recreated={setAttribute(k,v){this[k]=v}}; await v.refresh(recreated); assert(flat(recreated.children).includes('0.5'));
  fail=false; now+=60000; await v.refresh(recreated,true); assert.equal(recreated['data-npu-state'],'current');
  console.log('PASS Vantage overlapping/hidden poll guard, stale values, recreated node and visible recovery');
  assert.equal((vt.match(/poll\.add\(function\(\) \{ return refreshJrccpNpu\(self\.el && self\.el\.npuSummary\); \}, 60\);/g)||[]).length,1);
  assert(vt.includes('el.npuSummary = E(\'dl\'')&&vt.includes("['NPU / PPE']), el.npuSummary"));
  assert(vt.includes('refreshJrccpNpu(self.el && self.el.npuSummary);')&&vt.includes('refreshJrccpNpu(self.el && self.el.npuSummary, true);'));
  console.log('PASS actual Vantage System tile placement, immediate fetch, visible recovery and dedicated 60s poll');
})().catch(e=>{console.error(e);process.exit(1);});
''')
    subprocess.run(['node',str(js),str(include),str(view)],check=True)

print(f'PASS: {checks} RPC/ACL regressions + 5 JS regressions; real hardware forwarding still requires on-device test')
