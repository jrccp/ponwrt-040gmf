#
# OpenWrt package: luci-lib-daeuniverse
#
# The LuCI page luci-app-dae and luci-app-honk share: service status with the
# Start at boot switch, an editor with syntax highlighting for the configuration file and
# every file it includes (one tab per file, each saved to its own path), and the
# service log. The apps only describe their service. Needs the luci feed in the
# SDK, as luci.mk comes from there.
#
# This file is free software, licensed under the GNU General Public License v3
# or later.

include $(TOPDIR)/rules.mk

PKG_LICENSE:=GPL-3.0-or-later
# by wood：拷到别的源码树里拿不到 daeuniverse 的 git 记录，luci.mk 算不出版本 → 固定写上（取自提交 2feceac 的日期）
PKG_VERSION:=20261125
PKG_RELEASE:=1

LUCI_TITLE:=Shared LuCI page for dae and honk
LUCI_DEPENDS:=+luci-base +jshn +flock +coreutils-timeout
LUCI_PKGARCH:=all

include $(TOPDIR)/feeds/luci/luci.mk

# call BuildPackage - OpenWrt buildroot signature
