#!/usr/bin/env python3
"""Stage pinned multi-dial source, explicit opt-in MWAN3, and proxy exclusion."""
from pathlib import Path
import shutil,sys,subprocess
root=Path(sys.argv[1])
src=Path(sys.argv[2])
dest=root/'package/wood'
def edit(p,old,new):
    t=p.read_text()
    assert t.count(old)==1,(p,old,t.count(old))
    p.write_text(t.replace(old,new,1))
mp=dest/'luci-app-jrccp-multidial'
shutil.copytree(src,mp)
# PonWrt include/scan.mk discovers explicit textual BuildPackage markers.
# Preserve a fixed package declaration rather than assuming luci.mk alone scans.
recipe=(mp/'Makefile').read_text()
assert 'PKG_NAME:=luci-app-jrccp-multidial' in recipe
assert 'PKG_VERSION:=0.1.0\nPKG_RELEASE:=2' in recipe
assert '$(eval $(call BuildPackage,luci-app-jrccp-multidial))' in recipe
backend=mp/'root/usr/libexec/rpcd/jrccp.multidial'
edit(backend,'setopt "network.$w.defaultroute" 0 && setopt "network.$w.peerdns" 0',
     'setopt "network.$w.defaultroute" 1 && setopt "network.$w.ip4table" 500 && setopt "network.$w.peerdns" 0')
backend.chmod(0o755)
view=mp/'htdocs/luci-static/resources/view/jrccp-multidial/index.js'
edit(view,'本插件只创建附加 IPv4 PPPoE 会话，不启用负载均衡、IPv6-PD 或单连接带宽叠加。','本页面只管理附加 IPv4 PPPoE 会话。负载均衡请在「网络 → 负载均衡 (MWAN3)」单独启用和验收。不支持 IPv6-PD 多拨或单连接带宽叠加。')
edit(view,'负载均衡：未实现','负载均衡：在 MWAN3 单独设置')
test=mp/'tests/test_mock.py'
edit(test,"    assert result['jrccp_md_w2']['defaultroute']=='0'","    assert result['jrccp_md_w2']['defaultroute']=='1'\n    assert result['jrccp_md_w2']['ip4table']=='500'")
for cmd in (['sh','-n',backend],['node','--check',view],['python3',test]): subprocess.run(cmd,check=True)
subprocess.run(['node','tests/test_view.js'],cwd=mp,check=True)

mw=root/'feeds/packages/net/mwan3'
mkmw=mw/'Makefile'
edit(mkmw,'+iptables \\\n','+iptables-nft \\\n')
edit(mkmw,'+IPV6:ip6tables \\\n','+IPV6:ip6tables-nft \\\n')
source=mw/'files/etc/config/mwan3'
assert "option mmx_mask '0x3F00'" in source.read_text()
interfaces=['wan']+[f'jrccp_md_w{i}' for i in range(2,9)]
config=["config globals 'globals'\n\toption mmx_mask '0x3F00'\n\tlist rt_table_lookup '500'\n"]
for i,name in enumerate(interfaces):
    config.append(f"""config interface '{name}'
	option enabled '0'
	option family 'ipv4'
	option initial_state 'offline'
	option reliability '1'
	list track_ip '1.1.1.1'
	list track_ip '9.9.9.9'
""")
    config.append(f"""config member 'dial{i}'
	option interface '{name}'
	option metric '1'
	option weight '1'
""")
policy="config policy 'pppoe_balanced'\n\toption last_resort 'default'\n"
policy+=''.join(f"\tlist use_member 'dial{i}'\n" for i in range(len(interfaces)))
config.append(policy)
config.append("""config rule 'lan_balanced'
	option family 'ipv4'
	option src_iface 'lan'
	option dest_ip '0.0.0.0/0'
	option use_policy 'pppoe_balanced'
""")
source.write_text('\n'.join(config))
init=mw/'files/etc/init.d/mwan3'
# Upstream hotplug calls mwan3_init before checking running; even a read-only
# status command can create /var/run/mwan3. A dedicated activation marker
# must therefore precede any initialization, and distinguish state from cache.
for hook in ('15-mwan3','16-mwan3-user'):
    edit(mw/'files/etc/hotplug.d/iface'/hook,'#!/bin/sh\n',
         '#!/bin/sh\n[ -f /var/run/jrccp-mwan3.active ] || exit 0\n')
