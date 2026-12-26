#!/usr/bin/env python3
"""Fail closed on actual FIT hardware-write controls or missing NPU fix."""
from pathlib import Path
import json,re,subprocess,sys,hashlib
root=Path(sys.argv[1]);manifest=Path(sys.argv[2])
packages=dict(line.split(maxsplit=1) for line in manifest.read_text().splitlines() if line.strip())
assert packages['luci-app-airoha-npu']=='1.0.1-r4'
assert packages['luci-app-vantage']=='1.4.1-r4'
assert packages['luci-i18n-vantage-zh-cn']=='1.4.1-r4'
assert packages['luci-theme-vantage']=='1.4.1-r1'
base=root/'usr/share/rpcd/acl.d'
acl=json.loads((base/'luci-app-airoha-npu.json').read_text())
assert set(acl)=={'luci-app-airoha-npu'}
a=acl['luci-app-airoha-npu'];assert set(a)=={'description','read'}
assert a['read']=={'ubus':{'luci.airoha_npu':['getStatus','getPpeEntries','getTokenInfo','getFrameEngine']}}
summary=json.loads((base/'luci-app-airoha-npu-summary.json').read_text())
assert summary=={'luci-app-airoha-npu-summary':{'description':'Read only compact NPU/PPE dashboard summary','read':{'ubus':{'luci.airoha_npu':['getSummary']}}}}
backend=root/'usr/libexec/rpcd/luci.airoha_npu';assert backend.is_file() and backend.stat().st_mode&0o111
text=backend.read_text();assert '"getSummary":{}' in text
for k in ('setGovernor','setMaxFreq','setOverclock','set_governor()','set_max_freq()','set_overclock()','clk_src_switch()','configure_armpll()','pll_write_protect()','clk_src_gate_off()'):
    assert k not in text,k
assert not re.search(r'\bdevmem\s+\S+\s+(?:8|16|32|64)\s+\S+',text)
assert not re.search(r'(^|\s)>\s*/sys/',text)
subprocess.run(['sh','-n',str(backend)],check=True)
for name in ('view/status/include/27_airoha_npu.js','view/vantage/overview.js','view/airoha_npu/status.js'):
    f=root/'www/luci-static/resources'/name;assert f.is_file() and f.stat().st_size>0,name
    subprocess.run(['node','--check',str(f)],check=True)
    s=f.read_text()
    if 'airoha_npu/status' in name:
        for k in ('setGovernor','setMaxFreq','setOverclock','renderOcControls','renderGovSelect','renderMaxFreqSelect'):
            assert k not in s,k
        assert 'airoha-npu-governor-value' in s and 'airoha-npu-maxfreq-value' in s
    else:
        assert all(k in s for k in ('getSummary','上次有效值','读取失败，等待重试','NPU 频率','BND 近12次采样','当前BND表项包计数合计','当前BND表项字节计数合计')),name
v=(root/'usr/share/rpcd/ucode/luci.vantage').read_bytes()
assert hashlib.sha256(v).hexdigest()=='21630b1d9b08338bf7e8d6d654ee322941e87af4d610628f9ffad4661be6fd6e'
print('PASS actual FIT NPU app/Vantage versions, #343 backend, read-only ACL/RPC/UI, stale-safe standard and Vantage frontend; no hardware write interface')
