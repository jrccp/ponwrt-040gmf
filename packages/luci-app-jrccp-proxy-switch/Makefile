include $(TOPDIR)/rules.mk

PKG_NAME:=luci-app-jrccp-proxy-switch
PKG_VERSION:=0.1.0
PKG_RELEASE:=1
PKG_LICENSE:=MIT
PKG_LICENSE_FILES:=LICENSE
PKG_MAINTAINER:=jrccp
PKG_BUILD_DIR:=$(BUILD_DIR)/$(PKG_NAME)-$(PKG_VERSION)

include $(INCLUDE_DIR)/package.mk

define Package/luci-app-jrccp-proxy-switch
  SECTION:=luci
  CATEGORY:=LuCI
  SUBMENU:=3. Applications
  TITLE:=JRCCP proxy engine stop and recovery
  DEPENDS:=+luci-base +rpcd +uci +ubus +flock +coreutils-timeout
  MAINTAINER:=jrccp
endef

define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)
	$(CP) ./LICENSE ./src/proxy-switch.c $(PKG_BUILD_DIR)/
endef

define Build/Configure
endef

define Build/Compile
	$(TARGET_CC) $(TARGET_CFLAGS) -std=c99 -Wall -Wextra $(PKG_BUILD_DIR)/proxy-switch.c $(TARGET_LDFLAGS) -o $(PKG_BUILD_DIR)/proxy-switch
endef

define Package/luci-app-jrccp-proxy-switch/install
	$(INSTALL_DIR) $(1)/www $(1)/usr/libexec
	$(CP) ./htdocs/. $(1)/www/
	$(CP) ./root/. $(1)/
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/proxy-switch $(1)/usr/libexec/jrccp-proxy-stop-helper
	chmod 0755 $(1)/usr/libexec/rpcd/jrccp.proxyswitch
endef

$(eval $(call BuildPackage,luci-app-jrccp-proxy-switch))
