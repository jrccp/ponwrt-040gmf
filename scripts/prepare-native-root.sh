#!/bin/bash
set -euo pipefail
# Input exact verified FIT rootfs, private temporary native ARM64 output.
input=$(realpath "${1:?verified FIT rootfs}"); output=${2:?new directory}
[[ "$input" != / && ! -e "$output" && $(uname -m) == aarch64 ]]
mkdir -p "$output"/{bin,sbin,lib,usr/bin,usr/lib,etc/config,etc/appfilter,etc/modules.d,tmp/.uci,var/run/ubus,var/lock,dev,proc}
# ubusd requires real passwd/group identity for SO_PEERCRED. Only the clean
# FIT account databases are copied (not /etc/shadow or runtime user data).
cp -aL "$input/etc/passwd" "$input/etc/group" "$output/etc/"
awk -F: '$1=="root" && $3==0 {found=1} END{exit !found}' "$output/etc/passwd"
awk -F: '$1=="root" && $3==0 {found=1} END{exit !found}' "$output/etc/group"
# Native BusyBox supplies only the basic shell/file operations used by UCI.
# Do not install module loading tools, hnat scripts, sysfs, procfs or devices.
cp -aL "$input/bin/busybox" "$output/bin/busybox"
for app in sh rm cat grep mkdir echo sleep; do ln -s busybox "$output/bin/$app"; done
# Copy only runtime dependencies, real daemon, UCI and firewall fixture, not entire system.
cp -a "$input/lib/"*.so* "$output/lib/"
cp -a "$input/usr/lib/"libjson-c.so* "$output/usr/lib/"
cp -aL "$input/bin/ubus" "$output/bin/ubus"
cp -aL "$input/sbin/ubusd" "$output/sbin/ubusd"
cp -aL "$input/sbin/uci" "$output/sbin/uci"
cp -aL "$input/usr/bin/oafd" "$output/usr/bin/oafd"
cp -a "$input/etc/config/"{appfilter,user_info,firewall} "$output/etc/config/"
cp -aL "$input/etc/appfilter/feature_cn.cfg" "$output/etc/appfilter/feature.cfg"
ln -s /etc/appfilter/feature.cfg "$output/tmp/feature.cfg"
# Only disposable UCI fixture, not image or device: avoid module insertion and filtering.
python3 - "$output/etc/config/appfilter" <<'PY'
from pathlib import Path
import sys,re
p=Path(sys.argv[1]);s=p.read_text()
for k,v in [('enable',0),('record_enable',0),('disable_hnat',0),('auto_load_engine',0)]:
 s,n=re.subn(r'(?m)^\s*option\s+'+k+r'\s+[^\n]*$',"\toption "+k+" '"+str(v)+"'",s); assert n==1,k
p.write_text(s)
PY
sha256sum "$output/usr/bin/oafd" "$output/etc/config/firewall"
