#!/usr/bin/env bash
# Actual ARM64 procd/ujail integration on a private overlay + net/PID/mount NS.
# Run on a runner with sudo, overlayfs, iproute2, curl, and ARM64 execution
# (aarch64 host or qemu-aarch64 binfmt fix-binary). Never run on the router.
# Usage: test-openonu-agh-native.sh extracted-rootfs [staged-adguardhome-files]
# Optional staged files let this test exercise the new init/migration against
# the previously signed rootfs before a new firmware build.
set -Eeuo pipefail
self="$(realpath "$0")"
if [[ "${1:-}" != --inside ]]; then
    [[ $# == 1 || $# == 2 ]] || { echo "usage: $0 extracted-rootfs [staged-adguardhome-files]" >&2; exit 2; }
    lower="$(realpath "$1")"; new="${2:+$(realpath "$2")}"
    for p in usr/bin/AdGuardHome sbin/procd sbin/ubusd sbin/ujail etc/init.d/adguardhome etc/capabilities/adguardhome.json; do
        [[ -f "$lower/$p" ]] || { echo "invalid extracted rootfs: missing $p" >&2; exit 2; }
    done
    [[ "$lower" != / && "$lower" != /rom && "$lower" != /overlay ]] || exit 2
    command -v sudo >/dev/null && sudo -n true || { echo 'INCOMPLETE: native namespace test requires passwordless runner sudo' >&2; exit 77; }
    if [[ "$(uname -m)" != aarch64 ]]; then
        [[ -r /proc/sys/fs/binfmt_misc/qemu-aarch64 ]] &&
        grep -qE '^flags:.*F' /proc/sys/fs/binfmt_misc/qemu-aarch64 ||
        { echo 'INCOMPLETE: ARM64 binfmt fix-binary not registered; native ujail cannot be tested here' >&2; exit 77; }
    fi
    exec sudo -n timeout 360 unshare --mount --net --pid --fork --mount-proc bash "$self" --inside "$lower" "$new"
fi
shift; lower="$1"; new="${2:-}"
[[ -n "$lower" && "$lower" != / && "$lower" != /rom && "$lower" != /overlay && -f "$lower/usr/bin/AdGuardHome" ]] || exit 2
# PID1 in the new namespace is this shell. Outer unshare and timeout guarantee
# that cleanup cannot signal host services.
[[ "$$" -eq 1 ]] || { echo 'Refuse outside private PID namespace' >&2; exit 2; }
mount --make-rprivate /
tmp="$(mktemp -d)"; r="$tmp/root"
mkdir "$r" "$tmp/upper" "$tmp/work"
pids=()
cleanup() {
    local rc=$?
    set +e
    if ((rc!=0)); then
        echo "AGH native test failed rc=$rc; private fixture diagnostics" >&2
        tail -n 100 "$tmp/procd.log" "$tmp/ubusd.log" "$tmp/syslog.log" >&2 || true
        chroot "$r" /bin/ubus call service list '{"name":"adguardhome","verbose":true}' >&2 || true
    fi
    [[ -x "$r/etc/init.d/adguardhome" ]] && chroot "$r" /etc/init.d/adguardhome stop >/dev/null 2>&1
    for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null; done
    for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null; done
    if umount -R "$r" 2>/dev/null; then rm -rf -- "$tmp"; else echo "test namespace cleanup retained $tmp until unshare exits" >&2; fi
}
trap cleanup EXIT
mount -t overlay overlay -o "lowerdir=$lower,upperdir=$tmp/upper,workdir=$tmp/work" "$r"
mount -t proc proc "$r/proc"
mount -t tmpfs tmpfs "$r/tmp"
mount -t tmpfs tmpfs "$r/dev"
mknod -m 666 "$r/dev/null" c 1 3; mknod -m 666 "$r/dev/zero" c 1 5
mknod -m 666 "$r/dev/random" c 1 8; mknod -m 666 "$r/dev/urandom" c 1 9
ln -s /proc/self/fd "$r/dev/fd"
if [[ -n "$new" ]]; then
    install -m755 "$new/adguardhome.init" "$r/etc/init.d/adguardhome"
    install -m755 "$new/jrccp-adguardhome-autostart.defaults" "$r/etc/uci-defaults/zz-jrccp-adguardhome-autostart-r2"
    install -m755 "$new/jrccp-agh-web-status" "$r/usr/libexec/jrccp-agh-web-status"
fi
# Actual namespace contains only the synthetic management address. Mock
# netifd readiness exclusively; procd, ubus, ujail, AGH, rc.common are real
# target binaries/scripts from the supplied extracted FIT.
ip link set lo up
ip addr add 192.0.2.186/32 dev lo
cat > "$r/lib/functions/network.sh" <<'EOF'
network_get_ipaddr() { [ -f /tmp/jrccp-lan-ready ] || return 1; eval "$1=192.0.2.186"; }
EOF
chroot "$r" /bin/mkdir -p /var/run/ubus /var/lock /tmp/.uci /tmp/lock
# Use a private local syslog sink and keep TCP/UDP 53 occupied to prove AGH
# does not steal the existing DNS service during setup. No external uplink.
python3 -u - "$r/dev/log" "$tmp/sink-ready" >"$tmp/syslog.log" 2>&1 <<'PY' &
import os,socket,sys,time
s=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);s.bind(sys.argv[1]);os.chmod(sys.argv[1],0o666)
t=socket.socket(socket.AF_INET,socket.SOCK_STREAM);t.bind(('127.0.0.1',53));t.listen()
u=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);u.bind(('127.0.0.1',53))
open(sys.argv[2],'w').close()
while True: print(s.recv(65536).decode("utf-8","replace"),flush=True)
PY
pids+=("$!")
for _ in {1..30};do [[ -f "$tmp/sink-ready" ]] && break;sleep .2;done
[[ -f "$tmp/sink-ready" ]]
chroot "$r" /sbin/ubusd -s /var/run/ubus/ubus.sock >"$tmp/ubusd.log" 2>&1 & pids+=("$!")
for _ in {1..30};do [[ -S "$r/tmp/run/ubus/ubus.sock" ]] && break;sleep .2;done
[[ -S "$r/tmp/run/ubus/ubus.sock" ]]
chroot "$r" /sbin/procd -S -d 3 -s /var/run/ubus/ubus.sock >"$tmp/procd.log" 2>&1 & pids+=("$!")
procd_pid="${pids[-1]}"
ubus() { chroot "$r" /bin/ubus "$@"; }
for _ in {1..30};do ubus -v list service >/dev/null 2>&1 && break;sleep .2;done
ubus -v list service >/dev/null
svc() { chroot "$r" /etc/init.d/adguardhome "$@"; }
migrate() { chroot "$r" /bin/sh /etc/uci-defaults/zz-jrccp-adguardhome-autostart-r2; }
uci() { chroot "$r" /sbin/uci "$@"; }
# procd's trigger_event() is reached by service.event, not ubus broadcast.
# Send only the synthetic netifd interface-up service event; no direct start.
emit_lan_up() {
    ubus call service event '{"type":"interface.lan.up","data":{"interface":"lan"}}'
}
wait_http() {
    local i
    for i in {1..60}; do curl --noproxy '*' -fsSL --max-time 2 http://192.0.2.186:8080/ >/dev/null 2>&1 && return 0;sleep .5;done
    cat "$tmp/procd.log" >&2;return 1
}
# Real overlay produces whiteout for a previously present ROM link.
[[ -L "$r/etc/rc.d/S19adguardhome" && -L "$r/etc/rc.d/K89adguardhome" ]]
uci set adguardhome.config.enabled=0;uci commit adguardhome
rm "$r/etc/rc.d/S19adguardhome" "$r/etc/rc.d/K89adguardhome"
migrate; [[ ! -e "$r/etc/rc.d/S19adguardhome" && ! -e "$r/etc/rc.d/K89adguardhome" ]]
uci set adguardhome.config.enabled=1;uci commit adguardhome
[[ ! -e "$r/etc/adguardhome/adguardhome.yaml" ]]
migrate; svc enabled
[[ "$(readlink "$r/etc/rc.d/S19adguardhome")" == ../init.d/adguardhome ]]
[[ "$(readlink "$r/etc/rc.d/K89adguardhome")" == ../init.d/adguardhome ]]
if svc running;then echo 'AGH started without LAN readiness' >&2;exit 1;fi
ubus call service list '{"name":"adguardhome","verbose":true}' >"$tmp/deferred.json"
grep -q 'interface' "$tmp/deferred.json"
touch "$r/tmp/jrccp-lan-ready"
emit_lan_up
wait_http
svc running
# Confirm real kernel credentials and separate jail mount namespace on the
# actual process (QEMU guest argv, not target binary path in host /proc/exe).
ubus call service list '{"name":"adguardhome","verbose":true}' >"$tmp/running.json"
python3 - "$tmp/running.json" "$procd_pid" <<'PY'
import glob,json,os,sys
svc=json.load(open(sys.argv[1]))['adguardhome']['instances']['adguardhome']
assert svc['running'] is True and isinstance(svc['pid'],int),svc
pp=int(sys.argv[2]);found=[]
for p in glob.glob('/proc/[0-9]*'):
    try:
        argv=open(p+'/cmdline','rb').read().split(b'\0')
        if b'/usr/bin/AdGuardHome' not in argv: continue
        st=dict(line.split(':',1) for line in open(p+'/status') if ':' in line)
        if int(st['Uid'].split()[1])!=853: continue
        assert int(st['NoNewPrivs'])==1
        for k in ('CapInh','CapPrm','CapEff','CapBnd','CapAmb'): assert int(st[k],16)==0x2400,(k,st[k])
        assert os.readlink(p+'/ns/mnt')!=os.readlink('/proc/'+str(pp)+'/ns/mnt'),'ujail mount namespace not isolated'
        found.append(p)
    except FileNotFoundError: continue
