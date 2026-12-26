#!/usr/bin/env bash
# Shared exact final FIT, APK, runtime and upstream acceptance gates; run from repository root.
set -Eeuo pipefail
[ "${REAUDIT:-false}" = false ] && [ "${VANTAGE_FIX:-false}" = false ]
trap 'rc=$?; echo "::error::Final image gate line ${LINENO}, exit ${rc}: ${BASH_COMMAND}"; exit "$rc"' ERR
cd openwrt
shopt -s nullglob
out=bin/targets/airoha/an7583
images=("$out"/*nokia_xg-040g-mf-ubi-squashfs-sysupgrade.itb)
test "${#images[@]}" -eq 1
# Verify the actual sysupgrade FIT, not merely its file name.
staging_dir/host/bin/mkimage -l "${images[0]}" > ../CORE-FIT.txt
grep -F 'nokia_xg-040g-mf-ubi' ../CORE-FIT.txt
if grep -Ei 'fiberhome_hg(5380|5580)a|airoha_an7583-evb-multievb' ../CORE-FIT.txt; then exit 1; fi
size="$(stat -c %s "${images[0]}")"
test "$size" -gt 0
manifests=("$out"/*.manifest)
test "${#manifests[@]}" -eq 1
cp "${manifests[0]}" ../FIT-BUILD-MANIFEST.txt
# Save genuine FIT component/stat sizes BEFORE the unchanged 60 MiB gate, even when it fails.
python3 - "$size" ../CORE-FIT.txt <<'FIT_SIZE' | tee ../FIT-SIZE.txt
import re, sys
from pathlib import Path
total = int(sys.argv[1]); lim = 60 * 1024 * 1024
data = Path(sys.argv[2]).read_text()
parts = re.findall(r'(?m)^ Image \d+ \(([^)]+)\)[\s\S]*?^  Data Size:\s+(\d+) Bytes', data)
assert len(parts) == 3 and {re.split('[-@]', n, maxsplit=1)[0] for n, _ in parts} == {'kernel', 'fdt', 'rootfs'}, parts
component_bytes = sum(int(v) for _, v in parts)
for name, value in parts: print(f'{name}_bytes={value}')
print(f'fit_bytes={total}\ncomponent_bytes={component_bytes}\nfit_overhead_bytes={total-component_bytes}\nlimit_bytes={lim}\nremaining_bytes={lim-total}')
FIT_SIZE
test "$size" -le $((60 * 1024 * 1024))
for pkg in luci-base firewall4 airoha-pond airoha-ponctl kmod-airoha-xpon luci-app-pon luci-app-iptv ppp-mod-pppoe; do
  awk -v pkg="$pkg" '$1 == pkg { present=1 } END { exit !present }' "${manifests[0]}"
done
for pkg in appfilter kmod-oaf luci-app-oaf luci-i18n-oaf-zh-cn adguardhome luci-app-adguardhome luci-i18n-adguardhome-zh-cn luci-app-jrccp-proxy-switch dae luci-app-daede luci-lib-daeuniverse luci-i18n-daeuniverse-zh-cn kmod-nft-queue kmod-nfnetlink-queue kmod-sched-core kmod-sched-bpf kmod-veth kmod-xdp-sockets-diag v2ray-geoip v2ray-geosite usbip usbip-client usbip-server kmod-usbip kmod-usbip-server kmod-usbip-client luci-app-usbip-control flock ip-full mwan3 luci-app-mwan3 luci-i18n-mwan3-zh-cn luci-app-jrccp-multidial kmod-macvlan ppp ppp-mod-pppoe luci-proto-ppp iptables-nft ip6tables-nft luci-theme-argon luci-i18n-argon-config-zh-cn luci-theme-bootstrap luci-theme-vantage luci-app-vantage luci-i18n-vantage-theme-zh-cn luci-i18n-vantage-zh-cn; do
  awk -v pkg="$pkg" '$1 == pkg { present=1 } END { exit !present }' "${manifests[0]}"
done
for pkg in honk luci-app-honk; do
  if awk -v pkg="$pkg" '$1 == pkg { present=1 } END { exit !present }' "${manifests[0]}"; then exit 1; fi
  test -n "$(find bin -type f -name "$pkg-[0-9]*.apk" -print -quit)"
done
for pkg in daed luci-app-daed luci-app-dae luci-app-syncdial luci-app-xwan iptables-zz-legacy ip6tables-zz-legacy luci-app-argon-config luci-app-vantage-updater; do
  if awk -v pkg="$pkg" '$1 == pkg { present=1 } END { exit !present }' "${manifests[0]}"; then exit 1; fi
  test -z "$(find bin -type f -name "$pkg-[0-9]*.apk" -print -quit)"
done
# Actual final rootfs manifest and all optional APKs must match.
for pkg in wifi-scripts wpad-openssl iw iwinfo wireless-regdb kmod-mt7601u kmod-rt2800-usb kmod-ath9k-htc kmod-mt76x0u kmod-mt76x2u kmod-mt7921u kmod-rtl8xxxu kmod-rtw88-8812au kmod-rtw88-8821au kmod-rtw88-8822bu kmod-rtw88-8821cu kmod-rtw88-8822cu rtl8188eu-firmware rtl8188fu-firmware rtl8192cu-firmware rtl8192eu-firmware rtl8723bu-firmware rtl8723au-firmware; do
  awk -v pkg="$pkg" '$1 == pkg { present=1 } END { exit !present }' "${manifests[0]}"
  printf 'CORE %s\n' "$pkg" >> ../CORE-USB-WIFI.txt
done
for pkg in kmod-mt7663u kmod-mt7925u kmod-rtw88-8814au kmod-rtw88-8723du kmod-rtw89-8852au kmod-rtw89-8852bu kmod-rtw89-8852cu kmod-rtw89-8851bu luci-app-travelmate travelmate; do
  if awk -v pkg="$pkg" '$1 == pkg { present=1 } END { exit !present }' "${manifests[0]}"; then exit 1; fi
  apk_file="$(find bin -type f -name "$pkg-[0-9]*.apk" -print -quit)"
  test -s "$apk_file"
  printf 'OPTIONAL %s ' "$pkg" >> ../CORE-USB-WIFI.txt
  sha256sum "$apk_file" >> ../CORE-USB-WIFI.txt
done
cfg=(build_dir/target-*/linux-airoha_an7583/linux-*/.config)
test "${#cfg[@]}" -eq 1
grep -Fx 'CONFIG_DEBUG_INFO_BTF=y' "${cfg[0]}"
grep -Fx 'CONFIG_DEBUG_INFO_BTF_MODULES=y' "${cfg[0]}"
! grep -Fx 'CONFIG_MODULE_ALLOW_BTF_MISMATCH=y' "${cfg[0]}"
readelf -SW "${cfg[0]%/.config}/vmlinux" > ../CORE-ELF-SECTIONS.txt
# Inspect the actual patched kernel source, not just the patch file.
scu="${cfg[0]%/.config}/drivers/clk/clk-en7523.c"
phy="${cfg[0]%/.config}/drivers/phy/airoha/phy-an7583-usb.c"
test -f "$scu" && test -f "$phy"
python3 - "$scu" "$phy" <<'USB_SCU_AUDIT'
import sys
from pathlib import Path
s,p=(Path(x).read_text() for x in sys.argv[1:])
for a,b in [('AIROHA_SCU_SERDES_USB1','AIROHA_SCU_SERDES_USB2'),('AIROHA_SCU_SERDES_USB2','default:')]:
    start=s.index('case '+a+':',s.index('static int en7581_serdes_phy_set_mode'))
    end=s.index(('case '+b+':') if b!='default:' else b,start+1)
    span=s[start:end]
    assert all(x in span for x in ('PHY_MODE_USB_HOST','PHY_MODE_USB_OTG','PHY_MODE_USB_DEVICE_SS'))
    print(span)
