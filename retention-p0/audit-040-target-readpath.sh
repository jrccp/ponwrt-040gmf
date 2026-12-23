#!/bin/bash
set -Eeuo pipefail
root="$(realpath "$1")"; repo="$(realpath "$2")"; qemu="$(command -v qemu-aarch64)"
test -L "$root/bin/stat"
case "$(readlink "$root/bin/stat")" in busybox|/bin/busybox|../bin/busybox) ;; *) exit 1;; esac
test -x "$root/bin/busybox"
readelf -h "$root/bin/busybox" | grep -F 'AArch64'
sha256sum "$root/bin/busybox"
printf 'Actual target BusyBox bytes: '; wc -c < "$root/bin/busybox"
temp="$(mktemp -d)"; trap 'rm -rf -- "$temp"' EXIT
touch "$temp/device-identity-fixture"
ln -s device-identity-fixture "$temp/follow"
# Invoke target executable in target loader; compare expected host inode only as oracle.
a="$("$qemu" -L "$root" "$root/bin/busybox" stat -Lc '%i' "$temp/device-identity-fixture")"
b="$("$qemu" -L "$root" "$root/bin/busybox" stat -Lc '%i' "$temp/follow")"
test "$a" = "$b"; test "$a" = "$(stat -Lc '%i' "$temp/device-identity-fixture")"
if "$qemu" -L "$root" "$root/bin/busybox" stat -Lc '%i' "$temp/no-device"; then exit 1; fi
echo "PASS actual target stat -Lc inode and symlink / missing object"
cmp "$root/etc/init.d/pon" "$repo/retention-p0/pon-init-v7.sh"
cmp "$root/etc/init.d/airoha-pond" "$repo/retention-p0/airoha-pond-init-v7.sh"
python3 "$repo/retention-p0/verify-040-pon-image.py" "$root"
