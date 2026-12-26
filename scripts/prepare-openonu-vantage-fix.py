#!/usr/bin/env python3
"""Exact upstream Vantage #343 disconnect backport, no ACL or other package changes."""
import hashlib, pathlib, subprocess, sys
root=pathlib.Path(sys.argv[1]).resolve()
feed=root/'feeds/vantage'
assert subprocess.check_output(['git','-C',str(feed),'rev-parse','HEAD'],text=True).strip()=='94995f023d6551c921c34f977f588779fd4d7dde'
p=feed/'luci-app-vantage/root/usr/share/rpcd/ucode/luci.vantage'
m=feed/'luci-app-vantage/Makefile'
data=p.read_bytes(); old="\t\t\tlet reply = connect()?.call('network.wireless', 'status');\n".encode(); new="\t\t\t// rpcd keeps this VM alive across dashboard polls.\n\t\t\tconst conn = connect();\n\t\t\tlet reply = conn?.call('network.wireless', 'status');\n\t\t\tconn?.disconnect();\n\n".encode()
assert hashlib.sha256(data).hexdigest()=='075f861a579bd1511852b210e788f44aafc5b78cfc5e55b4eb5194677b4c7a52'
assert data.count(old)==1
fixed=data.replace(old,new,1)
assert hashlib.sha256(fixed).hexdigest()=='21630b1d9b08338bf7e8d6d654ee322941e87af4d610628f9ffad4661be6fd6e'
recipe=m.read_text()
assert recipe.count('PKG_VERSION:=1.4.1\n')==1 and recipe.count('PKG_RELEASE:=1\n')==1
assert 'PKG_PO_VERSION:=$(PKG_VERSION)-r$(PKG_RELEASE)' in recipe
p.write_bytes(fixed)
m.write_text(recipe.replace('PKG_RELEASE:=1\n','PKG_RELEASE:=3\n',1))
print('PASS exact backport of Vantage upstream 5cd698786d6ea05954f37c52282dac779933b460; only app and its translation version 1.4.1-r3')
