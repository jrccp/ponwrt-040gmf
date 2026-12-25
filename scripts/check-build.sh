#!/bin/sh
# by wood 自用：编译完成后的自检。任何一项不过就返回非 0，工作流失败，不上传固件
# 用法：在 openwrt 源码根目录执行  sh ../scripts/check-build.sh
# 可选环境变量（工作流参数）：AGH_IN_IMAGE=false / HONK_IN_IMAGE=false 表示要求只出安装包
#   为 true（默认）时允许 fit-size 因为体积把它改成安装包
set -u
FAIL=0
AGH_IN_IMAGE=${AGH_IN_IMAGE:-true}
HONK_IN_IMAGE=${HONK_IN_IMAGE:-true}
HONK_CORE_SHA256=a8d0bfbb801fc178ba283bcafddf37743fbaae0772ad539c24bef712ee89ad3c
AGH_BIN_SHA256=49f6fa9e406156c74f9f2c76e45c9a9cde05d07f69bae5d3343541e034c30a92
ok()   { echo "  [OK]   $*"; }
bad()  { echo "  [FAIL] $*"; FAIL=1; }
note() { echo "  [NOTE] $*"; }
st()   { grep -q "^CONFIG_PACKAGE_$1=y" .config && echo y || { grep -q "^CONFIG_PACKAGE_$1=m" .config && echo m || echo n; }; }

echo "== 1. .config 里的关键项"
for want in \
	'CONFIG_KERNEL_DEBUG_INFO_BTF=y' \
	'# CONFIG_KERNEL_DEBUG_INFO_REDUCED is not set' \
	'CONFIG_KERNEL_BPF_EVENTS=y' \
	'CONFIG_KERNEL_KPROBES=y' \
	'CONFIG_KERNEL_XDP_SOCKETS=y' \
	'CONFIG_USE_LLVM_HOST=y' \
	'# CONFIG_TARGET_DEVICE_airoha_an7583_DEVICE_nokia_xg-040g-mf is not set' \
	'CONFIG_TARGET_DEVICE_airoha_an7583_DEVICE_nokia_xg-040g-mf-ubi=y' \
	'CONFIG_PACKAGE_daed=y' \
	'CONFIG_PACKAGE_luci-app-daede=y' \
	'CONFIG_DAED_USE_KERNEL_BTF=y' \
	'CONFIG_PACKAGE_kmod-sched-bpf=y' \
	'CONFIG_PACKAGE_kmod-nft-queue=y' \
	'CONFIG_PACKAGE_kmod-nfnetlink-queue=y' \
	'CONFIG_PACKAGE_luci-lib-daeuniverse=y' \
	'CONFIG_PACKAGE_airoha-pond=y' \
	'CONFIG_PACKAGE_airoha-ponctl=y' \
	'CONFIG_PACKAGE_kmod-airoha-xpon=y' \
	'CONFIG_PACKAGE_luci-app-pon=y' \
	'CONFIG_PACKAGE_luci-app-iptv=y' \
	'CONFIG_PACKAGE_ppp-mod-pppoe=y' \
	'CONFIG_PACKAGE_kmod-nft-offload=y' \
	'CONFIG_PACKAGE_airoha-an7583-npu-firmware=y' \
	'CONFIG_PACKAGE_luci-theme-vantage=y' \
	'CONFIG_PACKAGE_luci-app-vantage=y' \
	'# CONFIG_PACKAGE_kmod-sched-cake is not set' \
	'# CONFIG_PACKAGE_miniupnpd-nftables is not set'
do
	grep -qxF "$want" .config && ok "$want" || bad "缺少：$want"
done
grep -q '^CONFIG_PACKAGE_luci-app-daed=y' .config && bad "luci-app-daed 也被选上了（会和 luci-app-daede 冲突）" || ok "没有 luci-app-daed"

HONK=$(st honk); LHONK=$(st luci-app-honk); AGH=$(st adguardhome)
echo "  honk=$HONK luci-app-honk=$LHONK adguardhome=$AGH（y=编进固件，m=只出安装包）"
case "$HONK$LHONK" in
	yy|mm) ok "honk 和 luci-app-honk 状态一致" ;;
	*) bad "honk 和 luci-app-honk 状态不一致" ;;
