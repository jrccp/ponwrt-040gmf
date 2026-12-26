#!/usr/bin/env bash
# Standalone real ARM64 source compile: not vendor Module.symvers, final APK or BTF proof.
set -Eeuo pipefail
export LC_ALL=C
src="$(realpath "${1:?patched OAF source repository required}")"
test -f "$src/oaf/src/app_filter.c"
test "$(git -C "$src" rev-parse HEAD)" = 569f93bfd56afc3ae8c21f13fc973926ff6629a5
test "$(uname -m)" = x86_64
work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/openonu-oaf-strict.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT
kernel_url=https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.18.66.tar.xz
gcc_url=https://cdn.kernel.org/pub/tools/crosstool/files/bin/x86_64/15.3.0/x86_64-gcc-15.3.0-nolibc-aarch64-linux.tar.xz
curl -fLsS --retry 3 "$kernel_url" -o "$work/linux-6.18.66.tar.xz"
curl -fLsS --retry 3 "$gcc_url" -o "$work/gcc.tar.xz"
printf '%s  %s\n' ec20b4abccab56c0656ae93aa869d650b3436edb6a88cf557b66fb44911811a9 "$work/linux-6.18.66.tar.xz" 56ee41da01c4aae80885565d440a65b8b75aa8502f198b5be6499d9ac060e0fc "$work/gcc.tar.xz" | sha256sum -c
tar -xJf "$work/linux-6.18.66.tar.xz" -C "$work"
tar -xJf "$work/gcc.tar.xz" -C "$work"
kernel="$work/linux-6.18.66"
prefix="$work/gcc-15.3.0-nolibc/aarch64-linux/bin/aarch64-linux-"
test -x "${prefix}gcc"
test "$("${prefix}gcc" -dumpfullversion)" = 15.3.0
"${prefix}gcc" --version
make -C "$kernel" ARCH=arm64 CROSS_COMPILE="$prefix" defconfig
"$kernel/scripts/config" --file "$kernel/.config" --enable NF_CONNTRACK_MARK
make -C "$kernel" ARCH=arm64 CROSS_COMPILE="$prefix" olddefconfig
grep -Fx CONFIG_NF_CONNTRACK_MARK=y "$kernel/.config"
make -C "$kernel" ARCH=arm64 CROSS_COMPILE="$prefix" -j4 modules_prepare
make -C "$kernel" ARCH=arm64 CROSS_COMPILE="$prefix" M="$src/oaf/src" clean
make -C "$kernel" ARCH=arm64 CROSS_COMPILE="$prefix" M="$src/oaf/src" -j4 KCFLAGS='-Werror -Wmissing-prototypes -Wmissing-declarations -Wunused-variable -Wformat=2' oaf.o 2>&1 | tee "$work/strict.log"
for obj in app_filter af_utils af_config regexp cJSON af_log af_client af_client_fs af_conntrack af_rule_config af_user_config af_whitelist_config; do
  test -s "$src/oaf/src/$obj.o"
  grep -E "CC \\[M\\][[:space:]]+$obj\\.o$" "$work/strict.log"
done
grep -E 'LD \[M\][[:space:]]+oaf\.o$' "$work/strict.log"
test -s "$src/oaf/src/oaf.o"
readelf -h "$src/oaf/src/oaf.o" | grep -E 'Machine:[[:space:]]+AArch64'
sha256sum "$src/oaf/src/oaf.o"
printf '%s\n' 'PASS strict ARM64 OAF 12 translation units and linked relocatable object; not vendor ABI proof'
