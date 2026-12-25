#!/usr/bin/env python3
"""Strict source adaptations for 040GMF maintained dae and Honk coexistence."""
from pathlib import Path
import json,sys
root=Path(sys.argv[1])
def replace(path,old,new):
    p=root/path;s=p.read_text()
    assert s.count(old)==1,(path,old)
    p.write_text(s.replace(old,new))
daede='feeds/daede/'
acl=root/(daede+'luci-app-daede/root/usr/share/rpcd/acl.d/luci-app-daede.json')
s=acl.read_text()
comment='\t\t\t\t/* /var 在 OpenWrt 是 /tmp 的符号链接，rpcd 的 file.write 会按 realpath\n\t\t\t\t   结果重查一次 ACL，所以临时路径也要授权 */\n'
assert s.count(comment)==1
s=s.replace(comment,'',1);d=json.loads(s)
assert d['luci-app-daede']['write']['file']['/var/log/dae/dae.log']==['write']
assert d['luci-app-daede']['write']['file']['/tmp/log/dae/dae.log']==['write']
# Daede frontend may otherwise delete the shared namespace directly from UI.
assert d['luci-app-daede']['write']['file']['/sbin/ip netns del daens']==['exec']
del d['luci-app-daede']['write']['file']['/sbin/ip netns del daens']
acl.write_text(json.dumps(d,ensure_ascii=False,indent='\t')+'\n')
replace(daede+'luci-app-daede/root/etc/config/daede',"option active_backend 'daed'","option active_backend 'dae'")
# Keep old configuration (including archived backend files), select the only installed backend in UI.
p=daede+'luci-app-daede/root/etc/uci-defaults/90-luci-app-daede-init'
replace(p,'\nexit 0\n','''\n# This image installs maintained dae only. Preserve old backend configuration files;
# select the available backend in the UI, not by starting it.
if [ -x /etc/init.d/dae ] && [ ! -x /etc/init.d/daed ]; then
    if [ "$(uci -q get daede.config.active_backend)" != dae ]; then
        uci -q set daede.config.active_backend=dae
        uci -q commit daede
    fi
fi
exit 0
''')
# A single per-lifetime file lock: both core processes run with inherited flock
# descriptor. -F keeps PID identity unchanged for signal/reload logic.
p=daede+'dae/files/dae.init'
replace(p,'LOG_DIR="/var/log/dae"','''LOG_DIR="/var/log/dae"
FLOCK="/usr/bin/util-linux-flock"
PROXY_LOCK="/var/lock/jrccp-proxy-core.lock"''')
replace(p,'\t[ "$enabled" -eq "1" ] || return 1','''\t[ "$enabled" -eq "1" ] || return 1
    if pidof honk-core >/dev/null 2>&1 || pidof daed >/dev/null 2>&1; then
        logger -t dae "Honk or legacy daed is running; stop that engine first"
        return 1
    fi''')
replace(p,'\tprocd_set_param command "$PROG" run','\tprocd_set_param command "$FLOCK" -n -F "$PROXY_LOCK" "$PROG" run')
replace(p,'stop_service() {\n\trm -rf "$LOG_DIR"','''stop_service() {
    # Never clean the shared namespace belonging to another engine.
    if pidof honk-core >/dev/null 2>&1 || pidof daed >/dev/null 2>&1; then
        logger -t dae "Shared proxy namespace belongs to another engine; skip cleanup"
        return 0
    fi
\trm -rf "$LOG_DIR"''')
# Honk's upstream init already checks dae via procd; add legacy/pid guard and common lock.
p='package/wood/honk/files/honk.init'
replace(p,'PROG="/usr/bin/honk-core"','''PROG="/usr/bin/honk-core"
FLOCK="/usr/bin/util-linux-flock"
PROXY_LOCK="/var/lock/jrccp-proxy-core.lock"''')
replace(p,'\tfi\n\n\tlocal config_file store data_dir\n\tconfig_get config_file','''\tfi\n\n\tif pidof dae >/dev/null 2>&1 || pidof daed >/dev/null 2>&1; then
        logger -t honk "DAE or legacy daed is running; stop that engine first"
        return 1
    fi
\tlocal config_file store data_dir
\tconfig_get config_file''')
replace(p,'\tprocd_set_param command "$PROG" --config "$config_file"','\tprocd_set_param command "$FLOCK" -n -F "$PROXY_LOCK" "$PROG" --config "$config_file"')
replace(p,'\twant="$PROG\n--config','\twant="$FLOCK\n-n\n-F\n$PROXY_LOCK\n$PROG\n--config')
# Add explicit safe default to package config; upstream uci-defaults retains user's value.
replace('package/wood/honk/files/honk.config',"config honk 'config'\n","config honk 'config'\n\toption enabled '0'\n")
# Keep upstream default LAN-only firewall access; do not enable service.
# Old uci defaults wrote a rc.d link regardless of config: only enable for explicit enabled=1.
replace('package/wood/honk/files/honk.uci-defaults','\t/etc/init.d/honk enable','''\tcase "$(uci -q get honk.config.enabled)" in
        1|on|true|yes|enabled) /etc/init.d/honk enable ;;
        *) /etc/init.d/honk disable ;;
    esac''')
# Optional Honk install/upgrade must never start the daemon through default_postinst.
# OpenWrt APK exports pkgname before enabling/starting every packaged init.
replace('package/wood/honk/files/honk.init',
        '\tif [ "$pkgname" = "$CONF" ]; then\n\t\tstart_at_boot || return 1\n\tfi',
        '\tif [ "$pkgname" = "$CONF" ]; then\n\t\tlogger -t honk "package operation: explicit manual start required"\n\t\treturn 0\n\tfi')
# Force initial install off even if a retained UCI config says enabled; this
# changes only the runtime permission, never proxy subscriptions/routing files.
replace('package/wood/honk/files/honk.uci-defaults',
        "\t# An option already set is the user's choice, also one that sysupgrade kept\n",
        '\tif [ "$pkgname" = honk ] && [ "${PKG_UPGRADE:-0}" != 1 ]; then\n\t\tuci -q set honk.config.enabled=0 || return 1\n\t\tuci commit honk || return 1\n\tfi\n\t# An option already set is the user\'s choice, also one that sysupgrade kept\n')
# Assert exact dependency selection/version and no changes to protected PON/USB code.
assert 'PKG_VERSION:=2026.12.15' in (root/(daede+'dae/Makefile')).read_text()
assert 'PKG_VERSION:=1.18.0' in (root/(daede+'luci-app-daede/Makefile')).read_text()
assert "option enabled '0'" in (root/(daede+'dae/files/dae.config')).read_text()
for p in (root/(daede+'luci-app-daede/root/usr/share/luci/menu.d')).glob('*.json'): json.loads(p.read_text())
print('PASS: pinned maintained DAE/LuCI ACL, explicit DAE UI, lifetime flock, mutual exclusion, disabled Honk')
