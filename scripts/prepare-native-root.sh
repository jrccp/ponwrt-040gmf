#!/bin/bash
set -euo pipefail
# Input exact signed-image rootfs, binary qemu-aarch64-static, private temporary output.
input=$(realpath "${1:?verified FIT rootfs}"); qemu=$(realpath "${2:?qemu static}"); output=${3:?new directory}; [[ ! -e "$output" ]]; mkdir -p "$output"/{bin,sbin,lib,usr/bin,usr/lib,etc/config,etc/appfilter,tmp,var/run/ubus,dev,proc/sys/oaf}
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
cp "$qemu" "$output/qemu"; chmod 755 "$output/qemu"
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
