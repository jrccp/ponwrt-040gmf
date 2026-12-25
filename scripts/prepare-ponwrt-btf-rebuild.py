#!/usr/bin/env python3
"""Patch fixed PonWrt only; refuse unexpected source. No device changes."""
import pathlib,sys,shutil,re,hashlib
HERE=pathlib.Path(__file__).resolve().parent
ENABLE=['CONFIG_KERNEL_DEBUG_INFO_BTF','CONFIG_KERNEL_DEBUG_INFO_BTF_MODULES']
DISABLE=['CONFIG_TARGET_ROOTFS_INITRAMFS','CONFIG_TARGET_ROOTFS_INITRAMFS_SEPARATE','CONFIG_STRIP_KERNEL_EXPORTS','CONFIG_KERNEL_MODULE_ALLOW_BTF_MISMATCH']
def replace(s,a,b):
    assert s.count(a)==1, 'unexpected pinned source: '+a[:100]
    return s.replace(a,b)
def config(p,check):
    s=p.read_text()
    if not check:
        for k in ENABLE+DISABLE: s=re.sub(r'(?m)^(?:'+k+r'=.*|# '+k+r' is not set)\n?', '',s)
        p.write_text(s.rstrip()+'\n'+''.join(k+'=y\n' for k in ENABLE)+''.join('# '+k+' is not set\n' for k in DISABLE))
    else:
        for k in ENABLE: assert re.search(r'(?m)^'+k+r'=y$',s),k
        for k in DISABLE: assert not re.search(r'(?m)^'+k+r'=[ym]$',s),k
def prepare(root):
    # PonWrt native downstream BBRv3 replaces min_tso_segs and adds marked_lost.
    # Check the exact pinned patch, not generic Linux/OpenONU BBR expectations.
    raw=(root/'target/linux/generic/hack-6.18/951-net-tcp-bbr3-support.patch').read_bytes()
    blob=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
    assert blob=='9edd8a386838901a1006ae2622fb7af0ceb1edcf', 'PonWrt pinned BBRv3 patch changed: '+blob
    assert b'+BTF_ID_FLAGS(func, bbr_skb_marked_lost)' in raw and b'+BTF_ID_FLAGS(func, bbr_tso_segs)' in raw and b'-BTF_ID_FLAGS(func, bbr_min_tso_segs)' in raw
    p=root/'include/kernel-defaults.mk'
    original=p.read_text()
    a='\t+$(call Kernel/Make,modules,$(if $(KERNELNAME),$(KERNELNAME),all) modules, \\\n\t\trm -f $(LINUX_DIR)/vmlinux $(LINUX_DIR)/System.map;)'
    b='\t+$(call Kernel/Make,modules,$(if $(KERNELNAME),$(KERNELNAME),all) modules,:;)\n\tpython3 $(TOPDIR)/scripts/jrccp-ponwrt-btf-gate.py kernel-build --vmlinux $(LINUX_DIR)/vmlinux --witness $(LINUX_DIR)/.jrccp-ponwrt-base-btf.sha256 --image $(LINUX_DIR)/arch/arm64/boot/Image --kernel-dir $(LINUX_DIR)'
    s=replace(original,a,b)
    s=replace(s,'\t+$(call Kernel/Make,image,$(KERNEL_MAKEOPTS_IMAGE) $(if $(KERNELNAME),$(KERNELNAME),all))','''\t$(if $(strip $(CONFIG_STRIP_KERNEL_EXPORTS)$(KERNEL_MAKEOPTS_IMAGE)),$(error PonWrt BTF: image-only link flags not allowed))
\t$(if $(filter y,$(CONFIG_TARGET_ROOTFS_INITRAMFS)),$(error PonWrt BTF: initramfs not allowed))
\ttest "$(strip $(KERNELNAME))" = "Image dtbs"
\ttest -s $(LINUX_DIR)/arch/arm64/boot/Image
\ttest -s $(LINUX_DIR)/.jrccp-ponwrt-base-btf.sha256
\tpython3 $(TOPDIR)/scripts/jrccp-ponwrt-btf-gate.py witness $(LINUX_DIR)/vmlinux $(LINUX_DIR)/.jrccp-ponwrt-base-btf.sha256''')
    p.write_text(s)
    p=root/'package/kernel/linux/Makefile'
    a='  STAMP_BUILT:=$(STAMP_BUILT)_$(shell $(SCRIPT_DIR)/kconfig.pl $(LINUX_DIR)/.config | $(MKHASH) md5)'
    p.write_text(replace(p.read_text(),a,a+'_$(shell cat $(LINUX_DIR)/.jrccp-ponwrt-base-btf.sha256 2>/dev/null || printf no-witness)'))
    for src,dest in [(HERE/'ponwrt-btf-gate.py',root/'scripts/jrccp-ponwrt-btf-gate.py'),(HERE/'9999-jrccp-ponwrt-deterministic-btf.patch',root/'target/linux/airoha/patches-6.18/9999-jrccp-ponwrt-deterministic-btf.patch')]:
        assert not dest.exists(),str(dest)
        shutil.copyfile(src,dest)
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1] in ('--configure','--check-config'):
        config(pathlib.Path(sys.argv[2]),sys.argv[1]=='--check-config')
    elif len(sys.argv)==2: prepare(pathlib.Path(sys.argv[1]))
    else: raise SystemExit('usage: prepare-ponwrt-btf-rebuild.py PONWRT_TREE | --configure|--check-config .config')