esac
[ "$HONK" = n ] && bad "honk 没被选上"
[ "$AGH" = n ] && bad "adguardhome 没被选上"
[ "$HONK_IN_IMAGE" = false ] && [ "$HONK" = y ] && bad "要求 honk 只出安装包，但编进了固件"
[ "$AGH_IN_IMAGE" = false ] && [ "$AGH" = y ] && bad "要求 AGH 只出安装包，但编进了固件"

echo "== 2. 实际用的内核配置"
KCFG=$(ls -d build_dir/target-*/linux-airoha_an7583/linux-*/.config 2>/dev/null | head -n1)
if [ -n "$KCFG" ]; then
	for want in CONFIG_DEBUG_INFO_BTF=y CONFIG_BPF_SYSCALL=y CONFIG_BPF_JIT=y \
		CONFIG_NET_CLS_ACT=y CONFIG_NET_INGRESS=y CONFIG_NET_EGRESS=y \
		CONFIG_KPROBES=y CONFIG_BPF_EVENTS=y CONFIG_XDP_SOCKETS=y \
		CONFIG_CGROUP_BPF=y CONFIG_NET_NS=y; do
		grep -qx "$want" "$KCFG" && ok "$want" || bad "内核缺少：$want"
	done
	# 其他编译者踩过：打开后硬件流表注册失败
	grep -qx 'CONFIG_NET_AIROHA_FLOW_STATS=y' "$KCFG" && bad "NET_AIROHA_FLOW_STATS 被打开了" || ok "NET_AIROHA_FLOW_STATS 未开"
	VML=$(dirname "$KCFG")/vmlinux
	if [ -f "$VML" ] && readelf -S "$VML" 2>/dev/null | grep -q '\.BTF'; then ok "vmlinux 带 .BTF 段"; else bad "vmlinux 没有 .BTF 段"; fi
else
	bad "找不到内核 .config"
fi

