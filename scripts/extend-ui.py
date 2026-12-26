import re,pathlib,sys
r=pathlib.Path(sys.argv[1]); p=r/'luasrc/controller/appfilter.lua'; s=p.read_text(); s,n=re.subn(r'(?ms)^function set_app_filter_base\(\).*?^end\n','''function set_app_filter_base()
    luci.http.prepare_content("application/json")
    local request = {}
    for _, key in ipairs({"enable", "work_mode", "record_enable", "disable_quic", "app_filter_mode"}) do
        local value = tonumber(luci.http.formvalue(key))
        if value~=0 and value~=1 then luci.http.write_json({code=-1}); return end
        request[key] = value
    end
    local ok, reply = pcall(utl.ubus,"appfilter","set_app_filter_base",request)
    if not ok or type(reply)~="table" then luci.http.write_json({code=-1}); return end
    local got,result = pcall(utl.ubus,"appfilter","get_app_filter_base",{})
    local data = got and type(result)=="table" and result.data
    if type(data)~="table" then luci.http.write_json({code=-1}); return end
    for key,value in pairs(request) do
        if tonumber(data[key])~=value then luci.http.write_json({code=-1}); return end
    end
    luci.http.write_json({code=0,data=data})
end
''',s);assert n==1;p.write_text(s)
p=r/'luasrc/view/admin_network/app_filter.htm';s=p.read_text(); old='                console.log("Base filter settings updated");'; assert s.count(old)==1;s=s.replace(old,'                if (!data || data.code !== 0) { alert("保存失败：后台未确认应用过滤设置。"); return; }\n'+old); old='submitAppFilterBase();\n\t\t\t\tsubmitAppSelection();'; assert s.count(old)==1;s=s.replace(old,'submitAppFilterBase(submitAppSelection);');p.write_text(s)
