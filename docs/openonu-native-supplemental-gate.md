# Native OpenONU AN7583 supplementary executable acceptance

This is a separate native-only verification gate, not another firmware variant.
The already running OpenONU build at commit `e5002a726cce270c2339fc29db89bee2ee188912` is immutable.
Do not cancel or restart it merely to add the inspection. After the completed
candidate passes the original release gates, run `audit-openonu-040mf-final.yml`
by committing only `docs/openonu-audit-request.json` with the exact successful
OpenONU run ID, run attempt and build head SHA. This dedicated workflow does
not compile, publish, or flash; it restores only the original run-attempt
cache, downloads and verifies the exact candidate, and compares cached
ordinary kernel Image byte-for-byte with the actual decompressed FIT before
using its kernel config. No cached configuration is accepted on its own.

`audit-openonu-040-native.py` requires the actual extracted FIT rootfs,
installed package manifest, matching actual kernel configuration and FIT DTB.
Return 0 only when all evidence passes, 1 for failed evidence, 2 for
incomplete kernel/DTB evidence. The future regular OpenONU workflow runs it
before uploading a candidate and exports the actual kernel configuration
and supplemental evidence. Source preflight verifies native PON RX-overrun
default and executes the self-contained positive/negative regression.

Checklist: native Airoha CPU frequency/temperature/watchdog/ARMv8 crypto,
NPU/PPE/DSA/EN8811H, actual FullCone/NAT/conntrack/bridge modules and
firewall4 native default/fallback/mark/multicast templates, six native
conntrack sysctl values, Boost off, native PON default and multicast/boot
options, all core USB Wi-Fi modules and corresponding named firmware.
The exact bridge conntrack module belongs to kmod-nft-bridge in the pinned
tree, not a standalone invented package. Existing original BTF, APK
signature/ABI, USB/IP, AGH, DAE/Honk update, theme, Geo and image-size
gates remain in force. Neither this gate nor a successful compile proves
physical PPE hardware offload, optical registration, PPPoE or live proxy
coexistence; these require authorized device tests.

Validation: self-contained 10/10 CLI regression; separately 10/10 with
four real firewall4 files obtained from pinned upstream 3722eadc plus six
actual native OpenONU patches. Missing evidence, missing modules/firmware,
fake commented rules, unguarded bridge flow, duplicate policy, disabled NPU
and wrong DTB phandle correctly reject. New workflow YAML and every shell
block were parsed/syntax checked. No PonWrt source, cache or workflow changed.
