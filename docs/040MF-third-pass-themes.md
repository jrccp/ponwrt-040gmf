# 040MF 第三轮主题专项核对（在全量选择验证之后）

- 日期（台北）：2026-12-23 04:11；模型：OpenAI 助手，精确型号/版本未公开，继承超高推理请求，不冒称6.3a。
- 旧发布基座实际配置：Argon 3.2.0-20261124 与 Bootstrap 内置；Vantage 1.3.8-r1 主题/仪表盘及其简中是同批APK，不是预装；原默认Bootstrap，jrccp只在首启版本标签而非全部主题登录/页脚。
- 本次按用户提醒补齐固定公开来源：Argon 3.2.3（jerrykuku/luci-theme-argon@ffddd4c3c27c55031881c7e7906f649206c4ee04）；Vantage 1.4.1（anothaDev/luci-theme-vantage@94995f023d6551c921c34f977f588779fd4d7dde）；上游LuCI Bootstrap仍固定旧稳定基座。新版Argon新增依赖 wget-ssl、coreutils-timeout等都已在原配置中为y；静态htdocs和root目录相比原主题约多64KiB（本地磁盘占用估计，非成品FIT大小），不降低60MiB成品上限。
- Argon与其简中、Bootstrap、全局简中预装；Argon作为新安装的默认主题，升级保留管理员选择。Vantage主题、面板、两个简中包保持同批签名离线APK（实际配置=m），用户明确选择安装和切换，不自动覆盖主题。Vantage没有冒称预装；保留原正式版避免挤爆FIT分区的边界。
- 三款主题实际源文件登录页及页脚添加 build by jrccp；SSH banner同样追加；保留上游作者、任何原许可证及归属。Vantage卸载原生回退Bootstrap逻辑保留。实际源码脚本检查、主题存在性、UCI脚本语法以及Vantage登录JS语法均通过。
- 本地使用此前完整固定的真实PonWrt工作区增量扫描新源。第一次新源检查捕获本地旧Vantage元数据缓存（归档保留上游mtime，1.3.8扫描文件日期更新）；清除仅生成的Vantage metadata后真实重新扫描，确认唯一来源/版本。新正式CI为干净checkout，不沿用旧feed索引。
- 完整新版真实 make defconfig 最终exit 0：37个APP核心（增加Argon/简中/Bootstrap）、23个核心USB WiFi、9个可选APP、10个可选USB WiFi、9个排除项全部按指定y/m/不选；8个来源/版本检查全部通过，包括Argon 3.2.3-r20261222、Vantage主题/仪表盘1.4.1-r1。所有多拨、USB/IP、DAE/Honk/AGH、原功能及唯一UBI板型/BTF/NET_NS/签名要求保持。新实际配置 SHA256 `8bb5439fd32769a1d37607da2937b9eeb66c1849f595d77846d88bba3d663bbe`；packageinfo SHA256 `f076fcfa9ac6e70213bf24df64169b5f3c46a0878a9480e6ab4bcd509603f1aa`。
- CI成品硬验收：真实FIT rootfs内Argon与Bootstrap CSS、登录/页脚文件与jrccp文本、banner、默认配置、简中译文、精确Argon版本；使用同批host ucode语法编译实际Argon源模板（不在runner执行真实网页登录或ubus）；Vantage四个1.4.1-r1 APK同批实际元数据路径与SHA、全部APK签名验收。真正登录和页面渲染须成品刷机后使用实际浏览器，当前未测；没有通过编译或物理验收的虚假声明。