assert found,'actual AGH child with UID853, caps0x2400 and ujail mount namespace not found'
print('PASS real native procd instance + UID853/caps0x2400/NoNewPrivs/ujail mount namespace')
PY
# First-run wizard uses only 8080, must leave existing 53 reserved.
if ss -H -lntup | grep -E ':(53)[[:space:]]' | grep -q AdGuardHome; then
    echo 'AGH unexpectedly claimed port53' >&2; exit 1
fi
[[ ! -e "$r/etc/adguardhome/adguardhome.yaml" ]]
# Official v1.0.3 install schema; use entirely synthetic user/config, no
# production credentials. DNS deliberately 5353, never port53.
curl --noproxy '*' -fsS --max-time 40 -H 'Content-Type: application/json' -d '{"language":"en","username":"fixture-user","password":"FixtureOnly-AGH-20261226","web":{"ip":"192.0.2.186","port":8080},"dns":{"ip":"127.0.0.1","port":5353}}' http://192.0.2.186:8080/control/install/configure >/dev/null
[[ -s "$r/etc/adguardhome/adguardhome.yaml" ]]
ss -H -lnt | grep -q ':5353 '
ss -H -lnu | grep -q ':5353 '
# Use the official v1.0.3 rewrite API, only inside this disposable namespace.
# This avoids relying on public DNS or changing an actual retained YAML file.
agh_api() {
    curl --noproxy '*' -fsS --max-time 10 -u 'fixture-user:FixtureOnly-AGH-20261226' "$@"
}
agh_api -X PUT -H 'Content-Type: application/json' -d '{"enabled":true}' http://192.0.2.186:8080/control/rewrite/settings/update >/dev/null
agh_api -H 'Content-Type: application/json' -d '{"domain":"jrccp-fixture.test","answer":"192.0.2.222","enabled":true}' http://192.0.2.186:8080/control/rewrite/add >/dev/null
agh_api http://192.0.2.186:8080/control/rewrite/list | python3 -c 'import json,sys; assert any(r["domain"]=="jrccp-fixture.test" and r["answer"]=="192.0.2.222" and r.get("enabled",True) for r in json.load(sys.stdin))'
assert_dns() {
    python3 - "$1" <<'PY'
import socket,struct,sys,time
def read_name(b,i):
    while True:
        n=b[i]; i+=1
        if n==0:return i
        if n&0xc0==0xc0:
            assert i<len(b)
            return i+1
        assert n<=63
        i+=n
def validate(b,query,ident):
    xid,flags,qd,an,ns,ar=struct.unpack_from("!6H",b)
    assert xid==ident and flags&0x8000 and flags&0x0200==0 and flags&15==0
    assert qd==1 and an>=1
    i=read_name(b,12)+4
    assert b[12:i]==query[12:]
    found=False
    for _ in range(an):
        i=read_name(b,i)
        typ,cls,ttl,n=struct.unpack_from("!HHIH",b,i);i+=10
        assert i+n<=len(b)
        if typ==1 and cls==1 and b[i:i+n]==socket.inet_aton("192.0.2.222"):
            found=True
        i+=n
    assert found,"expected fixture A response"
def recv_exact(s,n):
    data=b""
    while len(data)<n:
        part=s.recv(n-len(data))
        if not part: raise OSError("DNS TCP EOF")
        data+=part
    return data
for tcp in (False,True):
    ident=0x7240+int(tcp)
    q=struct.pack("!6H",ident,0x0100,1,0,0,0)+b"\x0djrccp-fixture\x04test\0"+struct.pack("!2H",1,1)
    for attempt in range(20):
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM) as s:
                s.settimeout(1.0);s.connect(("127.0.0.1",5353))
                if tcp:
                    s.sendall(struct.pack("!H",len(q))+q)
                    b=recv_exact(s,struct.unpack("!H",recv_exact(s,2))[0])
                else:
                    s.send(q);b=s.recv(4096)
                validate(b,q,ident)
                break
        except (OSError, AssertionError, IndexError,struct.error):
            if attempt==19:raise
            time.sleep(.3)
    print("PASS",sys.argv[1],"actual",("TCP" if tcp else "UDP"),"DNS5353 expected local rewrite")
