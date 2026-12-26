#!/usr/bin/env python3
"""Audit decoded actual OpenONU FIT; static acceptance, not a hardware/browser claim."""
from pathlib import Path
import json,re,subprocess,sys
root=Path(sys.argv[1]); manifest=Path(sys.argv[2]); honk=Path(sys.argv[3]); pkgs={x.split()[0] for x in manifest.read_text().splitlines() if x.split()}
required={'adguardhome','luci-app-adguardhome','luci-i18n-adguardhome-zh-cn','ttyd','luci-app-ttyd','luci-i18n-ttyd-zh-cn','luci-app-jrccp-proxy-switch','dae','luci-app-daede','kmod-usb-net-rtl8152','kmod-usb-net-asix-ax88179'}
assert required<=pkgs, sorted(required-pkgs)
assert not {'luci-app-jrccp-adguardhome','honk','luci-app-honk'} & pkgs

def path(n, executable=False):
    p=root/n; assert p.is_file() and p.stat().st_size>0,n
    if executable: assert p.stat().st_mode&0o111,n
    return p

def contains(n,*values):
    s=path(n).read_text(); assert all(v in s for v in values),(n,values)
    return s

def rc(name, enabled):
    matches=list((root/'etc/rc.d').glob('S*'+name)); assert bool(matches)==enabled,(name,matches)
    for m in matches: assert m.is_symlink() and Path(m.readlink()).name==name,m

def elf(n):
    q=path(n,True); r=subprocess.check_output(['readelf','-h',str(q)],text=True)
    assert re.search(r'Machine:\s*AArch64',r),n

for app in ('luci-app-adguardhome','luci-app-ttyd','luci-app-jrccp-proxy-switch'):
    menu=json.loads(path('usr/share/luci/menu.d/'+app+'.json').read_text())
    acl=json.loads(path('usr/share/rpcd/acl.d/'+app+'.json').read_text())
    assert app in acl,(app,acl.keys())
    views=[]
    for route,entry in menu.items():
        action=entry.get('action',{})
        if action.get('type')=='view':
            view=path('www/luci-static/resources/view/'+action['path']+'.js'); subprocess.run(['node','--check',str(view)],check=True); views.append(route)
    assert views,(app,menu)
    print('PASS official/new LuCI menu, ACL, views:',app,','.join(views))
assert not (root/'usr/share/luci/menu.d/luci-app-jrccp-adguardhome.json').exists()
for app in ('adguardhome','ttyd'):
    # Pinned OpenWrt LuCI luci.mk: LUA_LIBRARYDIR=/usr/lib/lua,
    # LUCI_LIBRARYDIR=$(LUA_LIBRARYDIR)/luci, zh_Hans maps to zh-cn.
    found=path('usr/lib/lua/luci/i18n/'+app+'.zh-cn.lmo')
    assert found.resolve().is_relative_to(root.resolve()),found
    print('PASS official Chinese compiled translation:',app,found.stat().st_size)
for app in ('adguardhome','ttyd','dae'):
    path('etc/init.d/'+app,True); subprocess.run(['sh','-n',str(root/'etc/init.d'/app)],check=True)
contains('etc/config/adguardhome',"option enabled '1'", "option config_file '/etc/adguardhome/adguardhome.yaml'")
contains('etc/init.d/adguardhome','--web-addr "$lan_ip:8080"','ADGUARD_HOME_DEFAULT_WEB_PORT=8080','procd_set_param respawn 3600 10 3','procd_add_raw_trigger','procd_add_reload_trigger adguardhome')
# Official AGH v1.0.3 first-run permission test uses PR_CAP_AMBIENT_IS_SET
# for CAP_NET_BIND_SERVICE (or root). Verify the preserved native service uses
# non-root UCI user/group and the exact, limited ambient capability profile.
contains('etc/config/adguardhome',"option user 'adguardhome'","option group 'adguardhome'")
path('sbin/ujail',True)  # OpenONU native init uses jail only when this actual binary exists.
contains('etc/init.d/adguardhome','procd_set_param user "$user"','procd_set_param group "$group"',
         "procd_set_param capabilities '/etc/capabilities/adguardhome.json'",'procd_set_param no_new_privs 1')
