#!/usr/bin/env python3
"""Narrow OpenONU AGH defaults adaptation from the pinned OpenWrt package."""
from pathlib import Path
import subprocess, sys
root=Path(sys.argv[1])/'package/wood/adguardhome/files'
def replace(path, old, new):
    p=root/path
    data=p.read_text()
    assert data.count(old)==1, (path,old)
    p.write_text(data.replace(old,new,1))
# The native OpenWrt recipe does not have ImmortalWrt's explicit opt-in.
# Match the latter's enabled semantics, preserve the native procd/jail implementation.
replace('adguardhome.conf',"config adguardhome 'config'\n",
        "config adguardhome 'config'\n\toption enabled '0'\n")
replace('adguardhome.init','\tlocal gc maxprocs memlimit\n','\tlocal enabled gc maxprocs memlimit\n')
replace('adguardhome.init',"\t\t'config:string' \\\n","\t\t'enabled:bool:0' \\\n\t\t'config:string' \\\n")
replace('adguardhome.init',"\t\t'work_dir:string:/var/lib/adguardhome'\n",
        "\t\t'work_dir:string:/var/lib/adguardhome' || return 1\n\n\t[ \"$enabled\" = 1 ] || return 1\n")
# Migration must preserve files but not auto-start a disabled service.
replace('adguardhome.defaults','start_service() {\n',
        "start_service() {\n\tcase \"$(uci -q get adguardhome.config.enabled)\" in\n\t\t1|on|true|yes|enabled) ;;\n\t\t*) return 0 ;;\n\tesac\n")
for f in ('adguardhome.init','adguardhome.defaults'):
    subprocess.run(['sh','-n',str(root/f)],check=True)
# Exercise the actual patched start_service; stub OpenWrt-only process APIs and
# filesystem calls, with validation outcomes normalized as uci_validate_section.
harness=r'''
mode=$2
. "$1"
config_load() { :; }
uci_validate_section() {
    case "$mode" in
        0|absent) enabled=0 ;;
        invalid) return 1 ;;
        1) enabled=1 ;;
        *) exit 99 ;;
    esac
    config_file=/scratch/mock/adguardhome.yaml
    work_dir=/scratch/mock-work
    user=adguardhome group=adguardhome
    verbose=0 gc=0 maxprocs=0 memlimit=0
}
mkdir() { :; }
chown() { :; }
procd_open_instance() { echo OPEN_INSTANCE; }
procd_set_param() { :; }
procd_append_param() { :; }
procd_add_jail() { :; }
procd_add_jail_mount() { :; }
procd_add_jail_mount_rw() { :; }
config_list_foreach() { :; }
procd_close_instance() { echo CLOSE_INSTANCE; }
start_service
'''
for mode in ('0','absent','invalid','1'):
    p=subprocess.run(['sh','-c',harness,'agh',str(root/'adguardhome.init'),mode],
                     text=True,capture_output=True)
    if mode=='1':
        assert p.returncode==0 and p.stdout.splitlines()==['OPEN_INSTANCE','CLOSE_INSTANCE'], (mode,p)
    else:
        assert p.returncode==1 and not p.stdout,(mode,p)
    print('PASS AGH actual init mock:',mode)
print('PASS AGH pinned native UCI default-off adaptation and migration guard')