PY
}
assert_dns wizard-configured
# Restore the real whiteout condition on an already configured instance;
# simulate S10 before LAN readiness. Do not manually start AGH.
svc stop
rm "$r/etc/rc.d/S19adguardhome" "$r/etc/rc.d/K89adguardhome" "$r/tmp/jrccp-lan-ready"
sha256sum "$r/etc/adguardhome/adguardhome.yaml" > "$tmp/retained-before.sha"
migrate; sha256sum -c "$tmp/retained-before.sha"; svc enabled
if svc running;then echo 'retained AGH started before interface-up' >&2;exit 1;fi
touch "$r/tmp/jrccp-lan-ready"
emit_lan_up
wait_http; svc running; assert_dns retained-same-boot
grep -q 'fixture-user' "$r/etc/adguardhome/adguardhome.yaml"
# Subsequent native boot handler, with links already present. No manual start.
svc stop
rm "$r/tmp/jrccp-lan-ready"
sha256sum "$r/etc/adguardhome/adguardhome.yaml" > "$tmp/before.sha"
migrate; sha256sum -c "$tmp/before.sha"
svc boot
if svc running;then echo 'AGH started before interface-up on next boot' >&2;exit 1;fi
touch "$r/tmp/jrccp-lan-ready"
emit_lan_up
wait_http; svc running; assert_dns retained-next-boot
grep -q '5353' "$r/etc/adguardhome/adguardhome.yaml"
grep -q 'fixture-user' "$r/etc/adguardhome/adguardhome.yaml"
if ss -H -lntup | grep -E ':(53)[[:space:]]' | grep -q AdGuardHome; then
    echo 'AGH unexpectedly claimed port53' >&2; exit 1
fi
# Explicitly disabled retained service must not be revived by migration or
# residual interface trigger. No actual system files or network are used.
svc stop
uci set adguardhome.config.enabled=0;uci commit adguardhome
rm "$r/etc/rc.d/S19adguardhome" "$r/etc/rc.d/K89adguardhome"
migrate
[[ ! -e "$r/etc/rc.d/S19adguardhome" && ! -e "$r/etc/rc.d/K89adguardhome" ]]
emit_lan_up
sleep 6
if svc running;then echo 'disabled retained AGH revived' >&2;exit 1;fi
if ss -H -lnt | grep -Eq ':(8080|5353) ' || ss -H -lnu | grep -Eq ':5353 '; then
    echo 'disabled retained AGH kept listeners' >&2; exit 1
fi
printf '%s\n' 'PASS real native procd/ujail, whiteout same/next boot, fresh 8080, retained synthetic account/YAML, actual TCP+UDP DNS5353, explicit-disabled negative; physical device remains separate'

