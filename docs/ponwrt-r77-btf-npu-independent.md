# PonWrt r77 independent kernel and native acceptance

This branch uses only pbs05/ponwrt commit 22ef18f93797d21144bf9d47aac69e314372ee30
with Linux 6.18.67, r77 xPON core and r15 frontend. The original r77 PON
userspace compatibility patch remains (ponctl r2, LuCI r7). The later
upstream c2dec6dfb81255ba739eec13f186573318316fb8 modifies only FiberHome
DTB recipes, irrelevant to this Nokia device. No OpenONU modules, kernel,
PON source, compiled caches or artifacts are used.

## Actual old PonWrt evidence

Run 51609432487, commit b83c2507636b6c5c46bdf00d3fe1795480b01544, attempt 1.
FIT 59,425,038 bytes, SHA256
e5fe1a58d26012b6442c035c2dd7aac780fac4bfe0bebb5028cbbaf9efc244ab.
FIT CRC32/SHA1 verified for kernel/DTB/rootfs. Exact Image BTF SHA256
6bdf23205198d87f6e65f28689947ade7473e61bf7d00c95fa04b11d16bff26b,
88,324 non-void records. 434/434 APK signatures independently verified
against the actual FIT public keys; all 172 kmod APKs extracted, 240 ELF
files (239 unique), zero structural BTF errors; each of the 214 rootfs
ELF modules byte-matches same-build APK. Native kernel kfunc sets:
nf_conntrack 10, BBRv3 9, nf_flow_table 1, nf_nat 1, all 21 correct.
Unlike the historical OpenONU fault, this old PonWrt firmware did
**not** exhibit a BTF ID offset. Never apply a fabricated numeric fix.

Old actual build config nevertheless enables initramfs and permits BTF
mismatch, and pinned source uses a second kernel link. The new ordinary
sysupgrade-only build retains a single deterministic vmlinux/Image BTF
witness, disables mismatch masking and initramfs/strip relinking,
fails on resolver warnings, binds package stamps and proves the actual
FIT kernel, same-build APKs and all rootfs modules against that witness.
The BBRv3 source is verified against its exact native downstream patch;
the expected 21-function set differs from OpenONU.

The old real FIT and signed GeoSite APK contain native V2Fly 1555
categories without GFW. New independent deterministic merge appends only
GFW from the pinned supplement; 1556 categories, SHA256
25d723c45b291280446f814d13e1bad3b0a75adc74bdf0c25df17b86af850d10.
Original raw category bytes and full native GeoIP 253 categories
(SHA eedb24b3b9fcba27e06b92c0428dab90d9496083091ae4cf39e11387fd99d0e2)
remain intact. Release package and offline geo files must equal real
FIT runtime data; the input supplement does not replace full GeoIP.

Old native Firewall4 had unguarded routed and bridge flowtable rules;
new PonWrt-only minimal patch adds routed IPv4/IPv6 multicast exclusion,
mark protections, TUN/DAE exclusions in routed and bridge candidate
lists, and per-device routed offload fallback, without changing native
FullCone IPv4=1/IPv6=0, hardware/software offload switches. The mark
guard is not proof of all DAE/Honk packet paths or physical VLAN safety.
Native CPU governor remains ondemand, native 500–1200MHz device tree is
preserved; no turbo/crypto/wired-WED overlay is imported. Native
conntrack sysctl helper=1, no max override. The separate PonWrt
conntrack-bridge package is required, unlike OpenONU. Actual staged PON
option BWmap default and AN7583 module xgpon_stock_bwmap=1 remain.
No unimplemented multicast/reopen options imported.

AGH 1.0.3, DAE 2026.12.15, Daede 1.18.0, Honk beta7, USB/IP 0.3.0,
WiFi, three themes, multi-dial, signed same-build optional packages and
existing r77 source tests are retained. Existing Daede/Honk online UI
retained; APK simulations must succeed and never propose kernel,
kmod or vmlinux-btf changes. No external feed/key added or automatically
upgraded. Final real kernel config, rootfs, DTB, APK signatures, module
bytes, feature/firmware lists, image size and release checks are mandatory.

## Independent release ordering

No build occurs on a script-only push. After the successful OpenONU build
and its final artifact audit have been verified, write only
`docs/ponwrt-build-request.json` with the verified
`openonu_run_id`, `openonu_final_audit_run_id` (same run only if the
supplemental audit actually ran in that build). The PonWrt workflow
validates both referenced runs' branch, workflow and success before
starting. No request file exists during preparation, and no new build
is triggered. Same-run-attempt PonWrt caches never share OpenONU tree keys.

Source preparation/dry runs and local tests: BTF synthetic 6/6 and
real legacy 21/21; native gate synthetic 14/14 and fixed real Firewall4
templates 14/14; updater guards staged source shell test 12/12; native
Geo data negative and merged positive checks; workflow YAML and 27 shell
blocks syntax checked. These are not a completed new firmware or
physical NPU/PON/PPPoE/DAE/VLAN acceptance.
