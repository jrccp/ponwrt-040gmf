#!/usr/bin/env python3
"""Read-only NPU summary: pinned OpenONU, LuCI and Vantage 1.4.1.

Adds a lightweight RPC in the existing rchen14b app (no extra package).
Standard LuCI discovers its new include; Vantage System card gets a 60s
separate poll. It never reads full PPE entries or calls devmem.
"""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT=Path(sys.argv[1])
NPU=ROOT/'package/wood/luci-app-airoha-npu'
VANTAGE=ROOT/'feeds/vantage/luci-app-vantage'
STATUS=ROOT/'feeds/luci/modules/luci-mod-status/htdocs/luci-static/resources/view/status/index.js'
BACKEND=NPU/'root/usr/libexec/rpcd/luci.airoha_npu'
ACL=NPU/'root/usr/share/rpcd/acl.d/luci-app-airoha-npu.json'
VIEW=VANTAGE/'htdocs/luci-static/resources/view/vantage/overview.js'
INCLUDE=NPU/'htdocs/luci-static/resources/view/status/include/27_airoha_npu.js'
SUMMARY_ACL=NPU/'root/usr/share/rpcd/acl.d/luci-app-airoha-npu-summary.json'
NPU_VIEW=NPU/'htdocs/luci-static/resources/view/airoha_npu/status.js'
NPU_MAKE=NPU/'Makefile'

def exact(path, sha):
    assert hashlib.sha256(path.read_bytes()).hexdigest()==sha, ('upstream drift',str(path))

def replace(s, old, new):
    assert s.count(old)==1,('anchor missing or ambiguous',old,s.count(old))
    return s.replace(old,new,1)

# Actual pinned source bytes, not guesses based on package names.
exact(BACKEND,'f85db39cebc69eeed1290c2e93ec05476582987d1a25dbb2b7892ddb649f8534')
exact(ACL,'c0c7ea5d6a7d53322156960f4f0106b586da3777523061ef40f2fefd55f4819c')
exact(NPU_VIEW,'b3e7947ec5de528f7834de3f2c14857b861e39a5e702ff6af8113e6044bd1068')
exact(NPU_MAKE,'a19df8b08ad1ed7c5648c8d051ae11c4233aec11b35ef12f543fd2599a00e9b9')
exact(VIEW,'8134d84a3518c0f994592d0c5a2d2036ebaa044a3f1425867f4f8370f0c98c81')
exact(STATUS,'122819c7075fe3b7de7d056ace7e7e61f13cfe622fec8b89a272a25a6746fb62')
assert 'PKG_VERSION:=1.4.1\nPKG_RELEASE:=3' in (VANTAGE/'Makefile').read_text()
exact(VANTAGE/'root/usr/share/rpcd/ucode/luci.vantage','21630b1d9b08338bf7e8d6d654ee322941e87af4d610628f9ffad4661be6fd6e')
assert "fs.list('/www' + L.resource('view/status/include'))" in STATUS.read_text()
assert not INCLUDE.exists() and not SUMMARY_ACL.exists()

# 941-01 exposes probe-cached fw_version/num_cores, 925 exposes PPE attachment.
# Check actual pinned 6.18 kernel patches before depending on either ABI.
patches=ROOT/'target/linux/airoha/patches-6.18'
exact(patches/'941-01-net-airoha-npu-expose-cached-firmware-info.patch','6999351d5a8423d09d982ed16797379e03bee362d3bc9cc8fd9024a293bafa7a')
exact(patches/'925-net-airoha-add-PON-PPE-offload-metadata.patch','766eec775bf955c5ef28fb08e7e44c18f579ca4a1b38e8483af41d871ee1e33c')
# OpenONU's exact native debugfs counter format, independently verified;
# this is source evidence, not a measured flow or utilisation claim.
stats_patch=patches/'941-02-net-airoha-decode-ipv6-smac-metadata.patch'
exact(stats_patch,'997c93326b6a1fada78b8464ad6a807a58d05c7e25a9d21bc509b9b9917127ff')
assert 'packets=%llu bytes=%llu' in stats_patch.read_text()


