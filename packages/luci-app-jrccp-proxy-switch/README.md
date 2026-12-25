# JRCCP proxy stop / switch (0.1.0-r1)

Menu: 服务 → 代理核心切换. This package never starts a proxy or changes UCI,
autostart, routing, DNS, firewall, or the other engine. A normal stop invokes
the existing init service; force is available when the target still has a matching process or a known
procd registration. The separately confirmed force RPC repeats normal stop,
removes only this target procd registration if necessary, verifies absence,
and uses Linux pidfd TERM then KILL if needed.
No killall or numerical PID signal fallback. Legacy daed is observed, not
killed. A deleted original executable is accepted only with matching
daemon arguments. Missing components and unknown states fail closed.

The shared lifetime lock is read (never removed); residual daens/dae0 and
MWAN3 active markers prevent the UI from giving switch-ready indication.
This is a necessary readiness check, not proof that all kernel hooks have
been cleaned; if forced termination leaves residual state, use upstream
service diagnostics or a scheduled reboot, not blind firewall/BPF wipes.
Keep the original service's enable/autostart settings unchanged; they are
displayed independently. A future boot/reload can start it again if enabled.

Separate restore action: `恢复直连硬件加速` calls only the fixed
`/usr/libexec/jrccp-proxy-offload restore` helper, after the stop-readiness
check and a present `/var/run/jrccp-proxy-policy.active` marker. The helper
independently verifies both cores and owns the firewall policy/locking.
A successful exit plus marker absence and fresh ready status are required;
otherwise status remains unconfirmed. The plugin never directly changes
nft/firewall/UCI, and stopping a core never restores offload automatically.
The displayed marker state describes policy, not measured NPU acceleration.

Source regression: python3 tests/test_proxy_switch.py; node --check
htdocs/luci-static/resources/view/jrccp-proxy-switch/index.js; sh -n
root/usr/libexec/rpcd/jrccp.proxyswitch. No live router tested here.