assert 'case PHY_MODE_USB_HOST:' in p
USB_SCU_AUDIT
sha256sum "$scu" "$phy" > ../CORE-USB-SERDES.txt
grep -Eq '[[:space:]]\.BTF[[:space:]]' ../CORE-ELF-SECTIONS.txt
grep -Fx 'CONFIG_NET_NS=y' "${cfg[0]}"
grep -Fx 'CONFIG_NF_CONNTRACK_PROCFS=y' "${cfg[0]}"
for cfgkey in CRYPTO_AES_ARM64_CE CRYPTO_AES_ARM64_CE_BLK CRYPTO_AES_ARM64_CE_CCM CRYPTO_GHASH_ARM64_CE CRYPTO_HW; do grep -Fx "CONFIG_${cfgkey}=y" "${cfg[0]}"; done
grep -Fx 'CONFIG_CRYPTO_DEV_EIP93=m' "${cfg[0]}"
grep -Fx 'CONFIG_CRYPTO_DEV_EIP93_GENERIC_SW_MAX_LEN=256' "${cfg[0]}"
grep -Fx 'CONFIG_CRYPTO_DEV_EIP93_AES_128_SW_MAX_LEN=512' "${cfg[0]}"
grep -Fx 'CONFIG_NAMESPACES=y' "${cfg[0]}"
# Extract the actual FIT filesystem payload, never substitute a staging target.
fit_rootfs_index="$(python3 ../scripts/openonu-fit-index.py ../CORE-FIT.txt rootfs)"
test "$(printf '%s\n' "$fit_rootfs_index" | grep -cE '^[0-9]+$')" = 1
dumpimage -T flat_dt -p "$fit_rootfs_index" -o "$RUNNER_TEMP/040-rootfs.squashfs" "${images[0]}"
# Verify the device node in the image without trying to mknod it on the runner.
unsquashfs -lls "$RUNNER_TEMP/040-rootfs.squashfs" dev/console > "$RUNNER_TEMP/040-console.txt"
grep -E '^c.*[[:space:]]squashfs-root/dev/console$' "$RUNNER_TEMP/040-console.txt"
unsquashfs -strict-errors -no-xattrs -excludes -d "$RUNNER_TEMP/040-rootfs" "$RUNNER_TEMP/040-rootfs.squashfs" dev/console
root="$RUNNER_TEMP/040-rootfs"
# Same-build signed optional Honk core and LuCI, verified/extracted before use.
apk="$PWD/staging_dir/host/bin/apk"
test -x "$apk"
honk_root="$RUNNER_TEMP/honk-optional"
mkdir -p "$honk_root"
for pkg in honk luci-app-honk; do
  mapfile -t files < <(find bin -type f -name "$pkg-[0-9]*.apk")
  test "${#files[@]}" -eq 1
  "$apk" --keys-dir "$root/etc/apk/keys" --no-network verify "${files[0]}"
  "$apk" --keys-dir "$root/etc/apk/keys" --no-network extract --destination "$honk_root" "${files[0]}"
  sha256sum "${files[0]}" >> ../FORMAL-OPENONU-RUNTIME-ASSETS.txt
done
test ! -e "$root/usr/bin/honk-core"
test ! -e "$root/etc/init.d/honk"
test ! -e "$root/usr/share/luci/menu.d/luci-app-honk.json"
test -x "$honk_root/etc/init.d/honk"
test -s "$honk_root/etc/config/honk"
grep -F "option enabled '0'" "$honk_root/etc/config/honk"
# Concrete runtime-file gate, in addition to installed package metadata.
for module in nf_conntrack tcp_bbr nf_nat nf_flow_table nf_flow_table_inet nft_ct nft_nat nft_chain_nat nft_flow_offload usbip-core usbip-host vhci-hcd mt7601u rt2800usb ath9k_htc mt76x0u mt76x2u mt7921u rtl8xxxu rtw88_8812au rtw88_8821au rtw88_8822bu rtw88_8822cu r8152 ax88179_178a; do
  found="$(find "$root/lib/modules" -type f -name "$module.ko" -print)"
  test "$(printf '%s\n' "$found" | grep -c .)" -eq 1
  sha256sum "$found" >> ../FORMAL-OPENONU-RUNTIME-ASSETS.txt
done
for f in an7583_npu_rv32.bin an7583_npu_data.bin; do
  test -s "$root/lib/firmware/airoha/$f"
  sha256sum "$root/lib/firmware/airoha/$f" >> ../FORMAL-OPENONU-RUNTIME-ASSETS.txt
done
# linux-firmware 20261124 WHENCE: AN7583 0.5, exact public source blobs.
printf '%s  %s\n' 21f06212c46803bfee0907ad755d55ea0f3672d4e81b59c63b3e0437239dfca4 "$root/lib/firmware/airoha/an7583_npu_data.bin" | sha256sum -c
printf '%s  %s\n' 0d8bc1d22eee5bb4f36a70d1d450132f55493b88348d46e532894b564a36cca4 "$root/lib/firmware/airoha/an7583_npu_rv32.bin" | sha256sum -c
test "$(stat -c %s "$root/lib/firmware/airoha/an7583_npu_data.bin")" = 3244
test "$(stat -c %s "$root/lib/firmware/airoha/an7583_npu_rv32.bin")" = 85432
for f in www/luci-static/resources/view/airoha_npu/status.js usr/libexec/rpcd/luci.airoha_npu usr/share/luci/menu.d/luci-app-airoha-npu.json usr/share/rpcd/acl.d/luci-app-airoha-npu.json usr/share/luci-app-daede/update-pkg.sh usr/share/luci-app-daede/update-geo.sh usr/share/luci-app-daede/refresh-index.sh usr/libexec/daeuniverse-pkg www/luci-static/resources/daeuniverse/service.js; do
  test -s "$root/$f"
  sha256sum "$root/$f" >> ../FORMAL-OPENONU-RUNTIME-ASSETS.txt
