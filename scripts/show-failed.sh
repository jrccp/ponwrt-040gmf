#!/bin/sh
# by wood 自用：编译出错时，把失败的包自己的编译日志打印出来（需要 CONFIG_BUILD_LOG=y）
# 用法：在 openwrt 源码根目录执行  sh ../scripts/show-failed.sh ../make-output.txt
OUT=${1:-../make-output.txt}
echo "================ 编译失败 ================"
FAILED=$(grep -o 'ERROR: [^ ]* failed to build' "$OUT" 2>/dev/null | awk '{print $2}' | sort -u)
if [ -z "$FAILED" ]; then
	echo "make 输出里没有 'failed to build'，下面是 make 输出最后 80 行："
	tail -n 80 "$OUT"
	echo "---- 最近改动的 3 个包日志 ----"
	for f in $(ls -t $(find logs -type f -name '*.txt' 2>/dev/null) 2>/dev/null | head -n 3); do
		echo "======== $f ========"
		tail -n 120 "$f"
	done
	exit 0
fi
for p in $FAILED; do
	echo "######## 失败：$p ########"
	if [ -d "logs/$p" ]; then
		for f in $(ls -t "logs/$p"/*.txt 2>/dev/null); do
			echo "======== $f（最后 150 行）========"
			tail -n 150 "$f"
		done
	else
		echo "没有 logs/$p（CONFIG_BUILD_LOG 没生效？）"
	fi
done
echo "========================================="
free -h
df -h /
sudo dmesg 2>/dev/null | grep -i -E 'killed process|out of memory' | tail -n 5 || true
