# packages/（工作流编译时拷到 openwrt/package/wood/）

| 目录 | 来源 | 说明 |
|---|---|---|
| `honk/` | `Makefile` 自写；`files/` 原样取自 https://github.com/daeuniverse/openwrt-packages 提交 `e28378fe188d5b4edfc1d4be2e5f933df3396789` 的 `honk/files/` | 程序用 honk 官方发布 v0.1.0-beta.8 的 `honk-core-v0.1.0-beta.8-aarch64-unknown-linux-musl-stock-full.tar.gz`（sha256 `909c6fd94bc4b6456638671cc824fe78c40536e3e9a31d7544ecb327abd4b2b8`，和官方 SHA256SUMS 一致），解开后 `honk-core` 的 sha256 是 `a8d0bfbb801fc178ba283bcafddf37743fbaae0772ad539c24bef712ee89ad3c` |
| `luci-app-honk/` | 同一提交拷贝，只在 `Makefile` 里加了固定版本号 `PKG_VERSION:=20261125`（拷到别的源码树里 luci.mk 算不出版本） | LuCI：服务 → honk |
| `luci-lib-daeuniverse/` | 同上（同样只加了固定版本号） | luci-app-honk 用的公共页面和中文翻译 |

升级 honk：改 `honk/Makefile` 里的 `HONK_TAG`、`PKG_VERSION`、`PKG_HASH`（取官方发布页的 SHA256SUMS），`scripts/check-build.sh` 里的 `HONK_CORE_SHA256` 一起改；`files/` 和两个 LuCI 包按 daeuniverse 新提交重新拷贝。
