#!/bin/bash
# Complete verified same-run cache only. Rebuild Vantage app/translation, not arbitrary package/kernel inputs.
set -Eeuo pipefail
work="$RUNNER_TEMP/vantage-incremental"
mkdir -p "$work"
sha256sum -c "$RUNNER_TEMP/resume-fit.sha256"
(
    cd openwrt
    mapfile -t old < <(find bin/targets/airoha/an7583 -maxdepth 1 -name '*nokia_xg-040g-mf-ubi-squashfs-sysupgrade.itb' -type f)
    test "${#old[@]}" = 1
    old_sha="$(sha256sum "${old[0]}" | cut -d' ' -f1)"
    printf 'Original FIT SHA256 %s\n' "$old_sha"
    for kind in kernel fdt rootfs; do
        idx="$(python3 ../scripts/ponwrt-fit-index.py "$RUNNER_TEMP/resume-fit.txt" "$kind")"
        test "$(printf '%s\n' "$idx" | grep -cE '^[0-9]+$')" = 1
        dumpimage -T flat_dt -p "$idx" -o "$work/original-$kind" "${old[0]}"
    done
    unsquashfs -cat "$work/original-rootfs" usr/share/rpcd/ucode/luci.vantage > "$work/original-vantage"
    printf '%s  %s\n' 075f861a579bd1511852b210e788f44aafc5b78cfc5e55b4eb5194677b4c7a52 "$work/original-vantage" | sha256sum -c
    python3 ../scripts/prepare-ponwrt-vantage-leak.py .
    cp .config "$work/original.config"
    python3 ../scripts/ponwrt-vantage-apk-delta.py before bin "$work/old-apk-sha.json"
    rm -f tmp/info/.scan-packageinfo.stamp tmp/.packageinfo
    make defconfig
    cmp "$work/original.config" .config
    make package/feeds/vantage/luci-app-vantage/clean V=s
    make package/feeds/vantage/luci-app-vantage/compile V=s -j"$(($(nproc)+1))"
    python3 ../scripts/ponwrt-vantage-apk-delta.py after bin "$work/old-apk-sha.json"
    # A complete compiled tree is mandatory. Never call blanket make.
    make package/install V=s -j1
    rm -- "${old[0]}"
    make target/linux/install V=s -j1
    make package/index V=s -j1
    cmp "$work/original.config" .config
    python3 ../scripts/ponwrt-vantage-apk-delta.py after bin "$work/old-apk-sha.json"
    mapfile -t new < <(find bin/targets/airoha/an7583 -maxdepth 1 -name '*nokia_xg-040g-mf-ubi-squashfs-sysupgrade.itb' -type f)
    test "${#new[@]}" = 1
    test "$(sha256sum "${new[0]}" | cut -d' ' -f1)" != "$old_sha"
    staging_dir/host/bin/mkimage -l "${new[0]}" > "$work/new-fit.txt"
    for kind in kernel fdt rootfs; do
        idx="$(python3 ../scripts/ponwrt-fit-index.py "$work/new-fit.txt" "$kind")"
        test "$(printf '%s\n' "$idx" | grep -cE '^[0-9]+$')" = 1
        dumpimage -T flat_dt -p "$idx" -o "$work/new-$kind" "${new[0]}"
    done
    cmp "$work/original-kernel" "$work/new-kernel"
    cmp "$work/original-fdt" "$work/new-fdt"
    sha256sum "$work/original-kernel" "$work/new-kernel" "$work/original-fdt" "$work/new-fdt"
    unsquashfs -cat "$work/new-rootfs" usr/share/rpcd/ucode/luci.vantage > "$work/new-vantage"
    printf '%s  %s\n' 21630b1d9b08338bf7e8d6d654ee322941e87af4d610628f9ffad4661be6fd6e "$work/new-vantage" | sha256sum -c
    printf 'PASS kernel+FDT bytes unchanged; real repacked FIT contains exact upstream fixed Vantage.\n'
) 2>&1 | tee FORMAL-PONWRT-VANTAGE-INCREMENTAL.txt
mapfile -t final < <(find openwrt/bin/targets/airoha/an7583 -maxdepth 1 -name '*nokia_xg-040g-mf-ubi-squashfs-sysupgrade.itb' -type f)
test "${#final[@]}" = 1
sha256sum "${final[0]}" | tee "$RUNNER_TEMP/repacked-fit.sha256" >> FORMAL-PONWRT-VANTAGE-INCREMENTAL.txt
