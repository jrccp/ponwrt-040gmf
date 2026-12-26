#!/usr/bin/env python3
"""Backport only upstream Vantage #343; version the changed app and translation."""
from pathlib import Path
import hashlib,subprocess,sys
root=Path(sys.argv[1]);app=root/'feeds/vantage/luci-app-vantage'
backend=app/'root/usr/share/rpcd/ucode/luci.vantage'
mf=app/'Makefile'
PIN='94995f023d6551c921c34f977f588779fd4d7dde'
BEFORE='075f861a579bd1511852b210e788f44aafc5b78cfc5e55b4eb5194677b4c7a52'
AFTER='21630b1d9b08338bf7e8d6d654ee322941e87af4d610628f9ffad4661be6fd6e'
assert subprocess.check_output(['git','-C',str(app.parent),'rev-parse','HEAD'],text=True).strip()==PIN
data=backend.read_bytes()
assert hashlib.sha256(data).hexdigest()==BEFORE,('unexpected cached Vantage backend',backend)
old=b"\t\t\tlet reply = connect()?.call('network.wireless', 'status');\n"
new=b"\t\t\t// rpcd keeps this VM alive across dashboard polls.\n\t\t\tconst conn = connect();\n\t\t\tlet reply = conn?.call('network.wireless', 'status');\n\t\t\tconn?.disconnect();\n\n"
assert data.count(old)==1
fixed=data.replace(old,new,1)
assert hashlib.sha256(fixed).hexdigest()==AFTER,'not exact upstream fixed RPC backend blob'
version=mf.read_text()
assert version.count('PKG_VERSION:=1.4.1\nPKG_RELEASE:=1\n')==1
assert 'PKG_PO_VERSION:=$(PKG_VERSION)-r$(PKG_RELEASE)' in version
theme=app.parent/'luci-theme-vantage/Makefile'
assert 'PKG_VERSION:=1.4.1\nPKG_RELEASE:=1\n' in theme.read_text()
backend.write_bytes(fixed)
mf.write_text(version.replace('PKG_VERSION:=1.4.1\nPKG_RELEASE:=1\n','PKG_VERSION:=1.4.1\nPKG_RELEASE:=3\n',1))
print('PASS exact upstream Vantage 5cd698786d6ea05954f37c52282dac779933b460 backend SHA',AFTER,'app and translation r3; theme remains r1')
