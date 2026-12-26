import pathlib,re,json,sys
r=pathlib.Path(sys.argv[1]);p=r/'luasrc/model/cbi/appfilter/feature.lua';assert 'http.setfilehandler' in p.read_text();p.write_text('''-- R4: display the complete offline library; risky legacy archive upload is not installed.
local http = luci.http
local m = Map("appfilter", translate("App Feature Library"), translate("The App feature library is used to describe the packet protocol of applications, including port, domain, and Layer7 payload. It is the core of the DPI engine and affects the effectiveness of OAF."))
local s = m:section(SimpleSection)
s.template = "admin_network/feature"
s.anonymous = true
m.readonly = true
if http.getenv("REQUEST_METHOD") ~= "GET" then
    http.status(405,"Method Not Allowed")
    http.header("Allow","GET")
end
return m
''')
p=r/'luasrc/view/admin_network/feature.htm';s=p.read_text();s,n=re.subn(r'(?ms)^\t\t<div class="feature-card">.*?^\t\t</div>\n','\t\t<div class="feature-card"><div class="feature-hint">本版保留完整内置离线特征库。为避免不安全的归档导入，网页上传已停用。</div></div>\n',s);assert n==1
s,n=re.subn(r'(?ms)^<div id="modal" class="feature-modal">.*?^</div>\n','',s);assert n==1
s,n=re.subn(r'(?ms)^\tfunction showModal\(\).*?(?=^\tfunction loadFeatureInfo\()','',s);assert n==1
s=s.replace('\tvar pollTimer = null;\n','').replace('\tvar pollTimeout = null;\n','').replace('\t\tfetchUpgradeStatusOnce();\n','');assert 'upgrade_status' not in s and 'name="upload"' not in s and 'name="ulfile"' not in s;p.write_text(s)
p=r/'luasrc/controller/appfilter.lua';s=p.read_text();s,n=re.subn(r'^\s*entry\([^\n]*call\("get_feature_upgrade_status"\)[^\n]*\n','\n',s,flags=re.M);assert n==1
s,n=re.subn(r'^\s*get\(unpack\(\{"admin", "appfilter", "feature", "upgrade_status"\}\)\)\.acl_depends[^\n]*\n','\n',s,flags=re.M);assert n==1
s,n=re.subn(r'(?ms)^function get_feature_upgrade_status\(\).*?^end\n','',s);assert n==1;p.write_text(s)
p=r/'root/usr/share/rpcd/acl.d/luci-app-oaf.json';x=json.loads(p.read_text());w=x['luci-app-oaf']['write'];assert w.pop('cgi-io')==['upload'];assert w.pop('file')=={'/etc/appfilter/*':['write']};p.write_text(json.dumps(x,indent=2)+'\n')
