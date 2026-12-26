#!/usr/bin/env python3
"""Actual FIT/Clean-reset and same-build signed optional Honk APK checks."""
import hashlib,json,re,subprocess,sys,tempfile
from pathlib import Path
root, manifest, config, apk, bins = map(Path,sys.argv[1:6])
pkgs={line.split()[0]:line.split()[1] for line in manifest.read_text().splitlines() if len(line.split())>=2}
cfg=dict(re.findall(r'^CONFIG_PACKAGE_(.+)=([ym])$',config.read_text(),re.M))
groups={
 'Honk备用代理（整组安装）':'honk luci-app-honk luci-lib-daeuniverse luci-i18n-daeuniverse-zh-cn',
 '大体积Lucky':'lucky luci-app-lucky luci-i18n-lucky-zh-cn',
 '罕用USB无线/旅行中继':'kmod-mt7663u kmod-mt7925u kmod-rtw88-8814au kmod-rtw88-8723du kmod-rtw89-8852au kmod-rtw89-8852bu kmod-rtw89-8852cu kmod-rtw89-8851bu luci-app-travelmate travelmate'
}
core=('kmod-crypto-hw-eip93 airoha-pond airoha-ponctl luci-app-pon kmod-airoha-xpon airoha-pon-debug tcpdump iperf3 ethtool-full '
      'luci-app-airoha-npu airoha-an7583-npu-firmware adguardhome luci-app-adguardhome luci-i18n-adguardhome-zh-cn '
      'ttyd luci-app-ttyd luci-i18n-ttyd-zh-cn dae luci-app-daede luci-app-jrccp-proxy-switch '
      'usbip usbip-client usbip-server kmod-usbip kmod-usbip-client kmod-usbip-server luci-app-usbip-control kmod-usb-net-rtl8152 kmod-usb-net-asix-ax88179 '
      'luci-app-jrccp-multidial mwan3 luci-app-mwan3 luci-app-iptv luci-theme-vantage luci-app-vantage '
      'luci-app-oaf luci-i18n-oaf-zh-cn appfilter kmod-oaf omcproxy luci-app-omcproxy p910nd luci-app-p910nd luci-i18n-p910nd-zh-cn '
      'luci-app-ddns-go ddns-go kmod-usb-storage kmod-usb-storage-uas kmod-fs-vfat kmod-fs-exfat kmod-fs-ext4 kmod-fs-ntfs3 e2fsprogs').split()
assert set(core)<=pkgs.keys(),sorted(set(core)-pkgs.keys())
assert cfg.get('libpcap')=='y' and 'libpcap1' in pkgs and pkgs['libpcap1'].startswith('1.11.1-'),'tcpdump libpcap ABI/runtime'
for n in core: assert cfg.get(n)=='y',(n,cfg.get(n))
for n in ('ponctl','pon-debug','tcpdump','iperf3','ethtool'):
    assert any(p.is_file() and p.stat().st_mode&0o111 for p in (root/'usr/bin'/n,root/'usr/sbin'/n,root/'sbin'/n)),n
    print('RESET CORE executable',n)
assert any(p.is_file() for p in (root/'usr/lib').glob('libpcap.so.*')),'libpcap runtime'
assert pkgs['uhttpd']==pkgs['uhttpd-mod-ubus']=='2026.11.05~93b05e0b-r2','GHSA-788h-w5m4-j5xv'
for pkg in ('libiwinfo20230701','iwinfo'): # ABI name can vary; existing formal gate validates iwinfo version
    if pkg in pkgs: print('SECURITY',pkg,pkgs[pkg])
for p in ('etc/config/honk','etc/init.d/honk','usr/bin/honk-core','usr/share/luci/menu.d/luci-app-honk.json','usr/share/rpcd/acl.d/luci-app-honk.json','www/luci-static/resources/daeuniverse','usr/libexec/daeuniverse-pkg'):
    assert not (root/p).exists(),('Honk optional payload leaked into FIT',p)
for p in ('etc/config/daede','usr/share/luci/menu.d/luci-app-daede.json','usr/share/rpcd/acl.d/luci-app-daede.json','usr/lib/lua/luci/i18n/daede.zh-cn.lmo'):
    assert (root/p).is_file() and (root/p).stat().st_size>0,p
def apk_for(n):
    found=list(bins.rglob(n+'-[0-9]*.apk')); assert len(found)==1,(n,found);return found[0]
keys=str(root/'etc/apk/keys')
def invoke(*args):
    return subprocess.check_output([str(apk),'--keys-dir',keys,'--no-network',*map(str,args)],text=True)
for label,names in groups.items():
    for n in names.split():
        assert cfg.get(n)=='m' and n not in pkgs,(label,n,cfg.get(n),pkgs.get(n))
        p=apk_for(n); invoke('verify',p)
        print('OPTIONAL',label,n,hashlib.sha256(p.read_bytes()).hexdigest(),p.stat().st_size,p)
# Clean factory FIT only, never a retained live overlay.
assert (root/'overlay').is_dir() and not any((root/'overlay').iterdir()),'FIT has pre-populated overlay'
for q in ('etc/config/network','etc/board.json','etc/adguardhome/adguardhome.yaml','etc/dae/config.dae','etc/config/daed_luci'):
    assert not (root/q).exists(),('unexpected preseed/config on clean image',q)