# New method in existing upstream object. Only counts are returned, never
# flow tuple/address data. Null means read unavailable; empty readable bind
# means exactly zero. Driver binding is NOT PPE attachment or utilization.
SUMMARY_SH=r'''
# JRCCP dashboard summary: no full table entries, devmem or configuration writes.
# The firmware version comes from the probe-cached fw_version sysfs ABI.
get_summary() {
    local drivers="/sys/bus/platform/drivers"
    local ppe="/sys/kernel/debug/ppe"
    local clock="/sys/kernel/debug/clk/npu/clk_rate"
    local loaded=null attached=null version=null cores=null bound=null hz=null packets=null bytes=null
    local dev first="" found=0 v
    if [ -d "$drivers" ] && [ -r "$drivers" ]; then
        loaded=false
        if [ -d "$drivers/airoha-npu" ]; then
            if [ -r "$drivers/airoha-npu" ]; then
                for dev in "$drivers/airoha-npu/"*.npu; do
                    [ -d "$dev" ] || continue
                    found=$((found+1))
                    first="$dev"
                done
                [ "$found" -eq 0 ] || loaded=true
            else
                loaded=null
            fi
        fi
    fi
    # Multiple matching platform devices: bound driver is known, identity
    # ambiguity must not silently yield one arbitrary device's version.
    if [ "$found" -eq 1 ]; then
        v="$(cat "$first/fw_version" 2>/dev/null)" || v=""
        if printf '%s\n' "$v" | grep -Eq '^[0-9]+\.[0-9]+$' &&
           [ "$(printf '%s\n' "$v" | wc -l)" -eq 1 ] && [ "${#v}" -le 31 ]; then
            version="\"$v\""
        fi
        v="$(cat "$first/num_cores" 2>/dev/null)" || v=""
        case "$v" in ''|*[!0-9]*) ;; *)
            if [ "${#v}" -le 3 ] && [ "$v" -gt 0 ] && [ "$v" -le 256 ]; then
                cores="$(printf '%s\n' "$v" | awk '{printf "%d", $1}')"
            fi;;
        esac
    fi
    if [ "$found" -eq 1 ] && [ -r "$clock" ]; then
        v="$(cat "$clock" 2>/dev/null)" || v=""
        case "$v" in ''|*[!0-9]*) ;; *)
            if [ "${#v}" -le 10 ] && [ "$v" -ge 1000000 ] && [ "$v" -le 2000000000 ]; then
                hz="$(printf '%s\n' "$v" | awk '{printf "%.0f", $1}')"
            fi;;
        esac
    fi
    if [ -r "$ppe/config" ]; then
        v="$(awk '/^npu_attached:[[:space:]]*[01][[:space:]]*$/ {
            n++; x=$2
        } END {if(n==1) print x; else exit 1}' "$ppe/config" 2>/dev/null)" || v=""
        case "$v" in 1) attached=true;; 0) attached=false;; esac
    fi
    if [ -r "$ppe/bind" ]; then
        # Aggregate only the current BND membership; discard all flow identifiers.
        v="$(awk '
            BEGIN {max=9007199254740991}
            /^[0-9a-fA-F]+[[:space:]]+BND([[:space:]]|$)/ {
                n++; p=0; b=0; np=0; nb=0
                for(i=3;i<=NF;i++){
                    if($i ~ /^packets=[0-9]+$/){np++; p=substr($i,9)}
                    if($i ~ /^bytes=[0-9]+$/){nb++; b=substr($i,7)}
                }
                if(np!=1 || nb!=1 || length(p)>16 || length(b)>16 ||
                   p+0>max || b+0>max || ps>max-(p+0) || bs>max-(b+0)) badstats=1;
                else {ps+=p+0;bs+=b+0}
                next
            }
            /^[[:space:]]*$/ {next}
            {bad=1}
            END {if(bad) exit 1;printf "%d ",n+0;
                 if(badstats)printf "null null";else printf "%.0f %.0f",ps+0,bs+0}
        ' "$ppe/bind" 2>/dev/null)" || v=""
        if printf '%s\n' "$v" | grep -Eq '^[0-9]+ (null|[0-9]+) (null|[0-9]+)$'; then
            set -- $v; bound="$1"
            if [ "$attached" = true ]; then packets="$2";bytes="$3";fi
        fi
    fi
    printf '{"npu_loaded":%s,"ppe_npu_attached":%s,"npu_version":%s,"npu_cores":%s,"offload_bound":%s,"npu_clock_hz":%s,"bound_packets":%s,"bound_bytes":%s}\n' \
        "$loaded" "$attached" "$version" "$cores" "$bound" "$hz" "$packets" "$bytes"
}

'''
# Read-only firmware: remove upstream writable RPCs and their implementation
# before generating the package; not merely hide controls or rely on ACL.
def cut(s,a,b):
    assert s.count(a)==s.count(b)==1,(a,b)
    x=s.index(a);y=s.index(b,x+len(a))
    return s[:x]+s[y:]
