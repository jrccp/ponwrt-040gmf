#!/bin/sh
# by wood 自用：固件超过上限时自动瘦身（只重新打包，不重新编译）
#   第 1 步：honk、luci-app-honk 改成单独安装包
#   第 2 步：还超，就把 AdGuard Home 也改成单独安装包
#   还超：失败，交给人看
# 用法：在 openwrt 源码根目录执行  sh ../scripts/fit-size.sh ../image-content.txt
set -eu
OUTFILE=${1:-../image-content.txt}
LIMIT=$((60 * 1024 * 1024))
OUT=bin/targets/airoha/an7583

img() { ls "$OUT"/*nokia_xg-040g-mf-ubi-squashfs-sysupgrade.itb 2>/dev/null | head -n1; }
size() { f=$(img); [ -n "$f" ] && stat -c %s "$f" || echo 0; }
state() { grep -q "^CONFIG_PACKAGE_$1=y" .config && echo "in-image" || echo "apk"; }

to_module() {
	for sym in "$@"; do
		sed -i -e "/^CONFIG_PACKAGE_${sym}=/d" -e "/^# CONFIG_PACKAGE_${sym} is not set/d" .config
		echo "CONFIG_PACKAGE_${sym}=m" >> .config
	done
	make defconfig > /dev/null
	for sym in "$@"; do
		grep -q "^CONFIG_PACKAGE_${sym}=m" .config || { echo "改成安装包失败：$sym"; exit 1; }
	done
	rm -f "$OUT"/*nokia_xg-040g-mf-ubi*
	# 强制重新装包、重新做镜像（不重新编译：各软件包自己的编译标记还在）
	rm -f staging_dir/target-*/stamp/.package_install staging_dir/target-*/stamp/.target_install
	make -j"$(nproc)" || make -j1 V=s
}

report() {
	echo "size=$(size) honk=$(state honk) adguardhome=$(state adguardhome)" | tee "$OUTFILE"
}

S=$(size)
[ "$S" -gt 0 ] || { echo "没找到固件"; exit 1; }
echo "固件 $S 字节（上限 $LIMIT）"
if [ "$S" -le "$LIMIT" ]; then report; exit 0; fi

if [ "$(state honk)" = "in-image" ]; then
	echo "超过上限：honk 改成单独安装包，重新打包"
	to_module honk luci-app-honk
	S=$(size); echo "固件 $S 字节"
	if [ "$S" -le "$LIMIT" ]; then report; exit 0; fi
fi

if [ "$(state adguardhome)" = "in-image" ]; then
	echo "仍超过上限：AdGuard Home 改成单独安装包，重新打包"
	to_module adguardhome
	S=$(size); echo "固件 $S 字节"
	if [ "$S" -le "$LIMIT" ]; then report; exit 0; fi
fi

report
echo "honk、AGH 都改成安装包后仍超过 60 MB，停止"
exit 1
