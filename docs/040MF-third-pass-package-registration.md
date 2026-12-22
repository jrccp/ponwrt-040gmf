# 040MF 第三轮：包注册缺项定位与真实全量配置复验

- 日期（台北）：2026-12-23。
- 分析模型：OpenAI 助手，精确实际型号/版本未公开；继承超高推理请求，不冒称用户请求的6.3a。
- 上一候选 run 51151627735 / job 157973389404 / head `75cdfa4748b605fcd06f6c8d9b5aa6b78eb3f133` 于 .config 生成的严格断言失败。实际最后通过 `CONFIG_PACKAGE_luci-i18n-mwan3-zh-cn=y`，下一个 `CONFIG_PACKAGE_luci-app-jrccp-multidial=y` 未成立。还未开始固件编译。
- 同一运行前置测试真实通过：19:44:35 UTC 的实际 IPv4 TCP / USB/IP 0x0111 多设备协议夹具；19:44:36 的真实 Linux netns 隔离；19:44:43 的真实 nft IPv4源、入口与目的/路由客户端/重叠网段/错误端口/选择撤销/reload fail closed；多拨原RPC/UI及MWAN3 hotplug实际生成门控均通过。真实物理设备与运营商多拨未测。
- 根因：固定的 PonWrt [include/scan.mk](https://github.com/pbs05/ponwrt/blob/22ef18f93797d21144bf9d47aac69e314372ee30/include/scan.mk) 在Makefile文本筛选时需要 `call (Build/DefaultTargets|BuildPackage|BuildContainer|BuildCompose|KernelPackage)`。原231多拨Makefile仅include luci.mk、没有匹配文本，元数据扫描完全跳过。用相同正则确认旧Makefile不匹配、新配方匹配；实际OpenWrt `make -r DUMP=1` 输出新包名、版本0.1.0-r2和所有原依赖、MWAN3及ip-full。
- 修复：使用显式 BuildPackage recipe（与x86项目同一方式），安装路径及版本/原功能不变，保留许可证；来源指向 package/wood/luci-app-jrccp-multidial/Makefile。确定性地移除官方已替换AGH的竞争生成链接，保护原官方AGH payload。配置门槛完整保留，只增强失败时所有缺项诊断及保存 .config/.packageinfo，不发布失败镜像。
- 完整本地复验：从精确提交下载 PonWrt 主源码22ef18f、全部9个feeds以及OAF固定源码（未替换发行版/内核）。本地隔离解包官方GNU awk、ncurses开发头、rsync等真实工具；宿主前置检查全部通过，不跳过。构建前源码准备、多拨RPC/UI与MWAN3门控重新通过。完成2071个feed链接、2423个Makefile扫描元数据、原版 make defconfig 完整流程，最终exit 0。所有34个APP核心、23个WiFi核心、9个APP可选、10个USB WiFi可选、7个禁止选择断言全部按原值通过；5个固定包来源及版本断言通过。
- 实际 `CONFIG_PACKAGE_luci-app-jrccp-multidial=y`、`kmod-macvlan`、`ppp`、`ppp-mod-pppoe`、`luci-proto-ppp`、`mwan3`、`luci-app-mwan3` 和 `iptables-nft` / `ip6tables-nft` 都为=y。原USB/IP、DAE/Daede/Honk、AGH、USB WiFi保持，OAF、Vantage、额外组播和USB WiFi为同批可选。实际唯一profile Nokia XG-040G-MF UBI，NET_NS、BTF、内核原生DAE BTF配置、签名均符合。
- 本地诊断生成 .config SHA256 `833b3d922f1217b62a0d4dc82eb401f6c9e2a97a08b9dbc480853b8d40c7dd2a`，.packageinfo SHA256 `d4e45bc99d54788671723d89584132f5da168ef149fcf6fab230c11e192b28f2`。配置仍有上游已有qt5、DAE Kconfig以及可选OAF递归依赖诊断；与上一轮所见相同，实际求解退出0、严格断言全部成功；未宣称无警告，也未降低任何门槛。此为真实构建配置验证，不是成品镜像或实机验收。
- 本候选仍以完整固件的60MiB限制、实际FIT/UBI rootfs、AArch64实际二进制、内核ABI与APK签名验收为准；不得提前发布成品。185GPON线路和设备未改动。
