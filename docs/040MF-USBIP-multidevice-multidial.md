# XG-040G-MF 多端口 USB/IP + 按需多拨整合预审

- 日期（台北）：2026-12-23。
- 分析模型：OpenAI 助手，精确模型型号未公开；请求超高推理。用户指定 6.3a 未获运行环境支持，不冒称。
- 基础：已发布 040GMF-formal-20261222 的构建提交 97b2e32d426833a47a19d9b3e9a5b2d68c6b4308；PonWrt 22ef18f，Linux 6.18.67、UBI、原 PON 驱动与 USB SCU 修复保留。现有 MF 无受支持的 GPON 模式；不承诺本候选解决纯 GPON 注册。
- 旧固件 USB/IP 单设备、管理 LAN 白名单；231 r3 跨路由网段仍只有一套授权。直接使用原生 usbipd 与所有客户源 CIDR 的并集，会导致任一已允许客户访问其它导出设备。多设备必须以设备为单位过滤 DEVLIST/IMPORT，不是只换 Web 页面。
- 新版 USB/IP 架构及操作详见 packages/luci-app-usbip-control/README.md。服务总启停、独立授权/释放、15/30/60/120分钟可选时长、按设备真实路径/状态、多个 CIDR/明确入口及目标，原生 USB/IP 保留兼容协议，原生 usbipd 私有 netns，履约状态和实际授权双重校验。打印/图像设备白名单，不误共享存储/网卡及未知设备；单纯源 IP 并不是身份认证。
- 多拨沿用原用户仓库 231 公开版本 94e565c18c76c97f1fb49e74c84be8ba1eb7b150，修改为 IPv4 附加 PPPoE 1至8会话、独立路由表500、MWAN3 2.12.5 nft provider。所有接口默认 disabled；主 WAN 需要真实有效桥接外以太网/PON VLAN 及唯一 WAN 防火墙区域，必须运营商允许多会话。无需修改现网；负载均衡需另行确认配置，DAE/Honk 与 MWAN3 禁止同时运行并加共享锁。单连接带宽叠加和多拨 IPv6-PD 不宣称支持。
- 本地实际验证：C host production/test 两种构建，-Werror；实际 TCP + USB/IP 0x0111 协议夹具，两个客户端各自设备 DEVLIST/IMPORT、并发、精确撤销、busid 复用、过期、无效策略、心跳、网关强杀全部通过。这里 USB 端点为模拟器，不等于真实 USB 传输。LuCI 模拟事件通过，可独立控制第二设备/精准撤销，不打开不可共享设备；backend 状态测试和 r3 路由固定/信任校验、多网段测试通过。固定上游多拨源码 + MWAN3/DAE/Honk 源文件适配与原包 RPC/UI 测试通过。
- 未完成/构建硬门槛：真正 Linux netns 隔离原生模拟后端和真实 nft ACL 由 CI 在有权限 Linux 中运行；必须通过后才编译。镜像必须通过 60MiB 上限、FIT/UBI 板型、内核 BTF/NET_NS、实际根文件系统版本/权限/启动默认、包清单、APK 签名/同 ABI、官方 AGH 原始二进制比对。不降低原有门槛。实际 MF 两 USB 设备的供电、枚举、USBAnywhere 与打印/重插/拔插、路由真实 VLAN、运营商多拨仍未实机验收。
