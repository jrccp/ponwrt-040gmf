#!/bin/bash
# Run only on disposable known clean native-root extracted from previous signed firmware/APK.
set -euo pipefail
root=$(realpath "${1:?isolated root required}")
[[ $(uname -m) == aarch64 && -x "$root/bin/busybox" && -x "$root/usr/bin/oafd" && -x "$root/sbin/ubusd" ]]
[[ "$root" != / && -f "$root/etc/config/appfilter" ]]
# The extracted fixture may sit beneath a runner-owned private directory.
# A mapped root does not have DAC_OVERRIDE over host-owned ancestors.
# Only copy the already curated fixture into a private root-owned temporary directory;
# never loosen runner permissions, expose devices or share the host network.
[[ $(id -u) == 0 ]] || { echo 'OAF native gate needs sudo for a private mapped-root fixture' >&2; exit 1; }
scratch=$(mktemp -d /tmp/jrccp-oaf-rpc.XXXXXXXX)
trap 'rm -rf -- "$scratch"' EXIT
cp -a -- "$root" "$scratch/root"
root="$scratch/root"
chown -hR 0:0 "$root"
mkdir -p "$root/var/run/ubus" "$root/tmp/log"
chmod u+rwx "$root" "$root/tmp" "$root/var" "$root/var/run" "$root/var/run/ubus"
# No access to real device or host network; user/mount/network/PID namespaces mandatory.
unshare -Urnmpf --kill-child -- bash -euo pipefail -s -- "$root" <<'INNER'
root=$1
q(){ chroot "$root" "$@"; }
rpc(){ q /bin/ubus -s /var/run/ubus/ubus.sock "$@"; }
cleanup(){ kill ${daemon:-} ${ubusd:-} ${logpid:-} 2>/dev/null || true; wait ${daemon:-} ${ubusd:-} ${logpid:-} 2>/dev/null || true; }
trap 'rc=$?; cleanup; if (( rc != 0 )); then for log in "$root/tmp/ubusd.log" "$root/tmp/oafd.log" "$root/tmp/syslog.log"; do if [[ -f "$log" ]]; then printf "\n--- %s ---\n" "$log" >&2; tail -n 80 "$log" >&2; fi; done; fi; exit "$rc"' EXIT
[[ -w "$root/tmp" && -x "$root" ]] || { echo 'Private fixture inaccessible from mapped root' >&2; exit 1; }
# Verify target libc identity before attempting actual peer-credential handshakes.
q /bin/busybox id -un | grep -qx root
q /bin/busybox id -gn | grep -qx root
[[ ! -e "$root/sys" && ! -e "$root/proc/sys/oaf" && ! -e "$root/lib/modules" ]]
# Actual private syslog sink for ubusd identity errors; no host syslog or devices.
python3 -u - "$root/dev/log" >"$root/tmp/syslog.log" 2>&1 <<'LOGGER' &
import socket,sys,os
s=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
s.bind(sys.argv[1]);os.chmod(sys.argv[1],0o666)
while True: print(s.recv(65536).decode("utf-8","replace"),flush=True)
LOGGER
logpid=$!
for i in {1..30}; do [[ -S "$root/dev/log" ]] && break; sleep .2; done
[[ -S "$root/dev/log" ]]
chroot "$root" /sbin/ubusd -s /var/run/ubus/ubus.sock >"$root/tmp/ubusd.log" 2>&1 & ubusd=$!
for i in {1..30}; do [[ -S "$root/var/run/ubus/ubus.sock" ]] && break; kill -0 "$ubusd"; sleep .2; done
[[ -S "$root/var/run/ubus/ubus.sock" ]]
for i in {1..30}; do if rpc list >/dev/null 2>&1; then break; fi; kill -0 "$ubusd"; sleep .2; done
rpc list >/dev/null
printf 'PASS true ARM64 native ubusd peer identity and socket handshake\n'
start(){ chroot "$root" /usr/bin/oafd >"$root/tmp/oafd.log" 2>&1 & daemon=$!; for i in {1..50}; do if rpc list | grep -qx appfilter; then return; fi; kill -0 "$daemon"; sleep .2; done; return 1; }
get(){ rpc call appfilter get_app_filter_adv; }
check(){ python3 -c 'import json,sys; d=json.load(sys.stdin)["data"]; assert d["disable_hnat"]==0 and d["auto_load_engine"]==int(sys.argv[1]) and d["lan_ifname"]==sys.argv[2],d' "$1" "$2"; }
firewall_before=$(sha256sum "$root/etc/config/firewall" | cut -d" " -f1)
start
rpc -v list appfilter
get | check 0 br-lan
rpc call appfilter set_app_filter_base '{"enable":1,"work_mode":0,"record_enable":0,"disable_quic":0,"app_filter_mode":0}'
rpc call appfilter get_app_filter_base | python3 -c 'import json,sys; d=json.load(sys.stdin)["data"]; assert d["enable"]==1 and d["record_enable"]==0'
rpc call appfilter set_app_filter_base '{"enable":0,"work_mode":0,"record_enable":0,"disable_quic":0,"app_filter_mode":0}'
rpc call appfilter get_app_filter_base | python3 -c 'import json,sys; d=json.load(sys.stdin)["data"]; assert d["enable"]==0 and d["record_enable"]==0'
rpc call appfilter set_app_filter_adv '{"lan_ifname":"br-test","disable_hnat":0,"auto_load_engine":1}'
get | check 1 br-test
rpc call appfilter class_list | python3 -c 'import json,sys; d=json.load(sys.stdin)["class_list"]; assert isinstance(d,list) and len(d)==8 and sum(len(x["app_list"]) for x in d)>=215,d'
# Revert autoload before restart: test persistence without inserting a module.
rpc call appfilter set_app_filter_adv '{"lan_ifname":"br-lab","disable_hnat":0,"auto_load_engine":0}'
get | check 0 br-lab
kill "$daemon"; wait "$daemon" || true; unset daemon
start
get | check 0 br-lab
q /sbin/uci -q get appfilter.global.enable | grep -qx 0
q /sbin/uci -q get appfilter.global.record_enable | grep -qx 0
[[ $(sha256sum "$root/etc/config/firewall" | cut -d" " -f1) == "$firewall_before" ]]
printf 'PASS real OAF daemon + ubus save/readback/restart + filtering/record disabled\n'
INNER