echo "== 3. 固件文件"
OUT=bin/targets/airoha/an7583
IMG=$(ls "$OUT"/*nokia_xg-040g-mf-ubi-squashfs-sysupgrade.itb 2>/dev/null | head -n1)
if [ -n "$IMG" ]; then
	SZ=$(stat -c %s "$IMG")
	echo "  $(basename "$IMG") = $SZ 字节（$((SZ / 1024 / 1024)) MB）"
	# AN758x U-Boot：网页刷写读到 0x90000000，回读校验读到 0x94000000，相距 64 MB → 留 4 MB 余量，60 MB 为上限
	# QWRT R26.11.06 同一种 UBI 布局 50.6 MiB，所以 45 MB 只作提醒
	HARD=$((60 * 1024 * 1024)); WARN=$((45 * 1024 * 1024))
	if [ "$SZ" -gt "$HARD" ]; then bad "超过 60 MB"
	elif [ "$SZ" -gt "$WARN" ]; then note "超过 45 MB（小于 60 MB 上限；QWRT 同布局 50.6 MiB 可用）"
	else ok "小于 45 MB"; fi
else
	bad "没找到 -ubi-squashfs-sysupgrade.itb"
fi

echo "== 4. 固件根文件系统（每台设备单独的 rootfs）"
ROOT=""
for d in build_dir/target-*/linux-airoha_an7583/target-dir-*; do
	[ -x "$d/usr/bin/daed" ] && { ROOT=$d; break; }
done
if [ -n "$ROOT" ]; then
	ok "找到 rootfs：$ROOT"
	for f in etc/uci-defaults/99-wood-040gmf etc/init.d/daed lib/upgrade/keep.d/wood-040gmf; do
		[ -f "$ROOT/$f" ] && ok "有 /$f" || bad "缺少 /$f"
	done
	[ -x "$ROOT/usr/sbin/dae-switch" ] && ok "dae-switch 在且可执行" || bad "缺少 /usr/sbin/dae-switch 或不可执行"
	[ -x "$ROOT/usr/libexec/daeuniverse-pkg" ] && ok "daeuniverse-pkg 可执行" || bad "缺少 /usr/libexec/daeuniverse-pkg 或不可执行"
	if [ "$AGH" = y ]; then
		if [ -x "$ROOT/usr/bin/AdGuardHome" ] && [ "$(sha256sum "$ROOT/usr/bin/AdGuardHome" | cut -d' ' -f1)" = "$AGH_BIN_SHA256" ]; then
			ok "AdGuardHome 在固件里，sha256 和官方 v1.0.2 arm64 程序一致"
		else
			bad "固件里没有 /usr/bin/AdGuardHome 或 sha256 不对"
		fi
		for f in etc/init.d/adguardhome etc/config/adguardhome etc/capabilities/adguardhome.json; do
			[ -f "$ROOT/$f" ] && ok "有 /$f" || bad "缺少 /$f"
		done
	fi
	if [ "$HONK" = y ]; then
		if [ -x "$ROOT/usr/bin/honk-core" ] && [ "$(sha256sum "$ROOT/usr/bin/honk-core" | cut -d' ' -f1)" = "$HONK_CORE_SHA256" ]; then
			ok "honk-core 在，sha256 和官方包一致"
		else
			bad "honk-core 缺少或 sha256 不对"
		fi
		for f in etc/init.d/honk etc/config/honk etc/honk/config.dae etc/uci-defaults/90-honk-autostart; do
			[ -f "$ROOT/$f" ] && ok "有 /$f" || bad "缺少 /$f"
		done
	fi
	# 本机专属的包（PonWrt 按设备单独装，.config 里是 =m，要到 rootfs 里核对）
	DB="$ROOT/lib/apk/db/installed"
	if [ -f "$DB" ]; then
		PKGS="kmod-phy-airoha-en8811h airoha-en8811h-firmware kmod-airoha-en7572 kmod-airoha-xpon airoha-pond airoha-ponctl airoha-an7583-npu-firmware kmod-usb3 daed luci-app-daede kmod-nft-queue kmod-nfnetlink-queue luci-lib-daeuniverse luci-app-iptv luci-theme-vantage luci-app-vantage"
		[ "$AGH" = y ] && PKGS="$PKGS adguardhome"
		[ "$HONK" = y ] && PKGS="$PKGS honk luci-app-honk"
		for p in $PKGS; do
			grep -qx "P:$p" "$DB" && ok "已装：$p" || bad "rootfs 里没有：$p"
		done
	else
		note "rootfs 里没有 apk 数据库，跳过逐包核对"
	fi
	[ -s "$ROOT/www/luci-static/vantage/logo.svg" ] && [ -f "$ROOT/etc/uci-defaults/30_luci-theme-vantage" ] && ok "Vantage 主题文件在" || bad "缺少 Vantage 主题文件"
	[ -s "$ROOT/lib/firmware/airoha/an7583_npu_rv32.bin" ] && ok "NPU 固件在（硬件转发要用）" || bad "缺少 NPU 固件 an7583_npu_rv32.bin"
	for f in geosite.dat geoip.dat; do
		if [ -s "$ROOT/usr/share/v2ray/$f" ] && [ -s "files/usr/share/v2ray/$f" ] && \
		   cmp -s "$ROOT/usr/share/v2ray/$f" "files/usr/share/v2ray/$f"; then
			ok "$f 是 Loyalsoldier 版（$(stat -c %s "$ROOT/usr/share/v2ray/$f") 字节）"
		else
			bad "$f 不是工作流下载的 Loyalsoldier 版"
		fi
	done
else
	bad "找不到带 /usr/bin/daed 的 rootfs 目录"
fi

echo "== 5. 只出安装包的，安装包要在"
for p in honk luci-app-honk adguardhome; do
	if [ "$(st "$p")" = m ]; then
		f=$(find bin/packages -type f -name "${p}-[0-9]*.apk" 2>/dev/null | head -n1)
		[ -n "$f" ] && ok "有安装包：$(basename "$f")" || bad "$p 是安装包模式，但没找到 ${p}-*.apk"
	fi
done

[ "$FAIL" -eq 0 ] && echo "== 全部通过" || echo "== 有不通过的项"
exit "$FAIL"
