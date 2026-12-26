#
# by wood 自用：AdGuard Home（官方编好的 arm64 静态程序，不在编译机上编）
#
# 为什么不用源里的 net/adguardhome（从源码编）：私有仓库的编译机只有 2 核 7 GB 内存，
#   12-16 运行 #4 里它编译失败；官方程序是静态链接的 Go 程序，直接装更稳，也省编译时间
# 程序：AdGuardHome 官方发布 v1.0.3 的 AdGuardHome_linux_arm64.tar.gz（sha256 和官方 checksums.txt 一致）
# 服务脚本、UCI、首启脚本等（files/）：工作流从 ImmortalWrt packages 提交
#   1b1c520da8b5249c6c902e42bf6685c21c5e4d55 的 net/adguardhome/files 原样拷进来
# 安装内容和源里的包相同：/usr/bin/AdGuardHome、init、UCI、capabilities、sysctl、uci-defaults
#
# GPL-3.0-only

include $(TOPDIR)/rules.mk

PKG_NAME:=adguardhome
PKG_VERSION:=1.0.3
PKG_RELEASE:=2

PKG_SOURCE:=AdGuardHome_linux_arm64-v$(PKG_VERSION).tar.gz
PKG_SOURCE_URL:=https://github.com/AdguardTeam/AdGuardHome/releases/download/v$(PKG_VERSION)/
PKG_SOURCE_URL_FILE:=AdGuardHome_linux_arm64.tar.gz
PKG_HASH:=87ccc0d235f4d6b1746ca173d4df9e6badda0a03ff91c499c4bf6d2df78cee45
PKG_BUILD_DIR:=$(BUILD_DIR)/AdGuardHome-bin-$(PKG_VERSION)

PKG_LICENSE:=GPL-3.0-only
PKG_LICENSE_FILES:=LICENSE.txt

include $(INCLUDE_DIR)/package.mk

# 官方程序原样放进固件（自检核对 sha256）
STRIP:=:
RSTRIP:=:

define Package/adguardhome
  SECTION:=net
  CATEGORY:=Network
  TITLE:=Network-wide ads and trackers blocking DNS server (official arm64 build)
  URL:=https://github.com/AdguardTeam/AdGuardHome
  DEPENDS:=@aarch64 +ca-bundle
  USERID:=adguardhome=853:adguardhome=853
endef

define Package/adguardhome/description
  AdGuard Home from the official release (static arm64 binary), with the
  procd init script and UCI configuration of the ImmortalWrt package.
endef

define Package/adguardhome/conffiles
/etc/adguardhome/adguardhome.yaml
/etc/config/adguardhome
endef

define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)
	$(HOST_TAR) -C $(PKG_BUILD_DIR) --strip-components=2 -xzf $(DL_DIR)/$(PKG_SOURCE)
endef

define Build/Compile
endef

define Package/adguardhome/install
	$(INSTALL_DIR) $(1)/usr/bin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/AdGuardHome $(1)/usr/bin/AdGuardHome

	$(INSTALL_DIR) $(1)/etc/capabilities
	$(INSTALL_CONF) ./files/adguardhome.json $(1)/etc/capabilities/adguardhome.json

	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) ./files/adguardhome.conf $(1)/etc/config/adguardhome

	$(INSTALL_DIR) $(1)/etc/init.d
	$(INSTALL_BIN) ./files/adguardhome.init $(1)/etc/init.d/adguardhome

	$(INSTALL_DIR) $(1)/etc/sysctl.d
	$(INSTALL_CONF) ./files/adguardhome.sysctl $(1)/etc/sysctl.d/50-adguardhome.conf

	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_BIN) ./files/adguardhome.defaults $(1)/etc/uci-defaults/adguardhome
	$(INSTALL_BIN) ./files/jrccp-adguardhome-autostart.defaults $(1)/etc/uci-defaults/zz-jrccp-adguardhome-autostart-r2
	$(INSTALL_DIR) $(1)/usr/libexec
	$(INSTALL_BIN) ./files/jrccp-agh-web-status $(1)/usr/libexec/jrccp-agh-web-status
endef

$(eval $(call BuildPackage,adguardhome))