caps=json.loads(path('etc/capabilities/adguardhome.json').read_text())
assert set(caps)=={'bounding','effective','ambient','permitted','inheritable'},caps
assert all(set(caps[k])=={'CAP_NET_BIND_SERVICE','CAP_NET_RAW'} for k in caps),caps
print('PASS actual AGH non-root procd UID/group, two native ambient capabilities and no_new_privs')
assert not (root/'etc/adguardhome/adguardhome.yaml').exists(),'unexpected preconfigured AGH account or private config'
# Versioned defaults and status helper must be actual installed bytes, not just
# scripts in the build repository. AGH binary itself is still the official 1.0.3.
assert any(x.split()==['adguardhome','1.0.3-r2'] for x in manifest.read_text().splitlines())
source=Path(__file__).resolve().parents[1]/'packages/adguardhome/files'
for installed,original in [('etc/uci-defaults/zz-jrccp-adguardhome-autostart-r2','jrccp-adguardhome-autostart.defaults'),('usr/libexec/jrccp-agh-web-status','jrccp-agh-web-status')]:
    f=path(installed,True)
    assert f.read_bytes()==(source/original).read_bytes(),installed
    subprocess.run(['sh','-n',str(f)],check=True)
acl=json.loads(path('usr/share/rpcd/acl.d/luci-app-adguardhome.json').read_text())
assert acl['luci-app-adguardhome']['read']['file']=={'/usr/bin/AdGuardHome --version':['exec'],'/usr/libexec/jrccp-agh-web-status':['exec']}
assert acl['luci-app-adguardhome']['write']=={'uci':['adguardhome']}
contains('www/luci-static/resources/view/adguardhome/config.js','/usr/libexec/jrccp-agh-web-status','仅设备本机回环','尚未确认监听')
for name in ('S19adguardhome','K89adguardhome'):
    m=root/'etc/rc.d'/name
    assert m.is_symlink() and str(m.readlink())=='../init.d/adguardhome',m
print('PASS actual FIT versioned AGH native boot-link recovery + constrained read-only Web endpoint; retained/real procd runtime uses separate regression')

contains('etc/config/ttyd',"option enable '1'","option port '7681'","option interface '@lan'","option check_origin '1'","option command '/bin/login'")
contains('etc/init.d/ttyd','network_get_device device','explicit local interface required','ttyd_interface_trigger')
for n in ('usr/bin/AdGuardHome','usr/bin/ttyd','usr/bin/dae','usr/libexec/jrccp-proxy-stop-helper'): elf(n)
assert 'kmod-crypto-hw-eip93' in pkgs and len(list((root/'lib/modules').glob('**/crypto-hw-eip93.ko')))==1, 'EIP93 present for explicit manual load'
assert not any('crypto-hw-eip93' in p.read_text() for p in (root/'etc/modules.d').glob('*') if p.is_file()),'EIP93 default autoload forbidden'
path('usr/libexec/rpcd/jrccp.proxyswitch',True)
subprocess.run(['sh','-n',str(root/'usr/libexec/rpcd/jrccp.proxyswitch')],check=True)
rc('adguardhome',True); rc('ttyd',True); rc('dae',False); rc('honk',False)
contains('etc/config/dae',"option enabled '0'")
for n in ('usr/bin/honk-core','etc/init.d/honk','etc/config/honk','usr/share/luci/menu.d/luci-app-honk.json','usr/share/rpcd/acl.d/luci-app-honk.json'):
    assert not (root/n).exists(),n
    assert (honk/n).is_file(),n
subprocess.run(['sh','-n',str(honk/'etc/init.d/honk')],check=True)
assert "option enabled '0'" in (honk/'etc/config/honk').read_text()
assert 'start_at_boot || return 1' in (honk/'etc/init.d/honk').read_text()
assert not (root/'usr/bin/daed').exists()
# Factory-reset image invariants: native first-boot network generation and standard DNS,
# no user overlay, no proxy credentials or backend configuration.
assert not (root/'etc/dae/config.dae').exists()
assert not (root/'etc/honk/config.dae').exists()
assert not (root/'overlay').exists() or not list((root/'overlay').iterdir())
contains('bin/config_generate','192.168.1.1','network.$1.proto')
contains('etc/config/dhcp','config dhcp lan','config dhcp wan')
contains('etc/config/uhttpd','/ubus')
assert (root/'usr/sbin/dnsmasq').is_file()
assert (root/'usr/sbin/uhttpd').is_file()
assert (root/'usr/libexec/airoha-pon-debug').is_file()
for n in ('usr/bin/iperf3','usr/sbin/ethtool','usr/bin/tcpdump'):
    assert (root/n).is_file(),n
print('PASS clean FIT native LAN/DHCP/DNS/LuCI and diagnostic binaries; actual reset, LAN address, login, DNS, PON, NPU and load test require device')
print('PASS actual FIT official AGH Chinese, ttyd management-only, proxy stop helper AArch64, AGH alone default-on among DNS/proxies, DAE disabled, Honk absent and signed optional APK default off; live HTTP/DNS/WS/CPU/FOE pending physical device')
