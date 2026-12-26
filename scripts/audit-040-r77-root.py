#!/usr/bin/env python3
"""Check actual FIT root filesystem; not a physical-network or browser acceptance claim."""
from pathlib import Path
import json,sys,subprocess
r=Path(sys.argv[1])
versions=dict(line.split()[:2] for line in Path(sys.argv[2]).read_text().splitlines() if len(line.split())>=2)
for pkg,ver in {'airoha-ponctl':'0.2.0-r2','luci-app-pon':'0.1.0-r7','luci-app-usbip-control':'0.3.0-r1','luci-app-jrccp-multidial':'0.1.0-r3','luci-app-mwan3':'26.349.10252~5ee584a-r2','luci-i18n-mwan3-zh-cn':'26.349.10252~5ee584a','luci-theme-argon':'3.2.3-r20261222','luci-app-airoha-npu':'1.0.1-r4','adguardhome':'1.0.3-r2','dae':'2026.12.15-r1','luci-app-daede':'1.18.0-r1'}.items():
    assert versions.get(pkg)==ver,(pkg,versions.get(pkg),ver)
for pkg,suffix in [('kmod-airoha-xpon','-r77'),('kmod-airoha-pon-frontend','-r15'),('kmod-airoha-en7572','-r15')]:
    assert versions.get(pkg,'').endswith(suffix),(pkg,versions.get(pkg))
apps=('luci-app-pon','luci-app-usbip-control','luci-app-jrccp-multidial','luci-app-airoha-npu')
for app in apps:
    menu=json.loads((r/'usr/share/luci/menu.d'/f'{app}.json').read_text())
    acl=json.loads((r/'usr/share/rpcd/acl.d'/f'{app}.json').read_text())
    assert app in acl and acl[app].get('read'),app
    views=[]
    for route,entry in menu.items():
        dep=entry.get('depends',{})
        assert all(x in acl for x in dep.get('acl',[])),(app,route,dep)
        for name in dep.get('uci',{}):
            assert (r/'etc/config'/name).is_file(),(app,route,name)
        if entry.get('action',{}).get('type')=='view':
            view=r/'www/luci-static/resources/view'/(entry['action']['path']+'.js')
            assert view.is_file(),(app,route,view)
            subprocess.run(['node','--check',str(view)],check=True)
            views.append(route)
    assert views,app
    print(app,'views:',','.join(views))
for p in ['etc/init.d/pon','usr/sbin/ponctl','usr/libexec/rpcd/usbip-control','usr/libexec/rpcd/jrccp.multidial','usr/libexec/rpcd/luci.airoha_npu']:
    q=r/p; assert q.is_file() and q.stat().st_mode&0o111,p
assert 'xgpon_stock_bwmap' in (r/'etc/init.d/pon').read_text()
assert 'xgpon_stock_bwmap' in (r/'www/luci-static/resources/view/pon/config.js').read_text()
status=(r/'www/luci-static/resources/view/status/include/26_pon.js').read_text()
assert all(x in status for x in ['rx_power_dbm','tx_power_dbm','temperature_celsius'])
theme=(r/'etc/config/luci').read_text()
assert "option Argon '/luci-static/argon'" in theme and "option Bootstrap '/luci-static/bootstrap'" in theme
a=(r/'etc/uci-defaults/30_luci-theme-argon').read_text()
assert 'uci set luci.themes.Argon=/luci-static/argon' in a and 'set luci.main.mediaurlbase=' not in a
fallback=r/'etc/uci-defaults/31_luci-theme-validity'
assert fallback.is_file() and fallback.stat().st_mode&0o111
assert '[ "$theme_valid" != 1 ]' in fallback.read_text()
subprocess.run(['sh','-n',str(fallback)],check=True)
# Ensure the packaged NPU diagnostics cannot restore third-party hardware writes.
import hashlib
npu=r/'usr/libexec/rpcd/luci.airoha_npu'
assert hashlib.sha256(npu.read_bytes()).hexdigest()=='36310a1aaa4bb4b7db32c4b002810b224dd37b62a1a13845759042264de57b64', 'unexpected NPU backend payload'
acl=json.loads((r/'usr/share/rpcd/acl.d/luci-app-airoha-npu.json').read_text())['luci-app-airoha-npu']
assert 'write' not in acl
assert set(acl['read']['ubus']['luci.airoha_npu'])=={'getStatus','getPpeEntries','getTokenInfo','getFrameEngine'}
summary=json.loads((r/'usr/share/rpcd/acl.d/luci-app-airoha-npu-summary.json').read_text())['luci-app-airoha-npu-summary']
assert 'write' not in summary and summary['read']=={'ubus':{'luci.airoha_npu':['getSummary']}}
assert not any(m in npu.read_text() for m in ('setGovernor','setMaxFreq','setOverclock'))
print('PASS NPU read-only exact installed script and ACL')
print('PASS final rootfs PON r77, PON optical overview, USB/IP, multidial, NPU, both registered themes, pinned proxy versions; physical test pending')