s=BACKEND.read_text()
s=cut(s,'# Switch the CPU clock mux','get_status() {')
s=cut(s,'set_governor() {','# Every frequency the policy')
s=cut(s,'set_max_freq() {','get_frame_engine() {')
s=cut(s,'# Identical on both SoCs:','# Identify the SoC.')
# Removed hardware write functions leave only read register addresses.
s='\n'.join(line for line in s.split('\n') if not any(x in line for x in
    ('WT_PROTECT_MAGIC=','CR_CPUPLL_SDM_PCW_CHG=')))
s=replace(s,',"oc_min_mhz":%d,"oc_max_mhz":%d','')
s=replace(s,'"${pll_freq:-0}" "${soc:-unknown}" \\\n\t\t"$AIROHA_OC_MIN_MHZ" "$AIROHA_OC_MAX_MHZ"','"${pll_freq:-0}" "${soc:-unknown}"')
s=replace(s,',"setGovernor":{"governor":"str"},"setMaxFreq":{"freq":"int"},"setOverclock":{"freq_mhz":"int"}','')
s=cut(s,'\t\t\tsetGovernor)\n','\t\t\tgetFrameEngine)\n')
for unsafe in ('setGovernor','setMaxFreq','setOverclock','set_governor()','set_max_freq()','set_overclock()',
               'clk_src_switch()','configure_armpll()','pll_write_protect()','clk_src_gate_off()'):
    assert unsafe not in s,unsafe
import re
assert not re.search(r'\bdevmem\s+\S+\s+(?:8|16|32|64)\s+\S+',s)
assert not re.search(r'(^|\s)>\s*/sys/',s)
s=replace(s,'get_status() {\n',SUMMARY_SH+'get_status() {\n')
s=replace(s,'{"getStatus":{},','{"getSummary":{},"getStatus":{},')
s=replace(s,'\t\t\tgetStatus)\n','\t\t\tgetSummary)\n\t\t\t\tget_summary\n\t\t\t\t;;\n\t\t\tgetStatus)\n')
BACKEND.write_text(s); BACKEND.chmod(0o755)
# Read-only dedicated SoC page also loses all mutation endpoints and controls.
acl_data=json.loads(ACL.read_text()); a=acl_data['luci-app-airoha-npu']
assert a['write']=={'ubus':{'luci.airoha_npu':['setGovernor','setMaxFreq','setOverclock']}}
del a['write']; a['description']='Read-only Airoha SoC and NPU/PPE diagnostics'
ACL.write_text(json.dumps(acl_data,indent=2)+'\n')
v=NPU_VIEW.read_text()
for line in v.splitlines(True):
    if any(k in line for k in ('var callSetGovernor =','var callSetMaxFreq =','var callSetOverclock =')):
        v=replace(v,line,'')
