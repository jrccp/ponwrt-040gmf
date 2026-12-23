#!/usr/bin/env python3
"""Independent board/source verification; native OpenONU behavior is not identical to community r77."""
from pathlib import Path
import sys
r=Path(sys.argv[1])
def require(path, *markers):
    text=(r/path).read_text()
    for marker in markers:
        assert marker in text,(path,marker)
    print('PASS',path)
    return text
require('target/linux/generic/kernel-6.18','LINUX_VERSION-6.18 = .66','ec20b4abccab56c0656ae93aa869d650b3436edb6a88cf557b66fb44911811a9')
require('target/linux/airoha/dts/an7583-nokia_xg-040g-mf-ubi.dts','model = "Nokia XG-040G-MF (UBI)"','"nokia,xg-040g-mf-ubi"')
require('target/linux/airoha/dts/an758x-nokia_xg-040g-ubi-parts.dtsi','volname = "fit"','volname = "bosa"','volname = "ri"','volname = "fip"','volname = "ubootenv2"')
require('target/linux/airoha/an7583/base-files/lib/upgrade/platform.sh','airoha_require_ubi_layout bosa ri && fit_do_upgrade','nokia,xg-040g-mf-ubi','REQUIRE_IMAGE_METADATA=1')
require('target/linux/airoha/image/an7583.mk','define Device/nokia_xg-040g-mf-ubi','DEVICE_DTS := an7583-nokia_xg-040g-mf-ubi','IMAGE/sysupgrade.itb := append-kernel')
require('package/pon/airoha-xpon/Makefile','PKG_RELEASE:=73')
require('package/pon/airoha-pon-frontends/Makefile','PKG_RELEASE:=14')
require('package/pon/airoha-ponctl/Makefile','PKG_RELEASE:=4')
require('package/pon/luci-app-pon/Makefile','PKG_RELEASE:=6')
require('package/pon/airoha-xpon/src/airoha-xpon-xgpon.c','static int xgpon_stock_bwmap = -1;','module_param(xgpon_stock_bwmap, int, 0644);','"airoha,an7583-xpon-mac"','AIROHA_XGPON_BWM_CHK_CTRL_STOCK')
require('package/pon/airoha-xpon/src/airoha-xpon-ploam.c','if (alloc_id == xpon->onu_id)\n\t\treturn airoha_xpon_send_ack','AIROHA_XGPON_PLOAM_ACK_OK','usleep_range(250, 400)','AIROHA_XGPON_TX_SYNC_READY')
require('package/pon/airoha-ponctl/files/pon.init','/sys/class/net/$device/xpon/xgpon_stock_bwmap','/sys/module/airoha_xpon/parameters/xgpon_stock_bwmap')
require('package/pon/luci-app-pon/htdocs/luci-static/resources/view/pon/config.js','xgpon_stock_bwmap')
print('OpenONU native r73/r14, r4 ponctl/r6 LuCI; stock-BWmap default auto AN7583 plus module fallback; not community r77 and no hardware registration claim.')
