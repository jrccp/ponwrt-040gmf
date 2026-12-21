# 040GMF / 185 USB 无线网卡底层故障定位与修复构建
- 时间：2026-12-21 台北时间 22:13–22:30
- 分析模型：ChatGPT（当前运行环境未公开精确模型编号与版本，不虚构）
- 实机：Nokia XG-040G-MF (UBI)，PonWrt r0-22ef18f，Linux 6.18.67；PON r72。
- 状态：已实机复现，内核函数追踪确认根因，专项修复编译中；尚未刷机或验收无线网卡。

## 1. 实机证据
- xhci-mtk 1fab0000.usb: supply vbus not found, using dummy regulator；约45ms后 probe with driver xhci-mtk failed with error -22。
- /sys/bus/usb/devices 空、无 USB root hub、设备没有 VID/PID，亦无无线网卡接口。
- USB PHY provider airoha-an7583-usb-phy 已绑定；1fac0000 PHY 下两 USB2、一个 USB3 子PHY均创建；设备树 phys 依次为 USB2、USB2、USB3。
- USB 电源 regulator-usb-5v 状态 enabled，5000000µV；vbus dummy 警告不能独立解释 -22，物理端口实际电压仍未测量。
- 一次正常 sysfs bind 对未绑定、无USB设备的host重试仍返回 Invalid argument，未出现root hub；不是仅开机加载顺序。
- 当前未识别网卡芯片，因此不应盲装 RTL/MTK 等驱动。
- PON线无光、phy_ready=false、xgtc_sync=hunt；未更改 PON 配置、认证、WAN/网络、分区。

## 2. 精确源码链
- 固定 PonWrt：22ef18f93797d21144bf9d47aac69e314372ee30。
- Linux v6.18 USB core hcd.c：usb_phy_roothub_init 后先尝试 PHY_MODE_USB_HOST_SS，失败再 PHY_MODE_USB_HOST；两者失败则在 USB bus 注册之前退出。这与实机日志中没有 root hub 完全一致。
- AN7583 PHY 607-02 patch 的 u3_set_mode 向下调用 phy_set_mode_ext(instance->serdes_phy, mode, submode)。
- 916-phy-airoha-fix-AN7583-USB-SerDes-mode-setup.patch 说明原意是外层和 SCU 底层都接受 USB_HOST/USB_DEVICE/USB_OTG，并在校准前选USB mux；当前文件只有外层PHY变更，头部仍列有 drivers/clk/clk-en7523.c。
- 257-02-v7.5-clk-en7523-Add-support-for-selecting-the-Serdes-port.patch：USB1/USB2 SCU 仍仅接受 DEVICE/DEVICE_SS 等，未接受 HOST。外层 fallback 可以进入，却被底层拒绝为 -EINVAL。
- 因此模式接受逻辑间存在确定的代码不一致，是具体源码缺陷，内核函数追踪已经确认本次失败不是 KBand 校准。
- 上游参考： https://github.com/openwrt/openwrt/commit/27663a017ad8ac6883e11a81015db0c0fc341a9e ，https://github.com/openwrt/openwrt/commit/91a1245ad74b7c2882a53dac3b84ef90abfbc906 ，https://github.com/torvalds/linux/blob/v6.18/drivers/usb/core/hcd.c ，https://github.com/pbs05/ponwrt/blob/22ef18f93797d21144bf9d47aac69e314372ee30/target/linux/airoha/patches-6.18/916-phy-airoha-fix-AN7583-USB-SerDes-mode-setup.patch 。

## 3. 独立修复构建
- 仓库 jrccp/ponwrt-040gmf，分支 040gmf-usb-host-scu-fix-20261221。
- commit 36e513f7e7c46f5b86db6a21614f89fd8be3613a。
- 构建 https://github.com/jrccp/ponwrt-040gmf/actions/runs/50822279737 （已开始）。
- 基于此前核心/离线包构建，补齐SCU USB1/USB2的USB_HOST与USB_OTG接受条件；保留所有其余选择和 PON 驱动 r72。修改原补丁时保留统一diff行数，两个精确匹配断言；最终审计实际内核源中两段USB mux条件和外层模式，记录SHA。
- 不改变 I2C、PON、供电GPIO、认证或分区，不自动刷机。新核心重编后同批 kmod ABI 需核对，旧版离线 kmod 不盲混装。
- 通过 FIT/签名/60MiB/原生BTF/功能与同批APK审计再通知。用户自行升级，保持可回退。
- 升级后先验收 host绑定、两个root hub、USB枚举、VID/PID，然后按实际芯片匹配同构建驱动/固件及 LuCI WiFi；最后IP管理及PON独立回归。

## 4. 原机隔离 tracefs/kretprobe 实证（17条事件）
- 三次 an7583_usb_phy_init 返回0；SCU mode=10 (PHY_MODE_USB_DEVICE_SS) 返回0；USB root PHY init 返回0。
- 首次 USB_HOST_SS：两个 USB2 PHY set_mode 返回0；USB3 PHY set_mode 返回 -95 (EOPNOTSUPP)，root mode -95。
- fallback USB_HOST：两个 USB2 PHY set_mode 返回0；SCU en7581_serdes_phy_set_mode(mode=1) 返回 -22，外层 PHY 返回 -22，root mode -22，usb_add_hcd 返回 -22。
- 这证实现有构建的补丁目标正是实际失败点；USB3校准和供电不是这次 host初始化失败的原因。
- 追踪仅启用独立 jrccp_usbdiag 实例，并使用 trap 自动清理临时事件/实例及按需临时mount；待SSH检查清理结果。