v=cut(v,'function renderGovSelect(','function socLabel(')
v=cut(v,'// The highest frequency this package','/* ── PPE Table ── */')
v=replace(v,'renderGovSelect(st.cpu_avail_governors,st.cpu_governor)',"E('span',{'id':'airoha-npu-governor-value'},st.cpu_governor||_('N/A'))")
v=replace(v,'renderMaxFreqSelect(st.cpu_avail_freqs,st.cpu_max_freq)',"E('span',{'id':'airoha-npu-maxfreq-value'},st.cpu_max_freq?fmtFreq(st.cpu_max_freq):_('N/A'))")
oc=[line for line in v.splitlines(True) if "renderOcControls(st.soc" in line]
assert len(oc)==1; v=replace(v,oc[0],'')
v=replace(v,"var gs=document.getElementById('airoha-npu-governor-select'); if(gs&&!gs.matches(':focus')) gs.value=st.cpu_governor||'';","var gs=document.getElementById('airoha-npu-governor-value'); if(gs) gs.textContent=st.cpu_governor||_('N/A');")
v=replace(v,"var fs=document.getElementById('airoha-npu-maxfreq-select'); if(fs&&!fs.matches(':focus')) fs.value=(st.cpu_max_freq||0).toString();","var fs=document.getElementById('airoha-npu-maxfreq-value'); if(fs) fs.textContent=st.cpu_max_freq?fmtFreq(st.cpu_max_freq):_('N/A');")
for unsafe in ('setGovernor','setMaxFreq','setOverclock','renderGovSelect','renderMaxFreqSelect','renderOcControls','applyOverclock','confirmHighFreq'):
    assert unsafe not in v,unsafe
NPU_VIEW.write_text(v)
mf=NPU_MAKE.read_text()
mf=replace(mf,'PKG_VERSION:=1.0.1\nPKG_RELEASE:=2','PKG_VERSION:=1.0.1\nPKG_RELEASE:=4')
mf=replace(mf,'flow offload table, plus CPU frequency, governor and direct PLL overclock.','flow offload table, plus read-only CPU frequency and governor diagnostics.')
mf=replace(mf,'The Frame Engine section and the overclock control read and write registers','The optional Frame Engine section reads registers')
mf=replace(mf,'through the busybox devmem applet (CONFIG_BUSYBOX_CONFIG_DEVMEM), which is','through the busybox devmem applet; no hardware or sysfs writes are exposed.')
mf=replace(mf,'not enabled in a default build; without it the rest of the page still works.','Without devmem the rest of the page still works.')
NPU_MAKE.write_text(mf)
vm=VANTAGE/'Makefile'
vm.write_text(replace(vm.read_text(),'PKG_VERSION:=1.4.1\nPKG_RELEASE:=3','PKG_VERSION:=1.4.1\nPKG_RELEASE:=4'))
# Separate read-only group, no existing engine-control or tuning ACL broadened.
SUMMARY_ACL.write_text(json.dumps({
  'luci-app-airoha-npu-summary':{
    'description':'Read only compact NPU/PPE dashboard summary',
    'read':{'ubus':{'luci.airoha_npu':['getSummary']}}
  }},indent=2)+'\n')

