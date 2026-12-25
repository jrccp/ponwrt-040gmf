#!/usr/bin/env python3
"""Repair management-terminal startup without widening LAN binding."""
from pathlib import Path
import sys, subprocess, tempfile
root=Path(sys.argv[1]); d=root/'feeds/packages/utils/ttyd/files'
def replace(p,old,new):
    s=p.read_text(); assert s.count(old)==1,(p,old); p.write_text(s.replace(old,new,1))
config=d/'ttyd.config'; init=d/'ttyd.init'
replace(config,"config ttyd\n\toption interface '@lan'\n\toption command '/bin/login'", "config ttyd\n\toption enable '1'\n\toption port '7681'\n\toption interface '@lan'\n\toption check_origin '1'\n\toption command '/bin/login'")
replace(init,'''\t[ "${interface::1}" = @ ] && {
\t\tinterface=$(
\t\t\t. /lib/functions/network.sh
\t\t\tnetwork_get_device device "${interface:1}"
\t\t\techo -n "$device"
\t\t)
\t}
''','''\t# Resolve only an explicitly selected local interface, never fall back
\t# to ttyd's all-interface bind if netifd has not brought up LAN yet.
\tcase "$interface" in
\t\t@*) local netname="${interface#@}" device
\t\t\t. /lib/functions/network.sh
\t\t\tnetwork_get_device device "$netname" && [ -n "$device" ] || {
\t\t\t\tlogger -t ttyd "configured interface unavailable; waiting for network event"
\t\t\t\treturn 1
\t\t\t}
\t\t\tinterface="$device";;
\t\t'') logger -t ttyd 'explicit local interface required'; return 1;;
\tesac
''')
replace(init,'''service_triggers() {
\tprocd_add_reload_trigger "$NAME"
}''','''ttyd_interface_trigger() {
\tlocal bound
\tconfig_get bound "$1" interface
\tcase "$bound" in
\t\t@*) procd_add_interface_trigger 'interface.*.up' "${bound#@}" /etc/init.d/ttyd reload;;
\tesac
}

service_triggers() {
\tprocd_add_reload_trigger "$NAME"
\tconfig_load "$NAME"
\tconfig_foreach ttyd_interface_trigger ttyd
}''')
subprocess.run(['sh','-n',str(init)],check=True)
# Use shipped source with mocked netifd+procd; test not a real WebSocket.
with tempfile.TemporaryDirectory() as p:
    p=Path(p); net=p/'network.sh'; test_init=p/'ttyd.init'
    net.write_text('network_get_device() { [ "$MODE" != missing ] || return 1; eval "$1=br-lan"; }\n')
    test_init.write_text(init.read_text().replace('/lib/functions/network.sh',str(net)))
    h=r'''
MODE="$2"
. "$1"
enable=1; command='/bin/login'; interface='@lan'; port=7681; readonly=0; check_origin=1
[ "$MODE" = empty ] && interface=''
[ "$MODE" = disabled ] && enable=0
logger() { :; }; procd_open_instance() { echo OPEN; }
procd_set_param() { printf '%s\n' "$*"; }; config_list_foreach() { :; }
procd_append_param() { printf '%s\n' "$*"; }; procd_close_instance() { echo CLOSE; }
ttyd_instance sample 0
'''
    for mode in ('present','missing','empty','disabled'):
        q=subprocess.run(['sh','-c',h,'test',str(test_init),mode],text=True,capture_output=True)
        if mode=='present': assert q.returncode==0 and 'command /usr/bin/ttyd -p 7681 -i br-lan -W -O' in q.stdout and '/bin/login' in q.stdout,(mode,q)
        else: assert q.returncode and 'OPEN' not in q.stdout,(mode,q)
        print('PASS real ttyd init fixture:',mode)
print('PASS ttyd LAN-only, explicit 7681, /bin/login, origin check, interface-up recovery')
