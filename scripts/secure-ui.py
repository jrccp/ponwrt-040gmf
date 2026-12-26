import pathlib,re,json,sys
r=pathlib.Path(sys.argv[1]); p=r/'root/usr/share/rpcd/acl.d/luci-app-oaf.json'; a=json.loads(p.read_text()); node=a['luci-app-oaf']; methods=node['read']['ubus']['appfilter']; write=[m for m in methods if m.startswith(('set_','add_','del_')) or m=='cmd']; read=[m for m in methods if m not in write and m!='service_config']; assert set(read).isdisjoint(write); node['read']['ubus']['appfilter']=read; node['write']['ubus']={'appfilter':write}; p.write_text(json.dumps(a,indent=2)+'\n')
p=r/'luasrc/controller/appfilter.lua';s=p.read_text(); marker='local utl = require "luci.util"'; assert s.count(marker)==1
s=s.replace(marker,marker+'''
local function authorize_write(method)
    local d = require "luci.dispatcher"
    local ctx = d.context
    -- Legacy server-side ubus is privileged; bind authorization to the real authenticated session.
    if not ctx or ctx.authuser ~= "root" or type(ctx.authsession) ~= "string" or ctx.authsession == "" then
        luci.http.status(403,"Forbidden"); luci.http.prepare_content("application/json"); luci.http.write_json({code=-1}); return false
    end
    local ok,reply=pcall(utl.ubus,"session","access",{ubus_rpc_session=ctx.authsession,scope="ubus",object="appfilter",["function"]=method})
    if not ok or type(reply)~="table" or reply.access~=true then
        luci.http.status(403,"Forbidden"); luci.http.prepare_content("application/json"); luci.http.write_json({code=-1}); return false
    end
    return true
end
''')
for m in write:
 f='handle_cmd' if m=='cmd' else m; pat='function '+f+'()\n'; assert s.count(pat)==1,(f,s.count(pat)); s=s.replace(pat,pat+'    if not authorize_write("'+m+'") then return end\n')
# Unused upload RPCs are not part of active CBI feature upload. Remove their stale privileged handlers.
for f in ['handle_feature_upgrade','handle_file_upload','process_uploaded_file']:
 if f!='process_uploaded_file':
  s,n=re.subn(r'^\s*entry\([^\n]*call\("'+f+r'"\)[^\n]*\n','\n',s,flags=re.M);assert n==1
 s,n=re.subn(r'(?ms)^function '+f+r'\([^\n]*\).*?^end\n','',s);assert n==1
# Every registered route requires package ACL; even generic admin/network endpoints are individually scoped.
s,n=re.subn(r'(?m)^(\s*entry\(.*?\)\.leaf\s*=\s*true)\s*$',r'\1',s); # preserve original registrations
# Insert a separate entry ACL assignment for all existing routes, without affecting CBI type.
paths=re.findall(r'entry\((\{[^}]+\}),',s); assert len(paths)>20
anchor='\nend\n\nfunction get_hostname_by_mac'; assert s.count(anchor)==1
s=s.replace(anchor,'\n'+''.join('    get(unpack('+q+')).acl_depends = {"luci-app-oaf"}\n' for q in paths)+anchor)
# Status polling only resets shared status for root.
s=s.replace('fs.writefile(status_file, "0")','if require("luci.dispatcher").context.authuser == "root" then fs.writefile(status_file, "0") end')
p.write_text(s)
# Active feature CBI upload handler: root authenticated write session only, no delegated readonly mutation.
p=r/'luasrc/model/cbi/appfilter/feature.lua';s=p.read_text();mark='http.setfilehandler(function(meta, chunk, eof)';assert s.count(mark)==1
s=s.replace(mark,'''local ctx = require("luci.dispatcher").context
local access = ctx.authuser == "root" and type(ctx.authsession)=="string" and require("luci.util").ubus("session","access",{ubus_rpc_session=ctx.authsession,scope="file",object="/etc/appfilter/feature.cfg",["function"]="write"})
if not (type(access)=="table" and access.access==true) then return m end

'''+mark);p.write_text(s)