done
for f in usr/share/luci-app-daede/update-pkg.sh usr/share/luci-app-daede/update-geo.sh usr/share/luci-app-daede/refresh-index.sh usr/libexec/daeuniverse-pkg; do sh -n "$root/$f"; done
node --check "$root/www/luci-static/resources/daeuniverse/service.js"
grep -F "OpenONU online update refused: APK simulation failed" "$root/usr/share/luci-app-daede/update-pkg.sh"
grep -F "OpenONU online update refused: APK simulation failed" "$root/usr/libexec/daeuniverse-pkg"
grep -F 'Check for updates' "$root/www/luci-static/resources/daeuniverse/service.js"
test -s "$root/etc/capabilities/adguardhome.json"
test -s "$root/etc/config/adguardhome"
grep -F 'option config_file' "$root/etc/config/adguardhome"
grep -F 'option work_dir' "$root/etc/config/adguardhome"
printf '%s  %s\n' a8d0bfbb801fc178ba283bcafddf37743fbaae0772ad539c24bef712ee89ad3c "$honk_root/usr/bin/honk-core" | sha256sum -c
LC_ALL=C readelf -h "$honk_root/usr/bin/honk-core" | grep -E 'Machine:[[:space:]]*AArch64'
sha256sum "$honk_root/usr/bin/honk-core" >> ../FORMAL-OPENONU-RUNTIME-ASSETS.txt
# Rebuild expected geosite from exact native and pinned supplement; preserve all native categories.
python3 ../scripts/merge-openonu-geosite.py merge --native dl/dlc.dat.20261108011013 --supplement offline-geo/geosite.dat --output "$RUNNER_TEMP/openonu-expected-geosite.dat" > ../FORMAL-OPENONU-GEODATA.txt
cmp "$RUNNER_TEMP/openonu-expected-geosite.dat" "$root/usr/share/v2ray/geosite.dat"
cmp dl/geoip.dat.202611080027 "$root/usr/share/v2ray/geoip.dat"
python3 ../scripts/merge-openonu-geosite.py audit --native "$root/usr/share/v2ray/geosite.dat" --geoip "$root/usr/share/v2ray/geoip.dat" >> ../FORMAL-OPENONU-GEODATA.txt
printf '%s\n' 'PASS final FIT GeoSite native+GFW, full native GeoIP retained' >> ../FORMAL-OPENONU-GEODATA.txt
grep -F 'option xgpon_stock_bwmap' "$root/etc/config/pon"
for svc in dae adguardhome usbipd mwan3 usbip-control-gateway usbip-control-watchdog; do test -x "$root/etc/init.d/$svc"; done
for svc in daed; do test ! -e "$root/etc/init.d/$svc"; done
for f in usr/bin/dae usr/bin/AdGuardHome usr/sbin/usbipd usr/sbin/usbip usr/sbin/usbip-gateway usr/libexec/rpcd/usbip-control usr/libexec/usbip-control/watchdog.sh usr/libexec/rpcd/jrccp.multidial usr/libexec/jrccp-proxy-exclusive; do test -x "$root/$f"; done
for f in usr/bin/daed etc/hotplug.d/usb/90-usbip-autobind; do test ! -e "$root/$f"; done
for svc in dae; do grep -F "option enabled '0'" "$root/etc/config/$svc"; done
grep -F "option enabled '1'" "$root/etc/config/adguardhome"
test -e "$root/etc/rc.d/S19adguardhome"
test -e "$root/etc/rc.d/S99ttyd"
# Verify the final embedded executable is exactly the pinned upstream payload.
agh="dl/AdGuardHome_linux_arm64-v1.0.3.tar.gz"
printf '%s  %s\n' 87ccc0d235f4d6b1746ca173d4df9e6badda0a03ff91c499c4bf6d2df78cee45 "$agh" | sha256sum -c
install -d "$RUNNER_TEMP/agh-final-reference"
tar --strip-components=2 -xzf "$agh" -C "$RUNNER_TEMP/agh-final-reference"
cmp "$RUNNER_TEMP/agh-final-reference/AdGuardHome" "$root/usr/bin/AdGuardHome"
LC_ALL=C readelf -h "$root/usr/bin/AdGuardHome" | grep -E 'Machine:[[:space:]]*AArch64'
sha256sum "$root/usr/bin/AdGuardHome" > ../FORMAL-ADGUARDHOME.txt
grep -F "option active_backend 'dae'" "$root/etc/config/daede"
grep -F "option enable '0'" "$root/etc/config/usbipd"
grep -F "option ipv4 '1'" "$root/etc/config/usbipd"
grep -F "option ipv6 '0'" "$root/etc/config/usbipd"
grep -F "option port '3240'" "$root/etc/config/usbipd"
test -z "$(find "$root/etc/rc.d" -maxdepth 1 \( -name 'S*dae' -o -name 'S*honk' -o -name 'S*usbipd' -o -name 'S*usbip-control-gateway' -o -name 'S*usbip-control-watchdog' -o -name 'S*mwan3' \) -print -quit)"
grep -F 'tcp dport 3240 jump usbip_control_v4_grants' "$root/etc/nftables.d/90-usbip-control.nft"
grep -F 'tcp dport 3240 drop' "$root/etc/nftables.d/90-usbip-control.nft"
grep -F 'tcp dport 3241 drop' "$root/etc/nftables.d/90-usbip-control.nft"
grep -F '0bda:8179' "$root/usr/libexec/usbip-control/server.sh"
grep -F 'return 1' "$root/etc/init.d/usbipd"
grep -F 'option mmx_mask' "$root/etc/config/mwan3"
test "$(grep -cF "option enabled '0'" "$root/etc/config/mwan3")" = 8
if grep -F "option enabled '1'" "$root/etc/config/mwan3"; then exit 1; fi
grep -F 'jrccp-proxy-core.lock' "$root/etc/init.d/mwan3"
grep -F '/var/run/jrccp-mwan3.active' "$root/etc/init.d/mwan3"
for hook in 15-mwan3 16-mwan3-user; do grep -Fx '[ -f /var/run/jrccp-mwan3.active ] || exit 0' "$root/etc/hotplug.d/iface/$hook"; done
test ! -e "$root/var/run/jrccp-mwan3.active"
grep -F 'jrccp-proxy-exclusive' "$root/etc/init.d/dae"
grep -F 'jrccp-proxy-exclusive' "$honk_root/etc/init.d/honk"
test -x "$root/usr/libexec/jrccp-proxy-offload"
sh -n "$root/usr/libexec/jrccp-proxy-offload"
grep -F 'jrccp-proxy-offload block' "$root/usr/libexec/jrccp-proxy-exclusive"
grep -F 'fs.access("/var/run/jrccp-proxy-policy.active")' "$root/usr/share/ucode/fw4.uc"
test ! -e "$root/var/run/jrccp-proxy-policy.active"
LC_ALL=C readelf -h "$root/usr/sbin/usbip-gateway" | grep -E 'Machine:[[:space:]]*AArch64'
if strings "$root/usr/sbin/usbip-gateway" | grep -- '--namespace-test'; then exit 1; fi
for f in usr/libexec/usbip-control/server.sh usr/libexec/usbip-control/common.sh usr/libexec/usbip-control/client.sh usr/libexec/usbip-control/diagnostics.sh usr/libexec/usbip-control/watchdog.sh usr/libexec/rpcd/usbip-control etc/nftables.d/90-usbip-control.nft; do
  cmp "package/wood/luci-app-usbip-control/root/$f" "$root/$f"