edit(init,'[ -d "$MWAN3_STATUS_DIR" ]','[ -f /var/run/jrccp-mwan3.active ] && [ -d "$MWAN3_STATUS_DIR" ]')
edit(init,'start_service() {',r'''start_service() {
	# Serialize transparent-proxy startup versus routing/mark setup.
	exec 7>/var/lock/jrccp-proxy-core.lock
	/usr/bin/util-linux-flock -n 7 || { logger -t mwan3 "JRCCP: proxy engine owns routing"; return 1; }
	if pidof dae honk-core daed >/dev/null 2>&1 ||
	   [ "$(uci -q get dae.config.enabled)" = 1 ] ||
	   [ "$(uci -q get honk.config.enabled)" = 1 ]; then
		logger -t mwan3 "JRCCP: disable transparent proxy before enabling MWAN3"
		exec 7>&-
		return 1
	fi
	# All factory interfaces disabled: do not install marks/routes until explicitly enabled.
	config_load mwan3
	local requested=0 section
	for section in $(uci -q -X show mwan3 | sed -n 's/^mwan3\.\([A-Za-z0-9_]*\)=interface$/\1/p'); do
		[ "$(uci -q get mwan3.$section.enabled)" != 1 ] || requested=1
	done
	if [ "$requested" != 1 ]; then exec 7>&-; return 1; fi
	(umask 077; : > /var/run/jrccp-mwan3.active) || { exec 7>&-; return 1; }
''')
edit(init,'\tfi\n}\n\nstop_service() {','\tfi\n\texec 7>&-\n}\n\nstop_service() {\n\t[ -f /var/run/jrccp-mwan3.active ] || return 0\n')
edit(init,'rm -rf $MWAN3_STATUS_DIR $MWAN3TRACK_STATUS_DIR','rm -rf $MWAN3_STATUS_DIR $MWAN3TRACK_STATUS_DIR\n\trm -f /var/run/jrccp-mwan3.active')
# A proxy wrapper checks while holding the same lifetime lock, including when
# procd starts the process after start_service has returned.
wrapper=root/'files/usr/libexec/jrccp-proxy-exclusive'
wrapper.parent.mkdir(parents=True,exist_ok=True)
wrapper.write_text('''#!/bin/sh
# Runs only under proxy-core lifetime lock.
if [ -f /var/run/jrccp-mwan3.active ] || pidof mwan3rtmon mwan3track >/dev/null 2>&1 ||
   iptables -t mangle -S mwan3_hook >/dev/null 2>&1 || ip6tables -t mangle -S mwan3_hook >/dev/null 2>&1; then
 logger -t jrccp "Stop MWAN3 before starting transparent proxy"
 exit 1
fi
case "$1" in /usr/bin/dae|/usr/bin/honk-core) exec "$@";; *) exit 1;; esac
''')
wrapper.chmod(0o755)
for name in ('dae','honk'):
    p=dest/name/'files'/f'{name}.init'
    edit(p,'start_service() {','''start_service() {
	if /etc/init.d/mwan3 enabled >/dev/null 2>&1 ||
	   [ -f /var/run/jrccp-mwan3.active ] || pidof mwan3rtmon mwan3track >/dev/null 2>&1 ||
	   iptables -t mangle -S mwan3_hook >/dev/null 2>&1 || ip6tables -t mangle -S mwan3_hook >/dev/null 2>&1; then
		logger -t jrccp "Disable and stop MWAN3 before transparent proxy"
		return 1
	fi''')
    edit(p,'"$PROXY_LOCK" "$PROG"','"$PROXY_LOCK" /usr/libexec/jrccp-proxy-exclusive "$PROG"')
    if name=='honk':
        edit(p,'$PROXY_LOCK\n$PROG\n','$PROXY_LOCK\n/usr/libexec/jrccp-proxy-exclusive\n$PROG\n')
    subprocess.run(['sh','-n',p],check=True)
subprocess.run(['sh','-n',init],check=True)

# Native daemon is only run by C gateway inside separate network namespace.
native=root/'feeds/packages/net/usbip/files/usbipd.init'
assert 'START=80\n' in native.read_text()
native.write_text('''#!/bin/sh /etc/rc.common
START=80
USE_PROCD=1
start_service() {
	logger -t usbipd "Start USB/IP via the authorized device control center"
	return 1
}
boot() { return 0; }
''')
(root/'feeds/packages/net/usbip/files/usbipd.conf').write_text("""config server
	option enable '0'
	option port '3240'
	option ipv4 '1'
	option ipv6 '0'
""")
print('PASS: exact pinned multi-dial+MWAN3, all disabled, proxy lock and native USB/IP host daemon opt-out')
