#
# by wood 自用：honk（daeuniverse 官方静态 musl 版，不从源码编）
#
# 程序：honk 官方发布 v0.1.0-beta.8 的 aarch64 musl「stock-full」包
#   stock = 系统分配器（官方说明：小设备内存峰值更低）；full = Clash API + 原生 API + 内置 doona 网页
#   静态链接，不依赖 libstdc++；下载后按 PKG_HASH 校验
# 服务脚本、UCI、首启脚本、默认 config.dae：原样取自 daeuniverse/openwrt-packages
#   提交 e28378fe188d5b4edfc1d4be2e5f933df3396789 的 honk/files/
# 和 daeuniverse 官方包的区别：程序来源（官方发布的静态包 vs 源码编）；不依赖 vmlinux-btf
#   （本固件内核自带 BTF）、不依赖 libstdcpp（静态链接）
#
# GPL-3.0-only（honk）；files/ 下各文件保留原许可

include $(TOPDIR)/rules.mk

PKG_NAME:=honk
PKG_VERSION:=0.1.0_beta8
PKG_RELEASE:=1

HONK_TAG:=v0.1.0-beta.8
HONK_ASSET:=honk-core-$(HONK_TAG)-aarch64-unknown-linux-musl-stock-full

PKG_SOURCE:=$(HONK_ASSET).tar.gz
PKG_SOURCE_URL:=https://github.com/daeuniverse/honk/releases/download/$(HONK_TAG)/
PKG_HASH:=909c6fd94bc4b6456638671cc824fe78c40536e3e9a31d7544ecb327abd4b2b8
PKG_BUILD_DIR:=$(BUILD_DIR)/$(HONK_ASSET)

PKG_LICENSE:=GPL-3.0-only
PKG_LICENSE_FILES:=LICENSE

include $(INCLUDE_DIR)/package.mk

# 官方包已经 strip 过；不再 strip，保证固件里的 honk-core 和官方文件逐字节相同（自检会核对 sha256）
STRIP:=:
RSTRIP:=:

define Package/honk
  SECTION:=net
  CATEGORY:=Network
  SUBMENU:=Web Servers/Proxies
  TITLE:=honk eBPF transparent proxy (official static musl build)
  URL:=https://github.com/daeuniverse/honk
  DEPENDS:=@aarch64 +kmod-veth +kmod-sched-core +kmod-sched-bpf \
	   +kmod-nft-core +kmod-nft-queue +kmod-nfnetlink-queue \
	   +kmod-nf-conntrack +v2ray-geoip +v2ray-geosite
endef

define Package/honk/description
 honk-core from the official honk release (static musl, system allocator,
 Clash API + native API + embedded doona UI), with the procd init script and
 UCI configuration of the daeuniverse OpenWrt package. Needs kernel BTF
 (/sys/kernel/btf/vmlinux) and Linux 6.12+.
endef

define Build/Compile
endef

define Package/honk/conffiles
/etc/config/honk
/etc/honk/config.dae
endef

# 和 daeuniverse 官方包相同：apk 替换未改过的 /etc/config/honk 之前，先存下开机设置
define Package/honk/preinst
#!/bin/sh
[ -z "$${IPKG_INSTROOT}" ] || exit 0
enabled="$$(uci -q get honk.config.enabled)"
[ -z "$$enabled" ] || echo "$$enabled" > /tmp/honk-autostart
exit 0
endef

define Package/honk/postinst
#!/bin/sh
[ -z "$${IPKG_INSTROOT}" ] || exit 0
# default_postinst executes before this hook, so undo its automatic rc.d link.
# A fresh install stays disabled; an upgrade preserves explicit permission,
# but the init script refuses all package-operation starts.
if [ "$${PKG_UPGRADE:-0}" != 1 ]; then
	uci -q set honk.config.enabled=0 || exit 1
	uci commit honk || exit 1
fi
case "$$(uci -q get honk.config.enabled)" in
1|on|true|yes|enabled) : ;;
*) /etc/init.d/honk disable || exit 1 ;;
esac
exit 0
endef

define Package/honk/install
	$(INSTALL_DIR) $(1)/usr/bin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/honk-core $(1)/usr/bin/honk-core
	$(INSTALL_DIR) $(1)/usr/share/licenses/honk
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/LICENSE $(1)/usr/share/licenses/honk/LICENSE
	$(INSTALL_DIR) $(1)/etc/init.d
	$(INSTALL_BIN) ./files/honk.init $(1)/etc/init.d/honk
	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) ./files/honk.config $(1)/etc/config/honk
	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_BIN) ./files/honk.uci-defaults $(1)/etc/uci-defaults/90-honk-autostart
	$(INSTALL_DIR) $(1)/etc/honk
	$(INSTALL_CONF) ./files/config.dae $(1)/etc/honk/config.dae
	$(INSTALL_DIR) $(1)/lib/upgrade/keep.d
	printf '%s\n' '/etc/honk/data/' > $(1)/lib/upgrade/keep.d/honk
	# honk 先在 /usr/share/honk 找 geo 数据：链到 /usr/share/v2ray（和 daed 共用 Loyalsoldier 数据）
	$(INSTALL_DIR) $(1)/usr/share/honk
	$(LN) ../v2ray/geoip.dat $(1)/usr/share/honk/geoip.dat
	$(LN) ../v2ray/geosite.dat $(1)/usr/share/honk/geosite.dat
endef

$(eval $(call BuildPackage,honk))
