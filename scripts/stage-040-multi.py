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
assert 'PKG_VERSION:=0.1.0\nPKG_RELEASE:=3' in recipe
assert '$(eval $(call BuildPackage,luci-app-jrccp-multidial))' in recipe
backend=mp/'root/usr/libexec/rpcd/jrccp.multidial'
# R3 source already contains the table500 routing and unified view; never
# apply the old r2 text mutations again.
assert 'setopt "network.$w.ip4table" 500' in backend.read_text()
backend.chmod(0o755)
view=mp/'htdocs/luci-static/resources/view/jrccp-multidial/index.js'
assert "method: 'preview'" in view.read_text()
test=mp/'tests/test_mock.py'
for cmd in (['sh','-n',backend],['node','--check',view],['python3',test]): subprocess.run(cmd,check=True)
subprocess.run(['node','tests/test_view.js'],cwd=mp,check=True)

# Retain the native implementation and diagnostics, but route all native
# configuration pages under the one JRCCP network menu. Native advanced
# editing is intentionally read-only while the managed policy exists; users can inspect it, not silently diverge.
import json
lm=root/'feeds/luci/applications/luci-app-mwan3'
# Match the pinned native LuCI checkout in both metadata DUMP and the actual APK.
# luci.mk intentionally substitutes "x" for PKG_SRC_VERSION during DUMP.
# Pin the exact checkout version, not an arbitrary placeholder or a new source.
from datetime import datetime, timezone
luci_pin='b014e845e02764842b309435002adaea60263940'
assert subprocess.check_output(['git','-C',str(root/'feeds/luci'),'rev-parse','HEAD'],text=True).strip()==luci_pin
epoch=int(subprocess.check_output(['git','-C',str(root/'feeds/luci'),'show','-s','--format=%ct','HEAD'],text=True).strip())
stamp=datetime.fromtimestamp(epoch,timezone.utc)
version=f'{stamp:%y.%j}.{epoch%86400:05d}~{luci_pin[:7]}'
assert version=='26.356.73733~b014e84',version
mk=lm/'Makefile'
edit(mk,'include ../../luci.mk',f'PKG_SRC_VERSION:={version}\nPKG_VERSION:=$(PKG_SRC_VERSION)\nPKG_RELEASE:=2\n\ninclude ../../luci.mk')
menu=lm/'root/usr/share/luci/menu.d/luci-app-mwan3.json'
menus=json.loads(menu.read_text())
assert set(k for k in menus if k.startswith('admin/network/mwan3/'))=={
    'admin/network/mwan3/'+x for x in ('globals','interface','member','policy','rule','notify')}
del menus['admin/network/mwan3']
for k in list(menus):
    if k.startswith('admin/network/mwan3/'):
        menus[k.replace('admin/network/mwan3/','admin/network/jrccp-multidial/')]=menus.pop(k)
menu.write_text(json.dumps(menus,indent=2)+'\n')
# Do not impose new ACL rights: retain existing native ACL checks on moved
# pages. All native configuration remains visible to authorized admins.
for k in menus:
    if k.startswith('admin/network/jrccp-multidial/'):
        menus[k].setdefault('depends',{})['acl']=['luci-app-mwan3']
menu.write_text(json.dumps(menus,indent=2)+'\n')
# Keep native advanced editing available when no JRCCP policy exists.
# During managed operation make all native forms read-only, keeping their
# values visible. The server independently rejects conflicting edits.
import re
for page in ('globals','interface','member','policy','rule','notify'):
    path=lm/'htdocs/luci-static/resources/view/mwan3/network'/f'{page}.js'
    original=path.read_text()
    assert original.count('return view.extend({')==1
    original=original.replace("'require view';","'require view';\n'require uci as mdUci';",1)
    original=original.replace('return view.extend({','const mdNative = {',1)
    original,count=re.subn(r'\}\)\s*;?\s*$', '};', original)
    assert count==1,page
    if page=='notify':
        assert original.count("'disabled': isReadonlyView")==1
        original=original.replace("'disabled': isReadonlyView","'disabled': this.jrccpManaged || isReadonlyView")
    else:
        assert original.count('s = m.section(')==1,page
        original=original.replace('s = m.section(', 'm.readonly = this.jrccpManaged || m.readonly;\n\t\ts = m.section(',1)
    original+="""
const mdLoad = mdNative.load;
mdNative.load = async function() {
    await mdUci.load('mwan3');
    this.jrccpManaged = mdUci.sections('mwan3').some(function(s) {
        return s.jrccp_owner === 'jrccp-multidial-mwan3-v1';
    });
    if (this.jrccpManaged) {
        this.handleSave = null;
        this.handleSaveApply = null;
        this.handleReset = null;
    }
    return mdLoad ? mdLoad.apply(this, arguments) : undefined;
};
return view.extend(mdNative);
"""
    path.write_text(original)
    subprocess.run(['node','--check',str(path)],check=True)

subprocess.run(['node',str(Path(__file__).with_name('test-040-multi-native-view.js')),
                str(lm/'htdocs/luci-static/resources/view/mwan3/network'),str(menu),
                str(mp/'root/usr/share/luci/menu.d/luci-app-jrccp-multidial.json')],check=True)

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