shadow=(root/'etc/shadow').read_text()
assert next(x.split(':')[1] for x in shadow.splitlines() if x.startswith('root:')) in ('','!','*','!*'),'unexpected preseeded root credential'
board=(root/'etc/board.d/02_network').read_text()
assert 'nokia,xg-040g-mf-ubi)' in board and 'ucidef_set_interfaces_lan_wan "lan1 lan2 lan3 lan4" "pon0"' in board
generate=(root/'bin/config_generate').read_text()
assert '192.168.1.1' in generate # source factory default, no live WAN assumption
dhcp=(root/'etc/config/dhcp').read_text()
assert re.search(r'config dhcp lan\s+option interface\s+lan\s+option start\s+100',dhcp)
assert re.search(r'option dhcpv4\s+server',dhcp) and re.search(r'config dhcp wan\s+option interface\s+wan\s+option ignore\s+1',dhcp)
assert not re.search(r'(?m)^\s*option port\s+0\s*$',dhcp),'default dnsmasq DNS disabled'
for n in ('dnsmasq','network','firewall','rpcd','uhttpd','pon','airoha-pond','ttyd','adguardhome','appfilter'):
    assert list((root/'etc/rc.d').glob('S*'+n)),('factory service disabled',n)
for n in ('dae','honk','usbipd','mwan3','omcproxy','p910nd','ddns-go'):
    assert not list((root/'etc/rc.d').glob('S*'+n)),('unexpected factory autostart',n)
assert (root/'etc/uci-defaults/00_uhttpd_ubus').is_file() and (root/'www/cgi-bin/luci').is_file()
assert (root/'etc/dae/example.dae').stat().st_size>0
assert "option enabled '0'" in (root/'etc/config/dae').read_text()
assert "option active_backend 'dae'" in (root/'etc/config/daede').read_text()
assert '--web-addr "$lan_ip:8080"' in (root/'etc/init.d/adguardhome').read_text()
assert not re.search(r'127\.0\.0\.1[#:]5353',dhcp),'factory DHCP/DNS must not point at unconfigured AGH'
print('PASS clean FIT factory reset policy: native LAN/pon0 board config generator, DNS/DHCP/UHTTPD/LuCI+PON enabled, no preseeded private config or unexpected root credential; AGH wizard, DAE stopped, Honk absent')
# Verify exact optional payload only, never execute scripts against the host.
with tempfile.TemporaryDirectory() as d:
    d=Path(d)
    for n in groups['Honk备用代理（整组安装）'].split():
        a=apk_for(n);invoke('extract','--destination',d,a)
    exe=d/'usr/bin/honk-core'
    assert hashlib.sha256(exe.read_bytes()).hexdigest()=='a8d0bfbb801fc178ba283bcafddf37743fbaae0772ad539c24bef712ee89ad3c'
    output=subprocess.check_output(['qemu-aarch64','-L',str(root),str(exe),'--version'],text=True);assert '0.1.0-beta.8' in output,output
    init=(d/'etc/init.d/honk').read_text()
    for value in ('package operation: explicit manual start required','jrccp-proxy-exclusive','jrccp-proxy-core.lock','/usr/bin/util-linux-flock'):assert value in init,value
    conf=(d/'etc/config/honk').read_text();assert "option enabled '0'" in conf
    for path in ('etc/init.d/honk','etc/uci-defaults/90-honk-autostart','usr/libexec/daeuniverse-pkg'):
        subprocess.run(['sh','-n',str(d/path)],check=True)
    assert 'PonWrt online update refused: APK simulation failed' in (d/'usr/libexec/daeuniverse-pkg').read_text()
    assert 'PKG_UPGRADE:-0' in (d/'etc/uci-defaults/90-honk-autostart').read_text()
    for path in ('usr/share/luci/menu.d/luci-app-honk.json','usr/share/rpcd/acl.d/luci-app-honk.json'):
        j=json.loads((d/path).read_text());assert isinstance(j,dict) and j,path
    js=d/'www/luci-static/resources/daeuniverse/service.js';subprocess.run(['node','--check',str(js)],check=True)
    assert list(d.rglob('daeuniverse.zh-cn.lmo')),'compiled Honk shared Chinese translation absent'
    print('PASS signed Honk core/UI/library/Chinese optional payload, native ARM64 beta.8, fail-closed update and disabled installation source')
# Report exact actual firmware root manifest and every configured m, including
# incidental dependencies. Existing final workflow verifies all APK signatures.
print('RESET_MANIFEST_BEGIN')
for n,v in sorted(pkgs.items()):print(n,v)
print('RESET_MANIFEST_END\nCONFIG_MODULE_SELECTION_BEGIN')
for n,m in sorted(cfg.items()):
    if m=='m':print(n)
print('CONFIG_MODULE_SELECTION_END\nALL_SAME_BUILD_APK_FILES_BEGIN')
for p in sorted(bins.rglob('*.apk')):print(p)
print('ALL_SAME_BUILD_APK_FILES_END')