done
cmp package/wood/luci-app-usbip-control/htdocs/luci-static/resources/view/usbip-control.js "$root/www/luci-static/resources/view/usbip-control.js"
sha256sum "$root/usr/sbin/usbip-gateway" "$root/usr/libexec/rpcd/usbip-control" "$root/www/luci-static/resources/view/usbip-control.js" > ../FORMAL-USBIP-V4.txt
grep -F '/usr/bin/util-linux-flock' "$root/etc/init.d/dae"
grep -F '/usr/bin/util-linux-flock' "$honk_root/etc/init.d/honk"
grep -F 'jrccp-proxy-core.lock' "$root/etc/init.d/dae"
grep -F 'jrccp-proxy-core.lock' "$honk_root/etc/init.d/honk"
# Verify the actual FIT filesystem, not just staged theme sources.
grep -F "option mediaurlbase '/luci-static/argon'" "$root/etc/config/luci"
grep -F 'build by jrccp' "$root/etc/banner"
test -s "$root/www/luci-static/argon/css/cascade.css"
test -s "$root/www/luci-static/bootstrap/cascade.css"
test -s "$root/www/luci-static/vantage/vantage.css"
test -s "$root/www/luci-static/vantage/login.js"
test -s "$root/usr/share/ucode/luci/template/themes/vantage/header.ut"
test -s "$root/etc/config/vantage_theme"
test -s "$root/etc/config/vantage"
test -s "$root/usr/share/rpcd/ucode/luci.vantage"
test -s "$root/usr/share/rpcd/acl.d/luci-theme-vantage.json"
test -s "$root/usr/share/rpcd/acl.d/luci-app-vantage.json"
grep -F '"admin/dashboard"' "$root/usr/share/luci/menu.d/zz-luci-app-vantage.json"
test -s "$root/www/luci-static/resources/view/vantage/overview.js"
node --check "$root/www/luci-static/resources/view/vantage/overview.js"
node --check "$root/www/luci-static/resources/view/status/include/27_airoha_npu.js"
grep -F 'getSummary' "$root/www/luci-static/resources/view/status/include/27_airoha_npu.js"
grep -F 'getSummary' "$root/www/luci-static/resources/view/vantage/overview.js"
grep -F 'getSummary' "$root/usr/libexec/rpcd/luci.airoha_npu"
python3 - "$root/usr/share/rpcd/acl.d/luci-app-airoha-npu-summary.json" <<'NPU_SUMMARY_ACL'
import json,sys
d=json.load(open(sys.argv[1]))['luci-app-airoha-npu-summary']
assert d['read']=={'ubus':{'luci.airoha_npu':['getSummary']}} and 'write' not in d
NPU_SUMMARY_ACL
node --check "$root/www/luci-static/vantage/login.js"
# Exercise the installed recovery script against the actual extracted asset directories.
validity="$root/etc/uci-defaults/31_luci-theme-validity"
test -s "$validity"
python3 - "$root" "$validity" <<'THEME_RETAIN'
from pathlib import Path
import subprocess,sys,os
root,script=map(Path,sys.argv[1:])
shell=script.read_text().replace('/www',str(root.resolve()/'www'))
mock="""uci() {
  case "$1 $2 $3" in
    "-q get luci.main.mediaurlbase") printf '%s\\n' "$SELECTED" ;;
    "set luci.main.mediaurlbase=/luci-static/argon ") echo SET_ARGON ;;
    "commit luci ") echo COMMIT ;;
    *) return 1 ;;
  esac
}
"""
for choice in ('argon','bootstrap','vantage','nonexistent',''):
    selected='/luci-static/'+choice if choice else ''
    p=subprocess.run(['sh','-c',mock+shell],env={**os.environ,'SELECTED':selected},text=True,capture_output=True,check=True)
    assert p.stdout==('SET_ARGON\\nCOMMIT\\n'.replace('\\n','\n') if choice in ('nonexistent','') else ''),(choice,p.stdout,p.stderr)
    print('PASS retained theme selection',selected or '(empty)')
THEME_RETAIN
for theme in argon bootstrap vantage; do
  for tpl in sysauth footer; do
    test -s "$root/usr/share/ucode/luci/template/themes/$theme/$tpl.ut"
    grep -aF 'build by jrccp' "$root/usr/share/ucode/luci/template/themes/$theme/$tpl.ut" >/dev/null
  done
done
test -s "$root/usr/lib/lua/luci/i18n/argon-config.zh-cn.lmo"
# Argon deliberately ships source templates for ABI compatibility.
# Parse the actual embedded templates using the build's ucode host
# compiler, without executing router login/ubus calls in the runner.
ucode_host=
for f in staging_dir/hostpkg/bin/ucode staging_dir/host/bin/ucode; do
  if [ -x "$f" ]; then ucode_host="$f"; break; fi
done
test -x "$ucode_host"
for tpl in sysauth footer; do
  "$ucode_host" -T, -s -cno-interp,dynlink=luci.core,dynlink=fs,dynlink=uci,dynlink=luci.argon-branding,dynlink=ubus,dynlink=digest,dynlink=log,dynlink=nl80211,dynlink=resolv,dynlink=rtnl,dynlink=uloop -o "$RUNNER_TEMP/argon-$tpl.uc" "$root/usr/share/ucode/luci/template/themes/argon/$tpl.ut"
  test -s "$RUNNER_TEMP/argon-$tpl.uc"
done
for tpl in header sysauth footer; do
  "$ucode_host" -T, -s -cno-interp,dynlink=luci.core,dynlink=fs,dynlink=uci,dynlink=ubus,dynlink=digest,dynlink=log,dynlink=nl80211,dynlink=resolv,dynlink=rtnl,dynlink=uloop -o "$RUNNER_TEMP/vantage-$tpl.uc" "$root/usr/share/ucode/luci/template/themes/vantage/$tpl.ut"
  test -s "$RUNNER_TEMP/vantage-$tpl.uc"
done

python3 - "$root" "$honk_root" <<'JSON_GATE'
import json,sys
from pathlib import Path
root=Path(sys.argv[1])
for name in ('luci-app-usbip-control','luci-app-daede','luci-app-honk','luci-app-jrccp-multidial'):
    for base in ('usr/share/luci/menu.d','usr/share/rpcd/acl.d'):
        p=(Path(sys.argv[2]) if name=='luci-app-honk' else root)/base/(name+'.json')
        data=json.loads(p.read_text()); assert isinstance(data,dict) and data,p
