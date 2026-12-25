#!/usr/bin/env python3
"""Apply only official 25.12.7 missing DNS security patches to pinned OpenONU."""
from pathlib import Path
import hashlib,sys,urllib.request
root=Path(sys.argv[1])
base=root/'package/network/services/dnsmasq'
official='9b2171e9c4934faed2e074f9075c26686b55b505'
patches='''016-Fix-race-in-TCP-process-to-parent-pipe.patch 463be0d3a72c4ab3c205e291df1267ce4a98a1fe
017-Fix-use-after-free-in-relay_upstream6.patch 4d29231618bf6e8627211209a3b46e9e8acdeb2f
018-Fix-use-after-free-in-send_ra_alias-for-large-router.patch 47f1c0478a3268bfa61dc436de21f8978a0442d0
019-connect-UDP-sockets-to-upstream-DNS-servers-to-mitig.patch 4f77300802e78d27f143621778c89650399dc1cc
020-Fix-possible-DNSSEC-bypass-in-prove_non_existence_ns.patch f1bac09146df0e52695b2a810574ba7ff89107e0
021-Fix-OOB-read-in-find-SOA-attacker-controlled-minTTL.patch c9d8ca4541f8dd73dfdaa891c30d38776166f40d
022-Fix-possible-infinite-loop-to-dhcpv6-tag-handling.patch a65b3cb300045778f8ffb3a40f502fb5ded4ac2f
023-Fix-1-byte-OOB-read-in-edns0.patch 5ae69ec18088d442219ea956de8ffcc058a55126
024-Fix-UDP-upstream-socket-bind-before-connect.patch 26677557f996f62d104b37b85c47bf37bb7f46cc
025-Use-sendto-for-the-shared-server-sockets-again.patch eca710d73e0c7326de02ca75d3ebc9b377ed7188
026-Check-the-SOA-numeric-fields-against-RDLENGTH.patch b83adc75b0069e543976a0368cc3ec046e2e6944
027-Drop-DHCPv6-relay-messages-multiple-encaps.patch 8a889a3b96a8e838839f25adc8573daefa774ff5
028-Fix-DHCP-name-match-DHCP.patch ffdf3318d65845554bdfde49df9b96b4cc44b806
029-Fix-OOB-1-byte-heap-OOB-read-on-DHCPv6-hostname-code.patch dd2112d71a0f48e147dc18873bc23d98b74c28d8
030-Fix-heap-OOB-write-in-relay_upstream4.patch 93d2b2b4daa8ace201ef1b83cf200a6d92a50756
031-Fix-DNSSEC-validation-bypass-in-prove_non_existence.patch 880b0ab33f4c7d7e7545a2e4fd4ed582358c93c1
032-Only-pre-qualify-some-CNAMEs-from-a-DNAME.patch 1296169560db54426e32e81b99e15d55ee008019
033-Two-fixes-for-NSEC3-DNSSEC-validation.patch f387674021c62753808412e7766f3852304f8a92
034-Fix-DNSSEC-validation-for-next_closest_encloser.patch 550ce0a12f59ff90f2fcc14cf4d3b63f812b8260
035-Fix-two-byte-heap-OOB-write-in-querystr.patch c29352b1bcf23d3c0eb67e70bb3023c57c9fc84b
036-Read-errors-on-the-UDP-sockets-to-upstream-servers.patch b05edee11f1daf4b9c7c2131f02319da7190386f'''.splitlines()
assert len(patches)==21
p=base/'Makefile'
s=p.read_text()
assert 'PKG_UPSTREAM_VERSION:=2.93' in s and 'PKG_HASH:=0c00d4e5c97c8306e5fb932b348b34269c9c29a0e7df0e8e82958b407092bc19' in s
assert s.count('PKG_RELEASE:=17\n')==1
for row in patches:
    name,expected=row.split()
    path=base/'patches'/name
    assert not path.exists(),path
    url=f'https://raw.githubusercontent.com/openwrt/openwrt/{official}/package/network/services/dnsmasq/patches/{name}'
    with urllib.request.urlopen(url,timeout=30) as response:
        data=response.read()
    assert hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()==expected,name
    path.write_bytes(data)
    print('PASS official pinned DNS security backport',name,expected)
p.write_text(s.replace('PKG_RELEASE:=17\n','PKG_RELEASE:=18\n'))
print('PASS dnsmasq native recipe 2.93-r18; native patches unchanged')
