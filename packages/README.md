# packages/（工作流编译时拷到 openwrt/package/wood/）

| 目录 | 来源 | 说明 |
|---|---|---|
| `honk/` | `Makefile` 自写；`files/` 原样取自 https://github.com/daeuniverse/openwrt-packages 提交 `2feceaca37f9f54754a95a574a86220f508854ac` 的 `honk/files/` | 程序用 honk 官方发布 v0.1.0-beta.7 的 `honk-core-v0.1.0-beta.7-aarch64-unknown-linux-musl-stock-full.tar.gz`（sha256 `56edb7a721a843e5f447fbfaaa7c119526bcb247fc982b59d8d3033b1a8b3f03`，和官方 SHA256SUMS 一致），解开后 `honk-core` 的 sha256 是 `10938a3f3602cafb71258429ae42a87fca3165258ce38b03f3624e0641ce2d9f` |
| `luci-app-honk/` | 同一提交拷贝，只在 `Makefile` 里加了固定版本号 `PKG_VERSION:=20261125`（拷到别的源码树里 luci.mk 算不出版本） | LuCI：服务 → honk |
| `luci-lib-daeuniverse/` | 同上（同样只加了固定版本号） | luci-app-honk 用的公共页面和中文翻译 |

升级 honk：改 `honk/Makefile` 里的 `HONK_TAG`、`PKG_VERSION`、`PKG_HASH`（取官方发布页的 SHA256SUMS），`scripts/check-build.sh` 里的 `HONK_CORE_SHA256` 一起改；`files/` 和两个 LuCI 包按 daeuniverse 新提交重新拷贝。
