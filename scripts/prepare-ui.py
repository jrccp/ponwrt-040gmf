import pathlib,re,json,shutil,sys
src=pathlib.Path(sys.argv[1]); out=pathlib.Path(sys.argv[2]); assert not out.exists(); shutil.copytree(src/'luci-app-oaf',out)
def edit(p,f):
 s=p.read_text(); t=f(s); assert t!=s,p; p.write_text(t)
def sub(s,a,b):
 assert s.count(a)==1,a; return s.replace(a,b)
controller=out/'luasrc/controller/appfilter.lua'
def patch(s):
 for name in ['user_status','disable_flow_offloading']:
  s,n=re.subn(r'^\s*entry\([^\n]*call\("'+name+r'"\)[^\n]*\n','\n',s,flags=re.M); assert n==1
  s,n=re.subn(r'(?ms)^function '+name+r'\(\).*?^end\n','',s); assert n==1
 s,n=re.subn(r'(?ms)^function set_app_filter_adv\(\).*?^end\n', '''function set_app_filter_adv()
    luci.http.prepare_content("application/json")
    local lan = luci.http.formvalue("lan_ifname")
    local auto = tonumber(luci.http.formvalue("auto_load_engine"))
    local hnat = tonumber(luci.http.formvalue("disable_hnat"))
    if type(lan) ~= "string" or #lan < 2 or #lan > 8 or not lan:match("^[%w.%-]+$") or (auto ~= 0 and auto ~= 1) or (hnat ~= 0 and hnat ~= 1) then
        luci.http.write_json({code=-1, message="Invalid settings"}); return
    end
    local request = {lan_ifname=lan, auto_load_engine=auto, disable_hnat=hnat}
    local ok, reply = pcall(utl.ubus, "appfilter", "set_app_filter_adv", request)
    if not ok or type(reply) ~= "table" then
        luci.http.write_json({code=-1, message="RPC save failed"}); return
    end
    local got, result = pcall(utl.ubus, "appfilter", "get_app_filter_adv", {})
    local data = got and type(result)=="table" and result.data
    if type(data) ~= "table" or data.lan_ifname ~= lan or tonumber(data.auto_load_engine) ~= auto or tonumber(data.disable_hnat) ~= hnat then
        luci.http.write_json({code=-1, message="Settings readback mismatch"}); return
    end
    luci.http.write_json({code=0,data=data})
end
''',s); assert n==1
 s,n=re.subn(r'(?ms)^function get_feature_class_list\(\).*?^end\s*$', '''function get_feature_class_list()
    luci.http.prepare_content("application/json")
    local ok, reply = pcall(utl.ubus, "appfilter", "class_list", {})
    if ok and type(reply)=="table" and type(reply.class_list)=="table" then
        luci.http.write_json(reply)
    else
        luci.http.status(503, "AppFilter unavailable")
        luci.http.write_json({class_list={},code=-1})
    end
end
''',s); assert n==1
 return s
edit(controller,patch)
view=out/'luasrc/view/admin_network/advance.htm'
def viewpatch(s):
 s=sub(s,'                showSuccessMessage();\n            });\n        }','                if (data && data.code === 0) showSuccessMessage();\n                else alert("保存失败：后台未确认配置，请检查服务状态后重试。");\n            });\n        }')
 s,n=re.subn(r'(?ms)^        function disableFlowOffloading\(\).*?^        }\n','',s); assert n==1
 s,n=re.subn(r'(?ms)<!--\s*<div class="config-row">\s*<label class="config-label"><%:Flow Offloading%>.*?-->','',s); assert n==1
 s=sub(s,'                    document.getElementById(\'lan_ifname\').value = data.data.lan_ifname;', '                    if (!data || !data.data) { alert("应用过滤后台不可用，无法读取设置。"); return; }\n                    document.getElementById(\'lan_ifname\').value = data.data.lan_ifname;')
 return s
edit(view,viewpatch)
acl=out/'root/usr/share/rpcd/acl.d/luci-app-oaf.json'; d=json.loads(acl.read_text()); d['luci-app-oaf']['read']['ubus']['appfilter'].remove('disable_flow_offloading'); acl.write_text(json.dumps(d,indent=2)+'\n')
edit(out/'Makefile',lambda s:sub(s,'PKG_RELEASE:=1','PKG_RELEASE:=2'))
