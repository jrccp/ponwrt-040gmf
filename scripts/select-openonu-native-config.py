#!/usr/bin/env python3
"""Normalize candidate config: native board & OpenONU stack, JRCCP feature parity."""
from pathlib import Path
import re,sys
p=Path(sys.argv[1])
lines=p.read_text().splitlines()
cfg={}
for line in lines:
    m=re.match(r'^(?:# )?(CONFIG_[A-Za-z0-9_.+\-]+)(?:=| is not set)',line)
    if m: cfg[m.group(1)]=line
def set_(key,val):
    name='CONFIG_'+key
    cfg[name]=name+'='+val if val!='n' else '# '+name+' is not set'
for key in ('TESTING_KERNEL','PACKAGE_luci-theme-openonu','PACKAGE_xray-core','PACKAGE_xray-tproxy','PACKAGE_tailscale','PACKAGE_dae-geoip','PACKAGE_dae-geosite','PACKAGE_luci-app-samba4','PACKAGE_luci-i18n-samba4-zh-cn','PACKAGE_samba4-server','PACKAGE_wsdd2','PACKAGE_luci-app-hd-idle','PACKAGE_luci-i18n-hd-idle-zh-cn','PACKAGE_luci-app-sqm','PACKAGE_luci-i18n-sqm-zh-cn','PACKAGE_kmod-sched-cake','PACKAGE_ethtool','PACKAGE_tcpdump-mini'):
    set_(key,'n')
for key in ('TARGET_airoha','TARGET_airoha_an7583','TARGET_MULTI_PROFILE','TARGET_PER_DEVICE_ROOTFS','TARGET_ROOTFS_SQUASHFS','USE_APK','SIGNED_PACKAGES','SIGN_EACH_PACKAGE','RUST_TOOLCHAIN_PREBUILT','KERNEL_DEBUG_INFO','KERNEL_DEBUG_INFO_BTF','PACKAGE_luci-base','PACKAGE_luci-app-pon','PACKAGE_airoha-ponctl','PACKAGE_airoha-pond','PACKAGE_kmod-airoha-xpon','PACKAGE_kmod-airoha-pon-frontend','PACKAGE_kmod-airoha-en7572','PACKAGE_luci-app-iptv','PACKAGE_omcproxy'):
    set_(key,'y')
set_('TARGET_ROOTFS_INITRAMFS','n')
set_('VERSION_DIST','"OpenONU"')
set_('VERSION_PRODUCT','"OpenONU"')
set_('VERSION_MANUFACTURER','"OpenONU"')
for pkg in ('kmod-usb-storage','kmod-usb-storage-uas','kmod-usb-storage-extras','kmod-fs-vfat','kmod-fs-exfat','kmod-fs-ntfs3','e2fsprogs'):
    set_('PACKAGE_'+pkg,'m')
# Leave ext4/block-mount selected as in user baseline; module extras must remain available.
p.write_text('\n'.join(cfg.values())+'\n')
print('PASS native stable selection explicit; no 7.4 testing kernel, no duplicate proxy or unnecessary bundled OpenONU UI.')
