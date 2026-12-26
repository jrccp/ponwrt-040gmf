import pathlib,sys,re,json
r=pathlib.Path(sys.argv[1]);s=(r/'etc/config/appfilter').read_text(); section=re.search(r'(?ms)^config global global\s*\n(.*?)(?=^config |\Z)',s);assert section
for k,v in [('enable',0),('record_enable',0),('disable_hnat',0),('auto_load_engine',1)]:
 m=re.findall(r'(?m)^\s*option\s+'+k+r'\s+[\'\"]?([01])[\'\"]?\s*$',section.group(1));assert m==[str(v)],(k,m)
assert any((r/'etc/rc.d').glob('S*appfilter'))
assert not any((r/'etc/modules.d').glob('*oaf*'))
a=json.loads((r/'usr/share/rpcd/acl.d/luci-app-oaf.json').read_text())['luci-app-oaf']; rd=set(a['read']['ubus']['appfilter']);wr=set(a['write']['ubus']['appfilter']);assert len(rd)==13 and len(wr)==11 and not rd&wr and 'service_config' not in rd|wr
assert all(not x.startswith(('set_','add_','del_')) and x!='cmd' for x in rd)
ctl=(r/'usr/lib/lua/luci/controller/appfilter.lua').read_text();assert 'authorize_write' in ctl and 'acl_depends' in ctl and '"fwx"' not in ctl
assert not {'file','cgi-io'} & set(a['write'])
model=(r/'usr/lib/lua/luci/model/cbi/appfilter/feature.lua').read_text();view=(r/'usr/lib/lua/luci/view/admin_network/feature.htm').read_text();assert 'm.readonly = true' in model and '405' in model and not any(x in model for x in ['setfilehandler','os.execute','meta.file','tar -']);assert 'class_list' in view and 'loadFeatureInfo();' in view and 'name="upload"' not in view;assert 'get_feature_upgrade_status' not in ctl
print('PASS new ROM defaults/autoload/daemon start/ACL/feature upload removed')