JSON_GATE
node --check "$root/www/luci-static/resources/view/usbip-control.js"
for f in "$root"/www/luci-static/resources/view/daede/*.js; do node --check "$f"; done
sh -n "$root/usr/libexec/rpcd/usbip-control"
mkdir -p ../release/apk/repo-keys
cp "$root"/etc/apk/keys/* ../release/apk/repo-keys/
apk="$PWD/staging_dir/host/bin/apk"
test -x "$apk"
"$apk" --root "$root" --arch aarch64_cortex-a53 --no-network --repositories-file /dev/null list --quiet --manifest | LC_ALL=C sort > ../FORMAL-IMAGE-PACKAGES.txt
for pkg in appfilter kmod-oaf luci-app-oaf luci-i18n-oaf-zh-cn adguardhome luci-app-adguardhome luci-i18n-adguardhome-zh-cn luci-app-jrccp-proxy-switch dae luci-app-daede luci-lib-daeuniverse luci-i18n-daeuniverse-zh-cn kmod-nft-queue kmod-nfnetlink-queue kmod-sched-core kmod-sched-bpf kmod-veth kmod-xdp-sockets-diag v2ray-geoip v2ray-geosite usbip usbip-client usbip-server kmod-usbip kmod-usbip-server kmod-usbip-client luci-app-usbip-control flock ip-full mwan3 luci-app-mwan3 luci-i18n-mwan3-zh-cn luci-app-jrccp-multidial kmod-macvlan ppp ppp-mod-pppoe luci-proto-ppp iptables-nft ip6tables-nft luci-theme-argon luci-i18n-argon-config-zh-cn luci-theme-bootstrap luci-theme-vantage luci-app-vantage luci-i18n-vantage-theme-zh-cn luci-i18n-vantage-zh-cn; do awk -v pkg="$pkg" '$1==pkg{ok=1}END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt; done
for pkg in honk luci-app-honk daed luci-app-daed luci-app-dae luci-app-syncdial luci-app-xwan iptables-zz-legacy ip6tables-zz-legacy luci-app-argon-config luci-app-vantage-updater; do if awk -v pkg="$pkg" '$1==pkg{ok=1}END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt; then exit 1; fi; done
# Official 9.8 GHSA-788h-w5m4-j5xv fixed source exact commit + actual package versions.
for pkg in uhttpd uhttpd-mod-ubus; do
  awk -v p="$pkg" '$1==p && $2=="2026.11.05~93b05e0b-r2"{ok=1}END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt
done
awk '$1=="iwinfo" && $2=="2026.12.16~fddb8642-r1"{ok=1} END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt
awk '$1=="libiwinfo20230701" && $2=="2026.12.16~fddb8642-r1"{ok=1} END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt
awk '$1 ~ /^dnsmasq(-full|-dhcpv6)?$/ && $2=="2.93-r18"{ok=1} END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt
test -s "$root/usr/sbin/uhttpd"
test -s "$root/usr/lib/uhttpd_ubus.so"
awk '$1=="libpcap1"{ok=1}END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt
test -x "$root/etc/init.d/appfilter"
test -L "$root/etc/rc.d/S96appfilter"
test -z "$(find "$root/etc/rc.d" -maxdepth 1 -name 'S*p910nd' -print -quit)"
# Validate final extracted rootfs menu-to-view-to-ACL chains, real version and driver marker.
while read -r pkg; do awk -v p="$pkg" '$1==p{ok=1}END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt; done < ../FORMAL-CORE-PACKAGES.txt
# Every selected optional package remains m, not built into the actual FIT, and has one same-build APK.
while read -r pkg; do
  grep -Fx "CONFIG_PACKAGE_${pkg}=m" .config
  binary_pkg="$pkg"
  if awk -v p="$binary_pkg" '$1==p{ok=1}END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt; then echo "SIZE OPTIONAL UNEXPECTEDLY INSTALLED: $binary_pkg"; exit 1; fi
  test "$(find bin -type f -name "$binary_pkg-[0-9]*.apk" | wc -l)" -eq 1
  printf '%s %s same-build-APK-only\n' "$pkg" "$binary_pkg"
done < ../FORMAL-OPTIONAL-PACKAGES.txt | tee ../FORMAL-SIZE-OPTIONAL.txt
# PON diagnostics are embedded and available after factory reset.
python3 - "$root" <<'PON_OPTIONAL_UI'
import json, sys
from pathlib import Path
r=Path(sys.argv[1]); menu=json.loads((r/'usr/share/luci/menu.d/luci-app-pon.json').read_text())
for item in ('status','config','hardware'):
    assert 'admin/network/pon/'+item in menu, item
assert menu['admin/network/pon/diagnostics']['depends']['fs']['/usr/libexec/airoha-pon-debug']=='executable'
assert (r/'usr/libexec/airoha-pon-debug').is_file() and (r/'usr/libexec/airoha-pon-debug').stat().st_mode&0o111
assert (r/'usr/sbin/ponctl').exists() and (r/'etc/init.d/pon').exists()
PON_OPTIONAL_UI
python3 ../scripts/audit-openonu-040-root.py "$root" ../FORMAL-IMAGE-PACKAGES.txt > ../FORMAL-OPENONU-WEB.txt
# Strict Chinese resources: validate pinned original PO input, compile
# real canonical LMO again, compare image and same-build signed APK.
mapfile -t lmoc < <(find staging_dir/host*/bin -maxdepth 1 -type f -name po2lmo | LC_ALL=C sort)
test "${#lmoc[@]}" -ge 1
for app in adguardhome ttyd; do
  case "$app" in
    adguardhome) po=package/wood/luci-app-adguardhome/po/zh_Hans/adguardhome.po; po_sha=3db937705aa04816383e2421097a43c67b7174bb;;
    ttyd) po=feeds/luci/applications/luci-app-ttyd/po/zh_Hans/ttyd.po; po_sha=2d3a794d767977082b472ea581f62814827918ba;;
  esac
  test "$(git hash-object "$po")" = "$po_sha"
  lmo="usr/lib/lua/luci/i18n/$app.zh-cn.lmo"
  test -s "$root/$lmo"
  "${lmoc[0]}" "$po" "$RUNNER_TEMP/$app.zh-cn.lmo"
  test -s "$RUNNER_TEMP/$app.zh-cn.lmo"
  cmp "$root/$lmo" "$RUNNER_TEMP/$app.zh-cn.lmo"
  mapfile -t translation < <(find bin -type f -name "luci-i18n-$app-zh-cn-[0-9]*.apk")
  test "${#translation[@]}" -eq 1
  "$apk" --keys-dir "$root/etc/apk/keys" --no-network verify "${translation[0]}"
  mkdir -p "$RUNNER_TEMP/translation-$app"
  "$apk" --keys-dir "$root/etc/apk/keys" --no-network extract --destination "$RUNNER_TEMP/translation-$app" "${translation[0]}"
  cmp "$root/$lmo" "$RUNNER_TEMP/translation-$app/$lmo"
  printf 'PASS canonical Chinese %s PO blob %s, LMO and signed APK match\n' "$app" "$po_sha" >> ../FORMAL-OPENONU-WEB.txt
  sha256sum "$root/$lmo" "${translation[0]}" >> ../FORMAL-OPENONU-WEB.txt
done
python3 ../scripts/audit-openonu-management.py "$root" ../FORMAL-IMAGE-PACKAGES.txt "$honk_root" >> ../FORMAL-OPENONU-WEB.txt
python3 ../scripts/audit-openonu-npu-readonly.py "$root" ../FORMAL-IMAGE-PACKAGES.txt >> ../FORMAL-OPENONU-WEB.txt
python3 ../scripts/check-new-rom.py "$root" | tee -a ../FORMAL-OPENONU-WEB.txt
sudo apt-get install -y --no-install-recommends liblua5.4-0
(cd ../scripts && python3 run-auth.py "$root/usr/lib/lua/luci/controller/appfilter.lua") | tee -a ../FORMAL-OPENONU-WEB.txt
(cd ../scripts && python3 run-feature.py "$root/usr/lib/lua/luci/model/cbi/appfilter/feature.lua") | tee -a ../FORMAL-OPENONU-WEB.txt
for spec in 'luci-app-mwan3 26.356.73733~b014e84-r2' 'luci-i18n-mwan3-zh-cn 26.356.73733~b014e84' 'luci-app-oaf 6.1.4-r2' 'appfilter 2026.04.20~569f93bf-r3' 'kmod-oaf 6.18.66.2026.04.20~569f93bf-r3'; do
  pkg="${spec%% *}"; ver="${spec#* }"
  awk -v p="$pkg" -v v="$ver" '$1==p&&$2==v{ok=1}END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt
done
test -s "$root/usr/lib/lua/luci/i18n/oaf.zh-cn.lmo"
# Verify actual translation version dynamically from extracted FIT (native
# luci.mk PO version is not the app's explicit package release).
oaf_zh_version="$(awk '$1=="luci-i18n-oaf-zh-cn"{print $2}' ../FORMAL-IMAGE-PACKAGES.txt)"
test -n "$oaf_zh_version"
mapfile -t oaf_zh_apks < <(find bin -type f -name "luci-i18n-oaf-zh-cn-$oaf_zh_version.apk")
test "${#oaf_zh_apks[@]}" = 1
"$apk" --keys-dir "$root/etc/apk/keys" --no-network verify "${oaf_zh_apks[0]}"
mkdir -p "$RUNNER_TEMP/oaf-zh-exact"
"$apk" --keys-dir "$root/etc/apk/keys" --no-network extract --destination "$RUNNER_TEMP/oaf-zh-exact" "${oaf_zh_apks[0]}"
cmp "$root/usr/lib/lua/luci/i18n/oaf.zh-cn.lmo" "$RUNNER_TEMP/oaf-zh-exact/usr/lib/lua/luci/i18n/oaf.zh-cn.lmo"
printf 'PASS OAF Chinese installed LMO matches exact same-build signed APK version %s\n' "$oaf_zh_version" >> ../FORMAL-OPENONU-WEB.txt

