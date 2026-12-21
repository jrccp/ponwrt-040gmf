#!/usr/bin/env python3
"""Adapt the pinned upstream 231 MIT USB/IP UI to 040GMF management LAN only."""
from pathlib import Path
import json,sys
p=Path(sys.argv[1])
def edit(path, pairs):
    f=p/path; s=f.read_text()
    for old,new in pairs:
        assert s.count(old)==1,(path,old)
        s=s.replace(old,new,1)
    f.write_text(s)
# One chosen busid and management ingress interface/IPv4 tuple, not a global port allow.
nft=p/'root/etc/nftables.d/90-usbip-control.nft'
nft.write_text('''set usbip_control_peers {
    type ifname . ipv4_addr
    flags timeout
    timeout 30m
}
chain usbip_control_input {
    type filter hook input priority -10; policy accept;
    iifname . ip saddr @usbip_control_peers tcp dport 3240 return
    tcp dport 3240 drop
}
''')
edit('root/usr/libexec/usbip-control/common.sh',[
('ip -4 route get "$1" 2>/dev/null | awk \'NR==1 && $1 !~ /^(local|broadcast|multicast|unreachable|blackhole)$/ && $0 ~ / dev br-lan( |$)/ && $0 !~ / via / {ok=1} END{exit !ok}\'',
 'ip -4 route get "$1" 2>/dev/null | awk -v lan="$lan_dev" \'NR==1 && $1 !~ /^(local|broadcast|multicast|unreachable|blackhole)$/ && $0 !~ / via / {for(i=1;i<NF;i++) if($i=="dev" && $(i+1)==lan) ok=1} END{exit !ok}\''),
('lan_ready() { [ "$(ubus call network.interface.lan status 2>/dev/null | jsonfilter -e \'@.l3_device\')" = br-lan ]; }',
'''lan_ready() {
    lan_dev="$(ubus -t 3 call network.interface.lan status 2>/dev/null | jsonfilter -e '@.l3_device')"
    case "$lan_dev" in br-lan|br-lan.1) return 0 ;; *) return 1 ;; esac
}''')])
# Strict first release: standard USB Printer Class only. All unknown vendor,
# hub, storage, wireless, and composite non-printer interfaces fail closed.
s=p/'root/usr/libexec/usbip-control/server.sh'
t=s.read_text()
start=t.index('local_device() {')
end=t.index('native_started()',start)
t=t[:start]+'''local_device() {
    local base="/sys/bus/usb/devices/$1" p c found=0
    valid_bus "$1" || return 1
    [ -r "$base/idVendor" ] && [ -r "$base/idProduct" ] || return 1
    [ "$(cat "$base/idVendor")":"$(cat "$base/idProduct")" != 0bda:8179 ] || return 1
    [ "$(cat "$base/bDeviceClass" 2>/dev/null)" = 00 ] || return 1
    [ "$(cat "$base/bNumConfigurations" 2>/dev/null)" = 1 ] || return 1
    for p in "$base":*/bInterfaceClass; do
        [ -r "$p" ] || return 1
        c="$(cat "$p")"
        [ "$c" = 07 ] || return 1
        found=1
    done
    [ "$found" = 1 ]
}
''' + t[end:]
assert t.count('iifname "br-lan" ip saddr @usbip_control_peers tcp dport 3240 return')==1
t=t.replace('iifname "br-lan" ip saddr @usbip_control_peers tcp dport 3240 return','iifname . ip saddr @usbip_control_peers tcp dport 3240 return')
t=t.replace('local_device "$bus" && ! storage_device "$bus"','local_device "$bus"')
t=t.replace('! native_started || ! is_bound "$bus" ||','! native_started || ! is_bound "$bus" || ! local_device "$bus" ||')
t=t.replace('"{ $peer timeout 30m }"', '"{ \\"$lan_dev\\" . $peer timeout 30m }"')
assert 'nft add element inet "$table" "$setname" "{ \\"$lan_dev\\" . $peer timeout 30m }"' in t
s.write_text(t)
edit('root/usr/libexec/usbip-control/diagnostics.sh',[
('local_device "$bus" && ! storage_device "$bus" && ! is_bound "$bus"','local_device "$bus" && ! is_bound "$bus"')])
# Client CLI is needed for local bind/unbind, but no remote client through LuCI.
r=p/'root/usr/libexec/rpcd/usbip-control'; s=r.read_text()
s=s.replace('. /usr/libexec/usbip-control/client.sh\n','')
s=s.replace(',"remote":{"peer":"string"},"attach":{"bus":"string","peer":"string"},"detach":{"port":"string"}','')
s=s.replace('call:share|call:stop|call:remote|call:attach|call:detach','call:share|call:stop')
s=s.replace('\tremote) control_remote ;;\n\tattach) control_attach ;;\n\tdetach) control_detach ;;\n','')
r.write_text(s)
(p/'root/usr/libexec/usbip-control/client.sh').unlink()
acl=p/'root/usr/share/rpcd/acl.d/luci-app-usbip-control.json'
d=json.loads(acl.read_text()); d['luci-app-usbip-control']['write']['ubus']['usbip-control']=['share','stop'];acl.write_text(json.dumps(d,indent=2)+'\n')
j=p/'htdocs/luci-static/resources/view/usbip-control.js';s=j.read_text()
s=s.replace("status: [], share: ['bus', 'peer'], stop: [], remote: ['peer'],\n\tattach: ['bus', 'peer'], detach: ['port']","status: [], share: ['bus', 'peer'], stop: []")
for line in s.splitlines(True):
    if any(x in line for x in ("const remote =","const remoteId =","const port =","const output =","const ports =","ports.textContent")):
        s=s.replace(line,'',1)
