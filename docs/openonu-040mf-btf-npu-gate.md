# OpenONU 040MF LTS — kernel/BTF and NPU release gate

Independent from the PonWrt branch. OpenONU source revision
`3382c1d48cdbc25c2eb84fd86a4d7ba9f71a0ca9`, upstream Linux 6.18.66, Nokia
XG-040G-MF UBI only. Preserve native xPON stack r73/frontend r14 and all
previous feature/security gates. No flashing or automatic production changes.

## Known failing release

Two existing in-tree kfunc modules, `nf_conntrack.ko` and `tcp_bbr.ko`, had
valid ELF architecture, package signatures and kernel vermagic, but the
18 stored BTF IDs were two below the corresponding actual function IDs
when interpreted with the final running vmlinux BTF. Several IDs resolve to
DECL_TAG, PTR or FUNC_PROTO rather than FUNC. Runtime tracing confirmed
`register_btf_kfunc_id_set()` returned -EINVAL after the BTF module
notifier had succeeded. Consequences: conntrack/NAT/flow-table modules
failed to load; firewall4 could not create rules, and Airoha PPE/NPU
did not attach to a flow-table callback. This is a final kernel/module
BTF coherence failure, not a missing UI checkbox or firmware binary.

## Revised build and release conditions

* Clean independent source/build tree per workflow run attempt; never
  reuse another build's kernel, package or BTF objects. Retain immutable
  downloaded source archives only. Do not mix PonWrt modules.
* Produce the ordinary sysupgrade kernel and modules on one BTF base;
  prevent later unrelated image links from changing that base. Use
  deterministic BTF encoding and fail on resolver errors. Do not bypass
  BTF verification, patch numeric IDs by hand, or disable BTF modules.
* Bind kernel packaging stamps and release witnesses to the actual
  vmlinux .BTF SHA256. Validate split BTF references and named kfunc sets
  from actual ELF inputs and packaged modules; verify the actual FIT
  decompressed kernel contains the exact base. Require matching embedded
  and same-build signed kmod APK bytes. Reject invalid or ambiguous IDs.
* Restore required native V2Ray GeoSite coverage without replacing the old
  domain catalog: append only missing required categories from the
  already pinned and verified public supplement; keep full native GeoIP.
  Require final rootfs and signed geosite APK payload to match the
  deterministic merge. The public regression set includes GFW, CN,
  GEOLOCATION-!CN, YOUTUBE, STEAM/STEAM@CN, EPICGAMES and CATEGORY-SPEEDTEST.
* Keep all previous device identity, stock BWmap, image size, signature,
  kernel ABI, XML/ACL/menu, USB/IP, multi-dial, service opt-in, Argon,
  Bootstrap and Vantage checks. No private configurations, subscriptions
  or credentials are embedded.

## Native app frontend / online update boundary

Daede is the DAE frontend; Honk is a separate proxy engine with its own
native/Doona interfaces and existing LuCI update page. No duplicate update
UI is introduced. Preserve native geo update scripts, online index and
version checks, and opt-in service state. The two existing application
package upgrade executors now refuse a failed simulation or a transaction
that proposes a kernel, kmod or BTF package change. Five command-output
regression cases (permitted app vs forbidden kernel/kmod/BTF) pass.

The upstream DAEuniverse signed 25.12 **application-only** architecture
feed is documented at https://openwrt.daeuniverse.org/ and
https://github.com/daeuniverse/openwrt-packages. This custom SNAPSHOT kernel
must not consume the vendor's separate kmods/vmlinux BTF repository.
Compatible online app packages and configuration-retention behavior still
require verification on the rebuilt target; no auto trust-key/feed change,
external kernel substitution, or automatic application upgrade is performed
by this firmware build. Native AGH configuration/rule update UI remains.

Honk beta7 is the previously tested embedded official ARM64 stock-full
binary, exact archive/executable SHA checked. The official beta8 release
asset is about 6.12 MB larger compressed; keep known compatible embedded
core to protect the 60 MiB image limit and use compatible opt-in application
updates separately, rather than changing proxy core during kernel repair.

## Physical acceptance after a user-authorized upgrade

On an isolated target, verify current kernel/identity, modules actually
load, `fw4 check` succeeds, nftables rule tables exist, and no unexpected
log errors. With hardware flow offload selected and an eligible routed
LAN flow, verify real PPE binding and npu_attached/CPU/throughput, not
only firmware-loaded status. Repeat local LAN1 iperf3 both directions.
PON light/registration and PPPoE are separate tests; do not claim
success without the real optical/OLT path. Do not enable conflicting
proxy, QoS, hardware offload or firewall bypass policies as a shortcut.

The offline gate does not constitute a physical NPU/PON acceptance or
permission to flash. Do not publish an artifact that fails any gate.
