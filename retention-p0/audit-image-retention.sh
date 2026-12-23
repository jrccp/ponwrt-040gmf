#!/bin/bash
# Audit actual staged and extracted target image P0 helper and its BusyBox (no boot/flash).
set -Eeuo pipefail
[ "$#" = 5 ]
root="$(realpath "$1")"; build="$(realpath "$2")"; repo="$(realpath "$3")"; board="$4"; report="$5"
case "$board" in nokia,xg-040g-mf-ubi|jdcloud,re-cs-02) ;; *) exit 1;; esac
[ -d "$root" ] && [ -d "$build/package/base-files/files" ] && [ -d "$repo/retention-p0" ]
work="$(mktemp -d)"; trap 'rm -rf -- "$work"' EXIT
{
 printf 'Board %s - no flash, no production configuration, no sensitive service boot restoration.\n' "$board"
 for p in etc/init.d/boot lib/preinit/80_mount_root sbin/sysupgrade etc/sysupgrade.conf; do
  cmp "$build/package/base-files/files/$p" "$root/$p"
  sha256sum "$root/$p"
 done
 for p in usr/libexec/jrccp-retention.sh lib/upgrade/keep.d/98-jrccp-retention; do
  cmp "$build/files/$p" "$root/$p"
  sha256sum "$root/$p"
 done
 for p in etc/init.d/boot lib/preinit/80_mount_root sbin/sysupgrade usr/libexec/jrccp-retention.sh; do sh -n "$root/$p"; done
 if [ "$board" = nokia,xg-040g-mf-ubi ]; then
  cmp "$build/package/wood/adguardhome/files/adguardhome.defaults" "$root/etc/uci-defaults/adguardhome"
  sha256sum "$root/etc/uci-defaults/adguardhome"
  grep -F 'config_get_bool enabled "config" "enabled" "0"' "$root/etc/init.d/dae"
  grep -F '[ "$enabled" -eq "1" ] || return 1' "$root/etc/init.d/dae"
  grep -F 'start_at_boot || return 0' "$root/etc/init.d/honk"
  grep -F '"$CONF.config.enabled"' "$root/etc/init.d/honk"
  grep -F '[ "$enabled" -eq "1" ] || return 1' "$root/etc/init.d/adguardhome"
 else
  grep -F 'config_get_bool enabled "config" "enabled" 0' "$root/etc/init.d/nikki"
  grep -F 'if [ "$enabled" = 0 ]; then' "$root/etc/init.d/nikki"
  grep -F 'config_get_bool enabled "$section" enabled 0' "$root/etc/init.d/lucky"
  grep -F '[ "$enabled" -eq 1 ] || return 0' "$root/etc/init.d/lucky"
  grep -F 'config_foreach start_instance lucky' "$root/etc/init.d/lucky"
 fi
 qemu="$(command -v qemu-aarch64)"
 readelf -h "$root/bin/busybox" | grep -F 'AArch64'
 sha256sum "$root/bin/busybox"
 mkdir "$work/apps" "$work/no-services"
 for app in tar gzip awk hexdump grep tr tail wc sha256sum head; do
  printf '#!/bin/sh\nexec "%s" -L "%s" "%s" %s "$@"\n' "$qemu" "$root" "$root/bin/busybox" "$app" > "$work/apps/$app"
  chmod 0755 "$work/apps/$app"
 done
 helper="$root/usr/libexec/jrccp-retention.sh"
 JRCCP_ARCHIVE_HELPER="$helper" PATH="$work/apps:$PATH" python3 "$repo/retention-p0/test-archive-guard.py" | tee "$work/archive-proof.txt"
 grep -F '28 archive acceptance path/type tests' "$work/archive-proof.txt"
 test "$(grep -c '^PASS ' "$work/archive-proof.txt")" = 28
 if [ "$board" = nokia,xg-040g-mf-ubi ]; then
  PATH="$work/apps:$PATH" TEST_BACKEND=actual-new-040-BusyBox python3 "$repo/retention-p0/test-040-theme-archive.py" | tee "$work/theme-proof.txt"
  grep -F 'TOTAL actual-new-040-BusyBox 29' "$work/theme-proof.txt"
 fi
 # Use actual ARM ash to make sure helper and manifest logic can be sourced on target.
 "$qemu" -L "$root" "$root/bin/busybox" sh -c '. "$1"; jrccp_capture_manifest "$2" "$3"' -- "$helper" "$work/no-services" "$board" > "$work/manifest"
 grep -Fx "board=$board" "$work/manifest"
 [ "$(grep -c '=absent$' "$work/manifest")" -gt 5 ]
 if "$qemu" -L "$root" "$root/bin/busybox" sh -c '. "$1"; jrccp_capture_manifest "$2" wrong-board' -- "$helper" "$work/no-services"; then exit 1; fi
 printf '%s\n' 'Actual target image source match and ARM BusyBox 28 archive gate PASS; actual hardware upgrade, existing private config and protected positive service activation remain RELEASE BLOCKER pending.'
} | tee "$report"