a=s.index("\t\t\tsection(_('Connect to a remote USB device'),")
b=s.index("\t\t\tsection(_('Diagnostics'),",a)
s=s[:a]+s[b:]
s=s.replace('USB storage is not shared by this page.','Only standard USB printers are eligible; storage, hubs, Wi-Fi and unknown classes are blocked.')
j.write_text(s)
# Existing upstream fixture tests + checked 040-specific network tuple and classes.
test=p/'tests/check.py';s=test.read_text().replace("{'share','stop','remote','attach','detach'}","{'share','stop'}")
s=s.replace("ROUTE='192.168.1.30 dev br-lan src 192.168.1.1'","lan_dev=br-lan\nROUTE='192.168.1.30 dev br-lan src 192.168.1.1'",1)
s=s.replace("pass valid_bus 1-2.3","lan_dev=br-lan.1\nROUTE='192.168.1.30 dev br-lan.1 src 192.168.1.1'\npass valid_peer 192.168.1.30\nROUTE='192.168.1.30 dev br-lan.85 src 192.168.0.1'\nreject valid_peer 192.168.1.30\npass valid_bus 1-2.3")
s += '''\n# Run the actual eligibility function using isolated sysfs fixtures.
with tempfile.TemporaryDirectory() as d:
    root=pathlib.Path(d)
    for bus,vid,pid,cls,iface in [('1-1','1234','5678','00','07'),('1-2','0bda','8179','00','ff'),('1-3','abcd','0001','00','ff'),('1-4','1d6b','0002','09','09'),('1-5','abcd','0002','00','08'),('1-6','abcd','0003','00','e0')]:
        device=root/bus;device.mkdir()
        for name,value in [('idVendor',vid),('idProduct',pid),('bDeviceClass',cls),('bNumConfigurations','1')]:
            (device/name).write_text(value+'\\n')
        interface=root/(bus+':1.0');interface.mkdir();(interface/'bInterfaceClass').write_text(iface+'\\n')
    test=root/'run.sh';test.write_text(defs+(mods/'server.sh').read_text().replace('/sys/bus/usb/devices',str(root))+'\\nlocal_device 1-1 || exit 4\\nfor bus in 1-2 1-3 1-4 1-5 1-6; do local_device "$bus" && exit 5; done\\nexit 0\\n')
    subprocess.run(['sh',str(test)],check=True)
print('PASS: only standard printer, reject 0bda:8179, vendor unknown, root hub, storage, wireless and management VLAN isolation')
'''
test.write_text(s)
f=p/'tests/firewall-netns.sh';s=f.read_text().replace('br-lan','br-lan.1').replace("'{ 10.77.1.10 timeout 4s }'","'{ \"br-lan.1\" . 10.77.1.10 timeout 4s }'")
assert '"br-lan.1" . 10.77.1.10' in s
f.write_text(s)
# Explicit package recipe (rather than standalone luci.mk scan); command usbip resides in usbip-client.
p.joinpath('Makefile').write_text('''include $(TOPDIR)/rules.mk
PKG_NAME:=luci-app-usbip-control
PKG_VERSION:=0.1.0
PKG_RELEASE:=2
PKG_LICENSE:=MIT
PKG_LICENSE_FILES:=LICENSE
PKG_BUILD_DIR:=$(BUILD_DIR)/$(PKG_NAME)-$(PKG_VERSION)
include $(INCLUDE_DIR)/package.mk
define Package/luci-app-usbip-control
  SECTION:=luci
  CATEGORY:=LuCI
  SUBMENU:=3. Applications
  TITLE:=USB/IP management-LAN printer sharing
  DEPENDS:=+luci-base +rpcd +firewall4 +usbip-client +usbip-server +flock +ip-full
  PKGARCH:=all
endef
define Build/Prepare
endef
define Build/Configure
endef
define Build/Compile
endef
define Package/luci-app-usbip-control/install
	$(INSTALL_DIR) $(1)/www
	$(CP) ./htdocs/. $(1)/www/
	$(CP) ./root/. $(1)/
	chmod 0755 $(1)/usr/libexec/rpcd/usbip-control
endef
$(eval $(call BuildPackage,luci-app-usbip-control))
''')
p.joinpath('README.md').write_text('''# 040GMF USB/IP printer sharing
Derived from the independent MIT 231 USB/IP control-source archive SHA256 95f4f41961e464bc05aea379703e1d45f3986f9dc714bd354e6324519c121b51. Preserve MIT LICENSE. 040GMF first release allows only standard USB class 07 printers, one busid and one management LAN IPv4 peer for 30 minutes. Only network.interface.lan device br-lan or br-lan.1 is eligible; br-lan.85 and other devices fail closed. IPv6/WAN are blocked and no auto-bind/boot sharing. USB/IP itself is unencrypted and unauthenticated; use only trusted LAN. Unsupported multifunction vendor-class printers require explicit further audit. No remote attachment UI or ACL. Test syntax, actual UI mock, eligibility fixture and isolated nft namespace before build; physical printer and Windows client still require real device testing.
''')