printf '%s  %s\n' 67c951f6bf40a4c23976ae969a529e7939257d55c1bdd7faf0d9bc4173868474 "$root/etc/appfilter/feature_cn.cfg" | sha256sum -c
printf '%s\n' 'Actual ARM64 AGH and OAF runtime gate is mandatory on this exact OpenONU FIT in native_final.' | tee -a ../FORMAL-OPENONU-WEB.txt

python3 ../scripts/test-openonu-runtime-smoke.py "$root" "$honk_root" | tee -a ../FORMAL-OPENONU-WEB.txt
module="$(find "$root/lib/modules" -type f -name 'airoha-xpon.ko' -print)"
test "$(printf '%s\n' "$module" | grep -c .)" = 1
# Source is locked; AUTOREMOVE intentionally discards the compiled copy. Reproduce it separately.
test "$(git rev-parse HEAD)" = "$OPENONU_COMMIT"
native_src=package/pon/airoha-xpon/src/airoha-xpon-xgpon.c
git show "$OPENONU_COMMIT:$native_src" > "$RUNNER_TEMP/native-xgpon.c"
cmp "$native_src" "$RUNNER_TEMP/native-xgpon.c"
grep -Fx 'CONFIG_AUTOREMOVE=y' .config
grep -F '$(PKG_BUILD_DIR)/.autoremove' include/package.mk
find build_dir -path '*/airoha-xpon/.autoremove' -print | tee -a ../FORMAL-OPENONU-WEB.txt
test -n "$(find build_dir -path '*/airoha-xpon/.autoremove' -print -quit)"
python3 ../scripts/preflight-openonu-native.py "$PWD" >> ../FORMAL-OPENONU-WEB.txt
grep -F 'MODULE_INFO_STRIP(parm, #_parm ":" desc)' "${cfg[0]%/.config}/include/linux/moduleparam.h"
grep -F 'Restore stock XG-PON BWmap check baseline' "$native_src"
python3 - "$native_src" <<'PON_NATIVE_BRANCH'
from pathlib import Path
import sys,re
s=Path(sys.argv[1]).read_text()
assert re.search(r'if\s*\(xgpon_stock_bwmap\s*>\s*0\s*\|\|\s*\(xgpon_stock_bwmap\s*<\s*0\s*&&\s*of_device_is_compatible\(xpon->dev->of_node,\s*"airoha,an7583-xpon-mac"\)\)\)\s*airoha_xgpon_write\(xpon,\s*AIROHA_XGPON_DBG_BWM_CHK_CTRL,\s*AIROHA_XGPON_BWM_CHK_CTRL_STOCK\);',s)
print('PASS exact upstream AN7583 auto BWmap activation branch')
PON_NATIVE_BRANCH
if grep -Fx 'CONFIG_MODULE_STRIPPED=y' "${cfg[0]}"; then
  echo 'Kernel deliberately strips MODULE_PARM_DESC; require real ELF parameter structure instead' | tee -a ../FORMAL-OPENONU-WEB.txt
else
  strings "$module" | grep -F 'Restore stock XG-PON BWmap check baseline'
fi
readelf -SW "$module" >> ../FORMAL-OPENONU-WEB.txt
readelf -p .modinfo "$module" | tee -a ../FORMAL-OPENONU-WEB.txt
readelf -rW "$module" | sed -n '/Relocation section .*\.rela__param/,/^$/p' > ../FORMAL-PON-PARAM-RELOCS.txt
python3 - "$module" <<'PON_PARAM_ELF' | tee -a ../FORMAL-OPENONU-WEB.txt
import sys,struct
from elftools.elf.elffile import ELFFile
with open(sys.argv[1],'rb') as f:
    e=ELFFile(f)
    assert e.elfclass==64 and e.little_endian and e['e_machine']=='EM_AARCH64' and e['e_type']=='ET_REL'
    p=e.get_section_by_name('__param')
    r=e.get_section_by_name('.rela__param')
    assert p is not None and r is not None
    symtab=e.get_section(r['sh_link'])
    def resolve(rel):
        sym=symtab.get_symbol(rel['r_info_sym'])
        sh=sym['st_shndx']
        if not isinstance(sh,int):
            return sym.name,None
        sec=e.get_section(sh)
        return sym.name,sec.data()[sym['st_value']+rel['r_addend']:]
    rels={rel['r_offset']:rel for rel in r.iter_relocations()}
    found=[]
    for off,rel in rels.items():
        _,data=resolve(rel)
        if data is None or data.split(bytes([0]),1)[0]!=b'xgpon_stock_bwmap':
            continue
        # kernel_param name/owner/ops/perm/level/flags/arg on AArch64.
        ops,_=resolve(rels[off+16]); assert ops=='param_ops_int',ops
        assert struct.unpack_from('<H',p.data(),off+24)[0]==0o644
        _,arg=resolve(rels[off+32])
        assert arg is not None and struct.unpack_from('<i',arg)[0]==-1
        found.append(off)
    assert len(found)==1,found
    print('PASS actual ELF __param xgpon_stock_bwmap int 0644 default=-1')
PON_PARAM_ELF
sha256sum "$module" package/pon/airoha-xpon/src/airoha-xpon-xgpon.c >> ../FORMAL-OPENONU-WEB.txt
for pkg in luci-app-airoha-npu luci-proto-wireguard kmod-wireguard wireguard-tools luci-app-wol luci-i18n-wol-zh-cn ethtool-full iperf3 luci-app-firewall ttyd luci-app-ttyd luci-i18n-ttyd-zh-cn luci-app-upnp miniupnpd-nftables; do
  awk -v pkg="$pkg" '$1==pkg{ok=1}END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt
done
for pkg in kmod-crypto-hw-eip93 luci-app-ddns-go ddns-go lucky luci-app-lucky luci-i18n-lucky-zh-cn p910nd luci-app-p910nd luci-i18n-p910nd-zh-cn kmod-usb-storage kmod-usb-storage-uas kmod-fs-vfat kmod-fs-exfat kmod-fs-ext4 kmod-fs-ntfs3 e2fsprogs; do
  test -n "$(find bin -type f -name "$pkg-[0-9]*.apk" -print -quit)"