# Shared display logic copied into the two views by this staging tool so no
# browser-side dependency on an optional NPU package can break Vantage.
# Strict type checks prevent undefined/null/string/negative becoming false 0.
COMMON_JS=r'''
/* JRCCP_NPU_SUMMARY_BEGIN */
var callJrccpNpuSummary = rpc.declare({
    object: 'luci.airoha_npu', method: 'getSummary', reject: true, nobatch: true
});
function jrccpNpuValidCount(v) { return typeof v === 'number' && Number.isSafeInteger(v) && v >= 0; }
function jrccpNpuHistory(history,s) {
    history.push(jrccpNpuValidCount(s && s.offload_bound) ? s.offload_bound : null);
    if(history.length>12)history.shift();
}
function jrccpNpuTrend(history) {
    var samples=(history||[]).filter(jrccpNpuValidCount);
    if(!samples.length)return '未知';
    var hi=Math.max.apply(null,samples), lo=Math.min.apply(null,samples), bars='▁▂▃▄▅▆▇█';
    return history.map(function(v){return jrccpNpuValidCount(v)?bars[hi===0?0:Math.min(7,Math.floor(7*v/hi))]:'·';}).join('')+' ('+lo+'–'+hi+' 条)';
}
function jrccpNpuRows(s,history) {
    s = s && typeof s === 'object' && !Array.isArray(s) ? s : {};
    var unknown = '未知';
    function state(v, yes, no) { return v === true ? yes : v === false ? no : unknown; }
    function positive(v) { return typeof v === 'number' && Number.isSafeInteger(v) && v > 0; }
    var count = typeof s.offload_bound === 'number' && Number.isSafeInteger(s.offload_bound) && s.offload_bound >= 0
        ? String(s.offload_bound) : unknown;
    var version = typeof s.npu_version === 'string' && /^[0-9]+\.[0-9]+$/.test(s.npu_version) && s.npu_version.length <= 31
        ? s.npu_version : unknown;
    var hz=positive(s.npu_clock_hz)&&s.npu_clock_hz>=1000000&&s.npu_clock_hz<=2000000000 ? (s.npu_clock_hz/1000000).toFixed(1)+' MHz' : unknown;
    function total(v) { return s.ppe_npu_attached===true&&jrccpNpuValidCount(v)?String(v):unknown; }
    return [
        ['NPU 驱动', state(s.npu_loaded, '已绑定', '未绑定')],
        ['PPE/NPU 接入', state(s.ppe_npu_attached, '已接入', '未接入')],
        ['BND 流表条目', count],
        ['NPU 固件版本', version],
        ['NPU 核数', positive(s.npu_cores) ? String(s.npu_cores) : unknown],
        ['NPU 频率', hz],
        ['BND 近12次采样', jrccpNpuTrend(history)],
        ['当前BND表项包计数合计', total(s.bound_packets)],
        ['当前BND表项字节计数合计', total(s.bound_bytes)]
    ];
}
/* JRCCP_NPU_SUMMARY_END */
'''
STANDARD_JS=r'''
'use strict';
'require baseclass';
'require rpc';
''' + COMMON_JS + r'''
var jrccpNpuHistoryStd=[], jrccpNpuLast = null, jrccpNpuAsked = 0, jrccpNpuPending = null, jrccpNpuReceived = 0, jrccpNpuError = false;
return baseclass.extend({
    title: 'NPU / PPE 硬件卸载',
    load: function() {
        var now = Date.now(), age = now - jrccpNpuAsked;
        if (jrccpNpuPending) return jrccpNpuPending;
        if (jrccpNpuAsked && age >= 0 && age < 60000) return Promise.resolve(jrccpNpuLast);
        jrccpNpuAsked = now;
        jrccpNpuPending = callJrccpNpuSummary().then(function(result) {
            if (!jrccpNpuRows(result).some(function(row) { return row[1] !== '未知'; }))
                throw new Error('empty or invalid NPU summary');
            jrccpNpuLast = result;
            jrccpNpuHistory(jrccpNpuHistoryStd,result);
            jrccpNpuReceived = Date.now();
            jrccpNpuError = false;
            return result;
        }).catch(function(err) {
            jrccpNpuError = true;
            console.warn('NPU summary RPC:', err && err.message ? err.message : 'unavailable');
            return jrccpNpuLast;
        }).finally(function() { jrccpNpuPending = null; });
        return jrccpNpuPending;
    },
    render: function(data) {
        return E('div', {}, [
            E('table', {'class':'table'}, jrccpNpuRows(data,jrccpNpuHistoryStd).map(function(row) {
                return E('tr', {'class':'tr'}, [
                    E('td', {'class':'td left','width':'33%'}, [row[0]]),
                    E('td', {'class':'td left'}, [row[1]])
                ]);
            })),
            jrccpNpuLast && (jrccpNpuError || Date.now() < jrccpNpuReceived || Date.now() - jrccpNpuReceived > 120000)
                ? E('p', {}, '上次有效值（未能及时刷新）')
                : !jrccpNpuLast && jrccpNpuError ? E('p', {}, '读取失败，等待重试') : '',
            E('p', {}, '每 60 秒读取；当前表项计数合计受流表新增/删除影响，并非全机累计或实时速率。NPU 忙闲利用率无驱动接口；硬件/CPU 转发占比尚未验证。')
        ]);
    }
});
'''
INCLUDE.parent.mkdir(parents=True,exist_ok=True)
INCLUDE.write_text(STANDARD_JS.lstrip())

