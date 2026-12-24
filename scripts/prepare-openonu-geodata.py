#!/usr/bin/env python3
"""Patch only pinned OpenONU's v2ray-geosite package, not PonWrt or geoip."""
from pathlib import Path
import sys

def main():
    root = Path(sys.argv[1])
    path = root / 'feeds/packages/net/v2ray-geodata/Makefile'
    original = path.read_text()
    if 'dc4192dd1b644a38276ed06136d26e729fa674d25785adb38c87e040e92376b2' not in original:
        raise SystemExit('OpenONU native geosite checksum changed; review pinned base first')
    if 'eedb24b3b9fcba27e06b92c0428dab90d9496083091ae4cf39e11387fd99d0e2' not in original:
        raise SystemExit('OpenONU native geoip checksum changed; review pinned base first')
    replacements = [
        ('VERSION:=$(GEOSITE_VER)-r$(PKG_RELEASE)', 'VERSION:=$(GEOSITE_VER)-r2'),
        ('\t$(INSTALL_DATA) $(DL_DIR)/$(GEOSITE_FILE) $(1)/usr/share/v2ray/geosite.dat',
         '\tpython3 "$(TOPDIR)/../scripts/merge-openonu-geosite.py" merge --native "$(DL_DIR)/$(GEOSITE_FILE)" --supplement "$(TOPDIR)/offline-geo/geosite.dat" --output "$(1)/usr/share/v2ray/geosite.dat"')
    ]
    for old, new in replacements:
        if original.count(old) != 1:
            raise SystemExit(f'Expected one native geosite recipe match, found {original.count(old)}: {old}')
        original = original.replace(old, new)
    path.write_text(original)
    print('PASS OpenONU-only geosite package preparation; GeoIP and other packages untouched')
if __name__ == '__main__':
    main()