done
node ../packages/luci-app-jrccp-multidial/tests/test_view.js "$root/www/luci-static/resources/view/jrccp-multidial/index.js" >> ../FORMAL-OPENONU-WEB.txt
node ../scripts/test-040-multi-native-view.js "$root/www/luci-static/resources/view/mwan3/network" "$root/usr/share/luci/menu.d/luci-app-mwan3.json" "$root/usr/share/luci/menu.d/luci-app-jrccp-multidial.json" >> ../FORMAL-OPENONU-WEB.txt
# Verify the exact packaged target CLI and backend in an isolated synthetic config.
test -x "$root/sbin/uci"
test -x "$root/bin/busybox"
qemu="$(command -v qemu-aarch64-static)"
"$qemu" -L "$root" "$root/bin/busybox" sh -n "$root/usr/libexec/rpcd/jrccp.multidial"
printf '#!/bin/sh\nexec "%s" -L "%s" "%s/sbin/uci" "$@"\n' "$qemu" "$root" "$root" > "$RUNNER_TEMP/jrccp-target-uci"
chmod 755 "$RUNNER_TEMP/jrccp-target-uci"
python3 ../packages/luci-app-jrccp-multidial/tests/test_real_uci.py "$RUNNER_TEMP/jrccp-target-uci" "$root/usr/libexec/rpcd/jrccp.multidial" | tee -a ../FORMAL-OPENONU-WEB.txt
node ../packages/luci-app-usbip-control/tests/test-view.js "$root/www/luci-static/resources/view/usbip-control.js" >> ../FORMAL-OPENONU-WEB.txt
# Keep native OpenONU core package versions, record actual installed versions independently.
awk '$1=="kernel" && $2 ~ /^6\.18\.66/{ok=1} END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt
sha256sum -c OPENONU-NATIVE-UPGRADE.txt
awk '$1=="luci-theme-argon"&&$2=="3.2.3-r20261222"{ok=1}END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt
grep -E '^luci-(theme-argon|theme-bootstrap|theme-vantage|app-vantage|i18n-argon-config-zh-cn|i18n-vantage-theme-zh-cn|i18n-vantage-zh-cn) ' ../FORMAL-IMAGE-PACKAGES.txt > ../FORMAL-LUCI-THEMES.txt
# Vantage is embedded; verify all four actual installed packages and signed same-build payloads.
# Theme remains r1; app and its translation include exact upstream #343 backport and durable NPU r4.
for pkg in luci-theme-vantage luci-app-vantage luci-i18n-vantage-theme-zh-cn luci-i18n-vantage-zh-cn; do
  case "$pkg" in luci-app-vantage|luci-i18n-vantage-zh-cn) ver=1.4.1-r4;; *) ver=1.4.1-r1;; esac
  mapfile -t found < <(find bin -type f -name "$pkg-$ver*.apk" | sort)
  test "${#found[@]}" = 1
  "$apk" --keys-dir "$root/etc/apk/keys" --no-network verify "${found[0]}"
  "$apk" --keys-dir "$root/etc/apk/keys" --no-network adbdump "${found[0]}" > "$RUNNER_TEMP/$pkg.adbdump"
  grep -F "$ver" "$RUNNER_TEMP/$pkg.adbdump"
  awk -v p="$pkg" -v v="$ver" '$1==p && $2==v{ok=1}END{exit !ok}' ../FORMAL-IMAGE-PACKAGES.txt
  sha256sum "${found[0]}" >> ../FORMAL-LUCI-THEMES.txt
done
mapfile -t vantage_app < <(find bin -type f -name 'luci-app-vantage-1.4.1-r4.apk')
test "${#vantage_app[@]}" -eq 1
mkdir -p "$RUNNER_TEMP/vantage-r4"
"$apk" --keys-dir "$root/etc/apk/keys" --no-network extract --destination "$RUNNER_TEMP/vantage-r4" "${vantage_app[0]}"
vplugin=usr/share/rpcd/ucode/luci.vantage
printf '%s  %s\n' 21630b1d9b08338bf7e8d6d654ee322941e87af4d610628f9ffad4661be6fd6e "$root/$vplugin" | sha256sum -c
cmp "$root/$vplugin" "$RUNNER_TEMP/vantage-r4/$vplugin"
cmp "$root/$vplugin" "feeds/vantage/luci-app-vantage/root/$vplugin"
cmp "$root/usr/share/rpcd/acl.d/luci-app-vantage.json" "$RUNNER_TEMP/vantage-r4/usr/share/rpcd/acl.d/luci-app-vantage.json"
python3 ../scripts/test-openonu-vantage-persistent.py "$PWD/feeds/vantage" "$root/$vplugin" "$ucode_host" | tee -a ../FORMAL-VANTAGE-FIX.txt
bash ../scripts/test-openonu-vantage-fd.sh "$root" | tee -a ../FORMAL-VANTAGE-FIX.txt
sha256sum "$root/$vplugin" "${vantage_app[0]}" >> ../FORMAL-VANTAGE-FIX.txt
grep -F 'sysauth.ut' "$RUNNER_TEMP/luci-theme-vantage.adbdump"
grep -F 'footer.ut' "$RUNNER_TEMP/luci-theme-vantage.adbdump"
grep -F 'vantage.css' "$RUNNER_TEMP/luci-theme-vantage.adbdump"
# Every produced APK has a build-key signature; target modules must match image kernel ABI.
find bin -type f -name '*.apk' -print0 | sort -z | xargs -0 -r -n1 "$apk" --keys-dir "$root/etc/apk/keys" --no-network verify > ../FORMAL-APK-VERIFY.txt
test -s ../FORMAL-APK-VERIFY.txt
# EIP93 driver is embedded; no default autoload because of reported DMA competition.
mapfile -t eip_apks < <(find bin -type f -name 'kmod-crypto-hw-eip93-[0-9]*.apk' | sort)
test "${#eip_apks[@]}" = 1
mkdir -p "$RUNNER_TEMP/eip93-optional"
"$apk" --keys-dir "$root/etc/apk/keys" --no-network verify "${eip_apks[0]}"
"$apk" --keys-dir "$root/etc/apk/keys" --no-network extract --destination "$RUNNER_TEMP/eip93-optional" "${eip_apks[0]}"
mapfile -t eips < <(find "$RUNNER_TEMP/eip93-optional/lib/modules" -name crypto-hw-eip93.ko -type f)
test "${#eips[@]}" = 1
LC_ALL=C readelf -h "${eips[0]}" | grep -E 'Machine:[[:space:]]*AArch64'
test -z "$(find "$RUNNER_TEMP/eip93-optional/etc/modules.d" -type f -exec grep -lF crypto-hw-eip93 {} + 2>/dev/null || true)"
mapfile -t root_eips < <(find "$root/lib/modules" -name crypto-hw-eip93.ko -type f)
test "${#root_eips[@]}" = 1
cmp "${root_eips[0]}" "${eips[0]}"
test -z "$(find "$root/etc/modules.d" "$root/etc/modules-boot.d" -type f -exec grep -lF crypto-hw-eip93 {} + 2>/dev/null || true)"
sha256sum "${eip_apks[0]}" "${eips[0]}" >> ../FORMAL-OPENONU-RUNTIME-ASSETS.txt
mapfile -t geo_apks < <(find bin -type f -name 'v2ray-geosite-20261108011013-r2*.apk' | sort)
test "${#geo_apks[@]}" = 1
mkdir -p "$RUNNER_TEMP/openonu-signed-geosite"
"$apk" --keys-dir "$root/etc/apk/keys" --no-network verify "${geo_apks[0]}"
"$apk" --keys-dir "$root/etc/apk/keys" --no-network extract --destination "$RUNNER_TEMP/openonu-signed-geosite" "${geo_apks[0]}"
cmp "$root/usr/share/v2ray/geosite.dat" "$RUNNER_TEMP/openonu-signed-geosite/usr/share/v2ray/geosite.dat"
sha256sum "${geo_apks[0]}" >> ../FORMAL-OPENONU-GEODATA.txt
kernel_abi="$(awk '$1=="kernel"{print $2}' ../FORMAL-IMAGE-PACKAGES.txt)"
test -n "$kernel_abi"
printf '%s\n' "$kernel_abi" > ../FORMAL-KERNEL-ABI.txt
python3 - "$root" "$apk" "$kernel_abi" <<'KMOD_ABI_GATE'
import pathlib,subprocess,sys
root,apk,abi=sys.argv[1:]
modules=list(pathlib.Path('bin/targets/airoha/an7583/packages').glob('kmod-*.apk'))
assert modules, 'No same-build module APKs'
for path in modules:
    out=subprocess.check_output([apk,'--keys-dir',root+'/etc/apk/keys','--no-network','adbdump',str(path)],text=True)
    assert ('kernel='+abi) in out,(path,abi)
