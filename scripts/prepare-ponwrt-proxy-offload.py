#!/usr/bin/env python3
"""Stage PonWrt-only firewall4 guard and runtime helper after proxy coexistence patch."""
from pathlib import Path
import sys,shutil,subprocess
root=Path(sys.argv[1]); here=Path(__file__).resolve().parent
# Native PonWrt carries firewall4 recipe + patches in the kernel project.
patches=root/'package/network/config/firewall4/patches'
assert patches.is_dir(),patches
assert (patches/'9998-jrccp-ponwrt-flowtable-safety.patch').is_file(),'expected pinned PonWrt bridge/offload guards absent'
shutil.copyfile(here/'9999-jrccp-ponwrt-proxy-offload-marker.patch',patches/'9999-jrccp-ponwrt-proxy-offload-marker.patch')
dir=root/'files/usr/libexec'; dir.mkdir(parents=True,exist_ok=True)
helper=dir/'jrccp-proxy-offload'; shutil.copyfile(here/'jrccp-proxy-offload',helper);helper.chmod(0o755)
wrapper=dir/'jrccp-proxy-exclusive'; s=wrapper.read_text()
old='case "$1" in /usr/bin/dae|/usr/bin/honk-core) exec "$@";; *) exit 1;; esac'
new='''case "$1" in
 /usr/bin/dae|/usr/bin/honk-core)
  /usr/libexec/jrccp-proxy-offload block || exit 1
  exec "$@";;
 *) exit 1;;
esac'''
assert s.count(old)==1;wrapper.write_text(s.replace(old,new));wrapper.chmod(0o755)
for p in (helper,wrapper):subprocess.run(['sh','-n',str(p)],check=True)
print('PASS PonWrt-only runtime marker / fw4 patch / lifetime-lock wrapper staged; no permanent UCI changes')