VANTAGE_REFRESH=r'''
/* JRCCP_NPU_REFRESH_BEGIN */
var jrccpNpuState={last:null,received:0,asked:0,pending:null,error:false,history:[]};
function paintJrccpNpu(node){
    if(!node)return;
    var st=jrccpNpuState, age=Date.now()-st.received;
    var stale=!!st.last&&(st.error||age<0||age>120000);
    var rows=jrccpNpuRows(st.last,st.history).map(function(row){return kv(row[0],E('span',{'class':'vt-tn'},[row[1]]));});
    if(stale)rows.push(kv('NPU 数据',E('span',{'class':'vt-hint'},['上次有效值（未能及时刷新）'])));
    if(!st.last&&st.error)rows.push(kv('NPU 数据',E('span',{'class':'vt-hint'},['读取失败，等待重试'])));
    node.setAttribute('data-npu-state',stale?'stale':st.last?'current':st.error?'error':'pending');
    dom.content(node,rows);
}
function refreshJrccpNpu(node,visibleResume){
    if(!node)return Promise.resolve();
    var st=jrccpNpuState;
    paintJrccpNpu(node);
    if(document.hidden)return Promise.resolve();
    if(st.pending)return st.pending.then(function(){paintJrccpNpu(node);});
    var now=Date.now(),age=now-st.asked;
    if(st.asked&&age>=0&&age<(visibleResume?60000:5000))return Promise.resolve();
    st.asked=now;
    st.pending=callJrccpNpuSummary().then(function(data){
        if(!jrccpNpuRows(data).some(function(row){return row[1]!=='未知';}))throw new Error('empty or invalid NPU summary');
        st.last=data;jrccpNpuHistory(st.history,data);st.received=Date.now();st.error=false;
    }).catch(function(err){
        st.error=true;
        console.warn('NPU summary RPC:',err&&err.message?err.message:'unavailable');
    }).finally(function(){st.pending=null;paintJrccpNpu(node);});
    return st.pending;
}
/* JRCCP_NPU_REFRESH_END */
'''
s=VIEW.read_text()
s=replace(s,"var callBoard = rpc.declare({ object: 'system', method: 'board' });",COMMON_JS+VANTAGE_REFRESH+"\nvar callBoard = rpc.declare({ object: 'system', method: 'board' });")
s=replace(s,"\t\tvar el = this.el;\n\t\tel.sysUptime = E('span', { 'class': 'vt-hint vt-tn' });","\t\tvar el = this.el;\n\t\tel.npuSummary = E('dl', {'class':'vt-stats'}, jrccpNpuRows(jrccpNpuState.last,jrccpNpuState.history).map(function(row) { return kv(row[0], E('span', {'class':'vt-tn'}, [row[1]])); }));\n\t\tel.sysUptime = E('span', { 'class': 'vt-hint vt-tn' });")
needle="\t\t\tE('div', { 'class': 'vt-sys-store' }, [ E('span', { 'class': 'vt-label' }, [ _('Storage') ]), el.storage ]),"
s=replace(s,needle,"\t\t\tE('div', {'class':'vt-sys-store','title':'每60秒读取。BND与当前表项计数合计受流增删影响；非NPU忙闲率或实时速率。'}, [E('span', {'class':'vt-label'}, ['NPU / PPE']), el.npuSummary,E('span',{'class':'vt-hint'},['NPU 忙闲率无接口；硬件/CPU 转发占比尚未验证。计数只覆盖当前 BND 表项。'])]),\n"+needle)
needle="\t\tpoll.add(L.bind(this.refresh, this), POLL_S);"
s=replace(s,needle,needle+"\n\t\t/* Separate slow RPC: neither full poll nor fast CPU sampling reads NPU. */\n\t\trefreshJrccpNpu(self.el && self.el.npuSummary);\n\t\tpoll.add(function() { return refreshJrccpNpu(self.el && self.el.npuSummary); }, 60);")
needle="\t\t\tif (!document.hidden) self.inputAt = Date.now();"
s=replace(s,needle,"\t\t\tif (!document.hidden) refreshJrccpNpu(self.el && self.el.npuSummary, true);\n"+needle)
VIEW.write_text(s)
for file in (INCLUDE,VIEW,NPU_VIEW):
    subprocess.run(['node','--check',str(file)],check=True)
subprocess.run(['sh','-n',str(BACKEND)],check=True)
assert json.loads(ACL.read_text())['luci-app-airoha-npu']['read']=={'ubus':{'luci.airoha_npu':['getStatus','getPpeEntries','getTokenInfo','getFrameEngine']}}
assert 'write' not in json.loads(ACL.read_text())['luci-app-airoha-npu']
print('PASS: exact pinned NPU/LuCI/Vantage/OpenONU ABI; read-only summary in standard and Vantage System dashboard, 60s only')