KMOD_ABI_GATE
# Reproduce only this one package; restore original signed APK even on failure.
native_src=package/pon/airoha-xpon/src/airoha-xpon-xgpon.c
mapfile -t original_apks < <(find bin -type f -name 'kmod-airoha-xpon-[0-9]*.apk' | sort)
test "${#original_apks[@]}" = 1
original="${original_apks[0]}"
mkdir -p "$RUNNER_TEMP/pon-original" "$RUNNER_TEMP/pon-rebuilt"
cp -a "$original" "$RUNNER_TEMP/pon-original.apk"
sha256sum "$original" "$module" "${images[0]}" .config > ../FORMAL-PON-REPRO-SHA.txt
find bin -type f -name '*.apk' -print0 | sort -z | xargs -0 -r sha256sum > "$RUNNER_TEMP/original-apks-sha.txt"
"$apk" --keys-dir "$root/etc/apk/keys" --no-network verify "$original"
"$apk" --keys-dir "$root/etc/apk/keys" --no-network extract --destination "$RUNNER_TEMP/pon-original" "$original"
mapfile -t orig_mod < <(find "$RUNNER_TEMP/pon-original" -type f -name airoha-xpon.ko)
test "${#orig_mod[@]}" = 1
cmp "$module" "${orig_mod[0]}"
echo 'PASS original signed APK module is byte-identical to extracted FIT module'
restore_original() { mkdir -p "$(dirname "$original")"; cp -a "$RUNNER_TEMP/pon-original.apk" "$original"; }
trap restore_original EXIT
make package/pon/airoha-xpon/clean V=s
make package/pon/airoha-xpon/compile CONFIG_AUTOREMOVE= V=s > "$RUNNER_TEMP/pon-reproduce.log" 2>&1 || { tail -100 "$RUNNER_TEMP/pon-reproduce.log" | tee ../FORMAL-PON-REPRO-TAIL.txt; exit 1; }
tail -100 "$RUNNER_TEMP/pon-reproduce.log" > ../FORMAL-PON-REPRO-TAIL.txt
mapfile -t built_src < <(find build_dir -type f -name airoha-xpon-xgpon.c | sort)
test "${#built_src[@]}" -gt 0
for f in "${built_src[@]}"; do cmp "$native_src" "$f"; sha256sum "$f"; done
test -s "$original"
"$apk" --keys-dir "$root/etc/apk/keys" --no-network verify "$original"
"$apk" --keys-dir "$root/etc/apk/keys" --no-network extract --destination "$RUNNER_TEMP/pon-rebuilt" "$original"
mapfile -t rebuilt_mod < <(find "$RUNNER_TEMP/pon-rebuilt" -type f -name airoha-xpon.ko)
test "${#rebuilt_mod[@]}" = 1
sha256sum "${rebuilt_mod[0]}" "$module" | tee -a ../FORMAL-PON-REPRO-SHA.txt
cmp "${rebuilt_mod[0]}" "$module"
echo 'PASS rebuilt source, signed APK and original FIT module byte-identical'
restore_original
trap - EXIT
find bin -type f -name '*.apk' -print0 | sort -z | xargs -0 -r sha256sum > "$RUNNER_TEMP/restored-apks-sha.txt"
cmp "$RUNNER_TEMP/original-apks-sha.txt" "$RUNNER_TEMP/restored-apks-sha.txt"
sha256sum -c ../FORMAL-PON-REPRO-SHA.txt
grep -Fx 'CONFIG_USE_APK=y' .config
grep -Fx 'CONFIG_SIGNED_PACKAGES=y' .config
make package/index
kernel_dir="${cfg[0]%/.config}"
test -s "$kernel_dir/.jrccp-openonu-base-btf.sha256"
fit_kernel_index="$(python3 ../scripts/openonu-fit-index.py ../CORE-FIT.txt kernel)"
test "$(printf '%s\n' "$fit_kernel_index" | grep -cE '^[0-9]+$')" = 1
dumpimage -T flat_dt -p "$fit_kernel_index" -o "$RUNNER_TEMP/openonu-final-kernel.gz" "${images[0]}"
python3 ../scripts/openonu-btf-gate.py release --vmlinux "$kernel_dir/vmlinux" --witness "$kernel_dir/.jrccp-openonu-base-btf.sha256" --fit-kernel-gzip "$RUNNER_TEMP/openonu-final-kernel.gz" --rootfs "$root" --build-dir build_dir --apk "$apk" --apk-dir bin 2>&1 | tee ../FORMAL-OPENONU-BTF.txt
# Native upstream supplement: compare actual hardware/kernel, policy, and rootfs values.
fit_dtb_index="$(python3 ../scripts/openonu-fit-index.py ../CORE-FIT.txt fdt)"
test "$fit_dtb_index" = 1
dumpimage -T flat_dt -p "$fit_dtb_index" -o "$RUNNER_TEMP/openonu-final-board.dtb" "${images[0]}"
cp "${cfg[0]}" ../FORMAL-OPENONU-KERNEL.config
python3 ../scripts/audit-openonu-040-native.py --rootfs "$root" --manifest ../FORMAL-IMAGE-PACKAGES.txt --kernel-config ../FORMAL-OPENONU-KERNEL.config --dtb "$RUNNER_TEMP/openonu-final-board.dtb" | tee ../FORMAL-OPENONU-UPSTREAM-SUPPLEMENT.txt
python3 ../scripts/audit-openonu-pon-targets.py "$root" "$RUNNER_TEMP/openonu-final-board.dtb" | tee -a ../FORMAL-OPENONU-UPSTREAM-SUPPLEMENT.txt
for f in airoha-pon-data pon-board-identity; do
  test -x "$root/usr/libexec/$f"
  grep -F 'validate_mf_ubi_layout' "$root/usr/libexec/$f"
  cmp package/pon/luci-app-pon/root/usr/libexec/"$f" "$root/usr/libexec/$f"
  sha256sum "$root/usr/libexec/$f" >> ../FORMAL-OPENONU-UPSTREAM-SUPPLEMENT.txt
done
test -n "$(find bin -type f -name packages.adb -print -quit)"
printf 'OpenONU stable candidate FIT bytes: %s\nCore apps, per-device USB/IP, opt-in multi-dial/MWAN3 and Wi-Fi included; Argon, Bootstrap and Vantage 1.4.1 (theme, dashboard, both zh-cn packages) embedded; PON capture diagnostics, OAF/extra multicast, common shell/diagnostic tools and USB storage embedded; EIP93 embedded with no forced autoload; Honk, Lucky and DDNS-go same-build signed optional APK.\n' "$size" > ../image-content.txt
