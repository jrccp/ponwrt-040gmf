#!/usr/bin/env bash
# Actual target rpcd + ubusd + ubus in one isolated network/PID/mount namespace.
# No production router, no data outside scratch root; qemu is the actual ARM64 payload.
set -Eeuo pipefail
if [ "$1" != --isolated ]; then
    root="$(realpath "$1")"
    test -x /usr/bin/qemu-aarch64-static
    exec sudo -n timeout -k 5 180 unshare --mount --net --pid --fork --mount-proc bash "$0" --isolated "$root"
fi
root="$2"
# Native PonWrt source installs exact executable paths; assert actual FIT payloads.
for f in /sbin/ubusd /sbin/rpcd /bin/ubus /bin/busybox; do test -x "$root$f"; done
mount --make-rprivate /
t="$(mktemp -d /tmp/vantage-rpcd.XXXXXX)"
fixture="$t/root"
mkdir "$fixture"
cp -a "$root"/. "$fixture"/
rpcpid= buspid=
cleanup() {
    if [ -n "$rpcpid" ]; then kill "$rpcpid" 2>/dev/null || true; wait "$rpcpid" 2>/dev/null || true; fi
    if [ -n "$buspid" ]; then kill "$buspid" 2>/dev/null || true; wait "$buspid" 2>/dev/null || true; fi
    umount "$fixture/proc" "$fixture/dev" 2>/dev/null || true
    rm -rf "$t"
}
trap cleanup EXIT
test -d "$fixture/proc" && test ! -L "$fixture/proc"
test -d "$fixture/dev" && test ! -L "$fixture/dev"
mount -t proc proc "$fixture/proc"
mount -t tmpfs -o mode=0755 tmpfs "$fixture/dev"
mknod -m 666 "$fixture/dev/null" c 1 3
mknod -m 666 "$fixture/dev/zero" c 1 5
mknod -m 666 "$fixture/dev/random" c 1 8
mknod -m 666 "$fixture/dev/urandom" c 1 9
install -m 0755 /usr/bin/qemu-aarch64-static "$fixture/qemu-aarch64-static"
guest() { chroot "$fixture" /qemu-aarch64-static "$@"; }
guest /bin/busybox mkdir -p /var/run/ubus
socket=/var/run/ubus/ubus.sock
call() { guest /bin/ubus -s "$socket" call luci.vantage wireless '{}'; }
sockets() {
    local pid="$1" f n=0
    test -d "/proc/$pid/fd"
    for f in "/proc/$pid/fd/"*; do
        case "$(readlink "$f" 2>/dev/null || true)" in socket:*) n=$((n + 1));; esac
    done
    printf '%s\n' "$n"
}
start() {
    chroot "$fixture" /qemu-aarch64-static /sbin/ubusd -s "$socket" >"$t/ubusd.log" 2>&1 & buspid=$!
    for i in $(seq 1 50); do guest /bin/ubus -s "$socket" list >/dev/null 2>&1 && break; sleep .1; done
    kill -0 "$buspid"
    chroot "$fixture" /qemu-aarch64-static /sbin/rpcd -s "$socket" -t 4 >"$t/rpcd.log" 2>&1 & rpcpid=$!
    for i in $(seq 1 80); do guest /bin/ubus -s "$socket" list luci.vantage 2>/dev/null | grep -qx luci.vantage && break; sleep .1; done
    guest /bin/ubus -s "$socket" list luci.vantage | grep -qx luci.vantage || { cat "$t/rpcd.log"; exit 1; }
    for i in $(seq 1 5); do call >/dev/null; done
    sleep .3
    kill -0 "$rpcpid" "$buspid"
}
stop() {
    kill "$rpcpid" "$buspid" 2>/dev/null || true
    wait "$rpcpid" 2>/dev/null || true
    wait "$buspid" 2>/dev/null || true
    rpcpid= buspid=
    guest /bin/busybox rm -f "$socket"
}
plugin="$fixture/usr/share/rpcd/ucode/luci.vantage"
cp "$plugin" "$t/fixed"
sha256sum "$plugin"
python3 - "$plugin" <<'PY'
import hashlib, pathlib, sys
p=pathlib.Path(sys.argv[1]);s=p.read_text()
old=	"\t\t\tlet reply = connect()?.call('network.wireless', 'status');\n"
new=	"\t\t\t// rpcd keeps this VM alive across dashboard polls.\n\t\t\tconst conn = connect();\n\t\t\tlet reply = conn?.call('network.wireless', 'status');\n\t\t\tconn?.disconnect();\n\n"
assert hashlib.sha256(s.encode()).hexdigest()=='21630b1d9b08338bf7e8d6d654ee322941e87af4d610628f9ffad4661be6fd6e'
assert s.count(new)==1
s=s.replace(new,old,1)
assert hashlib.sha256(s.encode()).hexdigest()=='075f861a579bd1511852b210e788f44aafc5b78cfc5e55b4eb5194677b4c7a52'
p.write_text(s)
PY
# Negative actual rpcd keeps a single VM alive while clients issue calls.
start
r0="$(sockets "$rpcpid")"; b0="$(sockets "$buspid")"
for i in $(seq 1 20); do call >/dev/null; done
sleep .3
r1="$(sockets "$rpcpid")"; b1="$(sockets "$buspid")"
printf 'OLD actual persistent rpcd sockets %s->%s; ubusd %s->%s\n' "$r0" "$r1" "$b0" "$b1"
# GC can reclaim sockets asynchronously, but at this small poll count growth
# is expected, as observed on device; the authoritative stub catches every call.
test "$r1" -gt "$r0" && test "$b1" -gt "$b0"
stop
cp "$t/fixed" "$plugin"
printf '%s  %s\n' 21630b1d9b08338bf7e8d6d654ee322941e87af4d610628f9ffad4661be6fd6e "$plugin" | sha256sum -c
start
r0="$(sockets "$rpcpid")"; b0="$(sockets "$buspid")"
for batch in 1 2 3 4; do
    for i in $(seq 1 64); do call >/dev/null; done
    sleep .3
    r1="$(sockets "$rpcpid")"; b1="$(sockets "$buspid")"
    printf 'FIXED batch %s actual persistent rpcd sockets %s->%s; ubusd %s->%s\n' "$batch" "$r0" "$r1" "$b0" "$b1"
    test "$r1" = "$r0" && test "$b1" = "$b0"
done
stop
echo 'PASS actual ARM64 persistent rpcd/ubusd wireless RPC: 256 calls, no socket growth; old negative grew'
