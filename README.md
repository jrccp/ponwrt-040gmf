# ponwrt-040gmf（by jrccp 自用）

Nokia XG-040G-MF：PonWrt（光口可用）+ daed / honk 二选一（内核 BTF）+ AdGuard Home 1.0.2 + IPTV。

- 底包：pbs05/ponwrt `f6977f2`（snapshot-20261116），所有软件源锁定提交（见 `feeds.conf`）
- daed：kenzok8/openwrt-daede（luci-app-daede 1.16.2 + daed 2026.12.10）
- honk：官方发布 v0.1.0-beta.7 的静态 musl 包 + daeuniverse 的服务脚本和 LuCI（见 `packages/README.md`）
- daed、honk 首次开机都不启动，用 `dae-switch daed | honk | off | status` 切换，只能运行一个
- AdGuard Home 首次开机不启动；工作目录在闪存 `/etc/adguardhome/data`，升级保留
- geo 数据：Loyalsoldier 发布版（geosite 完整版 + geoip 只含 cn / private）
- 只编 UBI 版：`nokia_xg-040g-mf-ubi`；固件超过 60 MB 时自动把 honk（再不行 AGH）改成单独安装包
- 产物只放 Actions artifact，不发公开 Release；仓库里没有任何账号、密码、节点

用法：Actions → Build 040GMF PonWrt + daed + honk + AGH → Run workflow（参数保持默认）。

完整说明：《040GMF-PonWrt自编固件-完整编译方案-上游全清单-2026-12-15》。
