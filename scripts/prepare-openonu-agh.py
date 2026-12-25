#!/usr/bin/env python3
"""OpenONU AGH: official GUI semantics, default-on, first-run LAN-only wizard."""
from pathlib import Path
import subprocess, sys, tempfile
root=Path(sys.argv[1])/'package/wood/adguardhome/files'
def replace(path, old, new):
    p=root/path; data=p.read_text(); assert data.count(old)==1,(path,old)
    p.write_text(data.replace(old,new,1))
replace('adguardhome.conf',"config adguardhome 'config'\n", "config adguardhome 'config'\n\toption enabled '1'\n")
replace('adguardhome.init','\tlocal gc maxprocs memlimit\n','\tlocal enabled gc maxprocs memlimit lan_ip\n')
replace('adguardhome.init',"\t\t'config:string' \\\n","\t\t'enabled:bool:1' \\\n\t\t'config:string' \\\n")
replace('adguardhome.init',"\t\t'work_dir:string:/var/lib/adguardhome'\n", "\t\t'work_dir:string:/var/lib/adguardhome' || return 1\n\n\t[ \"$enabled\" = 1 ] || return 1\n")
# Only for a truly missing config: bind the upstream setup wizard to the
# actual management LAN IP, never a hard-coded 192.168.1.186/wildcard.  Preserve
# a retained config and its exact Web/DNS binding.  No preconfigured blank user.
replace('adguardhome.init','\tprocd_open_instance adguardhome\n', '''\tif [ ! -f "$config_file" ]; then
\t\t. /lib/functions/network.sh
\t\tnetwork_get_ipaddr lan_ip lan && [ -n "$lan_ip" ] || {
\t\t\tlogger -t adguardhome 'first-run wizard waits for LAN IPv4 address'
\t\t\treturn 1
\t\t}
\tfi
\tprocd_open_instance adguardhome
''')
replace('adguardhome.init','\tprocd_append_param command --config "$config_file"\n', '''\tprocd_append_param command --config "$config_file"
\tif [ -n "$lan_ip" ]; then
\t\tprocd_append_param command --web-addr "$lan_ip:8080"
\t\tprocd_append_param env ADGUARD_HOME_DEFAULT_WEB_PORT=8080
\tfi
''')
replace('adguardhome.init','\tprocd_set_param respawn\n','\t# Bounded and delayed retries; do not churn on a fatal DNS bind failure.\n\tprocd_set_param respawn 3600 10 3\n')
replace('adguardhome.init',"\tprocd_add_reload_trigger adguardhome\n\n\tif [ -n \"$ADGUARDHOME_BOOT\" ]; then\n\t\t# Wait for interfaces to be up before starting AdGuard Home for real.\n\t\t# Prevents issues like https://github.com/openwrt/packages/issues/21868.\n\t\tprocd_add_raw_trigger 'interface.*.up' 5000 /etc/init.d/adguardhome restart\n\tfi", "\tprocd_add_reload_trigger adguardhome\n\tif [ -n \"$ADGUARDHOME_BOOT\" ]; then\n\t\t# Preserve native deferred boot on interface-up, including retained topology.\n\t\tprocd_add_raw_trigger 'interface.*.up' 5000 /etc/init.d/adguardhome restart\n\telse\n\t\t# If the first event preceded management LAN readiness, retry on LAN up.\n\t\tprocd_add_interface_trigger 'interface.*.up' lan /etc/init.d/adguardhome restart\n\tfi")
# Migration never overrides an explicit disabled value.  Fresh setup is not
# complete until the user creates credentials and chooses DNS port 5353.
replace('adguardhome.defaults','start_service() {\n', '''start_service() {
\tcase "$(uci -q get adguardhome.config.enabled)" in
\t\t0|off|false|no|disabled) return 0 ;;
\t\t1|on|true|yes|enabled|'') ;;
\t\t*) return 1 ;;
\tesac
''')
for f in ('adguardhome.init','adguardhome.defaults'):
    subprocess.run(['sh','-n',str(root/f)],check=True)
# Test the real patched init, not a detached reimplementation. The mocked
# network.sh stands in for OpenWrt only, and no real service is started.
with tempfile.TemporaryDirectory() as t:
    t=Path(t); test_init=t/'init'; network=t/'network.sh'
    network.write_text('network_get_ipaddr() { [ "$MODE" != no_lan ] || return 1; eval "$1=192.0.2.186"; }\n')
    test_init.write_text((root/'adguardhome.init').read_text().replace('/lib/functions/network.sh',str(network)))
    retained=t/'retained.yaml'; retained.write_text('http:\n  address: 192.0.2.99:9000\n')
    harness=r'''
MODE=$2; . "$1"
config_load() { :; }
uci_validate_section() {
    case "$MODE" in 0) enabled=0;; invalid) return 1;; *) enabled=1;; esac
    config_file=$3; work_dir=/scratch/mock-work
    user=adguardhome group=adguardhome; verbose=0 gc=0 maxprocs=0 memlimit=0
}
mkdir() { :; }; chown() { :; }; logger() { :; }
procd_open_instance() { echo OPEN_INSTANCE; }
procd_set_param() { printf '%s\n' "$*"; }
procd_append_param() { printf '%s\n' "$*"; }
procd_add_jail() { :; }; procd_add_jail_mount() { :; }; procd_add_jail_mount_rw() { :; }
config_list_foreach() { :; }; procd_close_instance() { echo CLOSE_INSTANCE; }
start_service
'''
    # uci_validate_section's positional $3 is section name, use a separate env var
    harness=harness.replace('config_file=$3;', 'config_file=$CFG;').replace('MODE=$2; . "$1"','MODE=$2; CFG=$3; . "$1"')
    for mode in ('0','invalid','fresh','retained','no_lan'):
        cfg=retained if mode=='retained' else t/'absent.yaml'
        p=subprocess.run(['sh','-c',harness,'agh',str(test_init),mode,str(cfg)],text=True,capture_output=True)
        if mode in ('fresh','retained'):
            assert p.returncode==0 and 'OPEN_INSTANCE' in p.stdout and 'CLOSE_INSTANCE' in p.stdout,(mode,p)
            assert ('--web-addr 192.0.2.186:8080' in p.stdout)==(mode=='fresh'),(mode,p)
            assert 'respawn 3600 10 3' in p.stdout,(mode,p)
        else: assert p.returncode!=0 and 'OPEN_INSTANCE' not in p.stdout,(mode,p)
        print('PASS actual AGH init fixture:',mode)
print('PASS AGH default-on; explicit off preserved; LAN-only 8080 setup wizard; retained YAML unchanged')
