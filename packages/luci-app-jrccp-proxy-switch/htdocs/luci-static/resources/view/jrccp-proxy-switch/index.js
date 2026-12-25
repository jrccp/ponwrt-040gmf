'use strict';
'require view';
'require dom';
'require rpc';
'require poll';
'require ui';

var methods = ['status','stop_dae','stop_honk','force_dae','force_honk','restore_offload'];
var calls = {};
methods.forEach(function(m) { calls[m] = rpc.declare({object:'jrccp.proxyswitch',method:m}); });
var codes = {
    stopped:'已正常停止', forced_stopped:'已强制停止；仍须确认共享资源已释放',
    force_required:'正常停止后仍有核心或 procd 注册，可选择强制停止',
    procd_registered:'服务仍被 procd 注册或状态未知；为避免自动重启，不执行强制信号',
    process_unknown:'无法确认进程状态，已停止操作',
    process_remaining:'核心仍未退出，不能安全切换',
    signal_failed:'无法通过 pidfd 安全发送信号，未使用不安全的 PID 回退',
    not_installed:'该代理核心尚未安装；如需要，请安装同批签名 APK', component_missing:'必要组件缺失', lock_failed:'无法建立控制锁', busy:'已有操作正在执行',
    invalid_method:'不支持的操作', offload_missing:'硬件加速恢复组件缺失',
    restore_not_ready:'仍未满足安全切换条件，未恢复硬件加速', restored:'已恢复原防火墙加速策略，请实测 NPU 卸载',
    restore_failed:'恢复失败，未确认防火墙策略生效，请检查系统日志', restore_unverified:'恢复后状态变化或保护标记仍存在，未确认恢复',
    already_normal:'代理保护标记已经不存在，未重复重载防火墙'
};
function yn(x) { return x==='yes'?'是':x==='no'?'否':'未知'; }
function count(x) { return typeof x==='number' && x>=0 ? String(x) : '未知'; }
return view.extend({
    load: function(){ return calls.status().catch(function(){return {};}); },
    render: function(initial) {
        var current=initial||{}, busy=false, allowed=!!L.hasViewPermission(), buttons={};
        var summary=E('div'), rows=E('tbody'), message=E('p',{'aria-live':'polite'});
        function draw(s) {
            current=s||{};
            var data=[['DAE（Daede 管理）',current.dae_installed,current.dae_count,current.dae_registered,current.dae_permit,current.dae_autostart],
                      ['Honk',current.honk_installed,current.honk_count,current.honk_registered,current.honk_permit,current.honk_autostart]];
            dom.content(rows,data.map(function(r){
                return E('tr',{'class':'tr'},[E('td',{'class':'td'},r[0]),E('td',{'class':'td'},r[1]==='yes'?'已安装':r[1]==='no'?'未安装（同批APK可选）':'未知'),E('td',{'class':'td'},count(r[2])),
                    E('td',{'class':'td'},yn(r[3])), E('td',{'class':'td'},yn(r[4])),E('td',{'class':'td'},yn(r[5]))]);
            }));
            var lock=current.corelock==='free'?'空闲':current.corelock==='busy'?'占用':'未知';
            var residue=current.residue===true?'发现 daens/dae0 残留':current.residue===false?'未发现已知残留':'未知';
            var policy=current.offload_policy==='blocked'?'代理保护标记存在（应禁止流卸载，实际状态需实测）':current.offload_policy==='normal'?'保护标记不存在，按原防火墙加速配置（不等同于 NPU 实际卸载）':'未知';
            var ready=current.ready===true?'两个核心已停止、共享锁空闲，未发现已知残留。可到目标核心管理页手动启动。':'尚未满足安全切换条件。不要启动另一个核心。';
            dom.content(summary, [
                E('p',{},'共享锁：'+lock+'；遗留 daed 进程：'+count(current.legacy_count)+'；'+residue+'；MWAN3 活动标记：'+(current.mwan===true?'是':current.mwan===false?'否':'未知')),
                E('p',{},'直连硬件加速策略：'+policy+'；恢复组件：'+(current.offload_helper===true?'可用':current.offload_helper===false?'缺失':'未知')),
                E('div',{'class':'alert-message '+(current.ready===true?'success':'warning')},ready)
            ]);
            ['dae','honk'].forEach(function(n){
                var c=current[n+'_count'], r=current[n+'_registered'];
                buttons['stop_'+n].disabled=busy||!allowed||current[n+'_installed']==='no'||!(typeof c==='number'&&c>=0&&(c>0||r==='yes'));
                // Force repeats normal stop and may delete only this target from procd.
                buttons['force_'+n].disabled=busy||!allowed||current[n+'_installed']==='no'||!(typeof c==='number'&&c>=0&&(c>0||r==='yes')&&(r==='yes'||r==='no'));
            });
            buttons.restore_offload.disabled=busy||!allowed||current.ready!==true||current.offload_policy!=='blocked'||current.offload_helper!==true;
        }
        function refresh() { if (busy) return Promise.resolve(); return calls.status().then(draw).catch(function(){draw({});message.textContent='读取状态失败，未确认当前运行状态。';}); }
        function action(m) {
            if (busy||!allowed||buttons[m].disabled) return;
            var force=m.indexOf('force_')===0, target=m.indexOf('dae')>=0?'DAE':'Honk';
            var prompt=m==='restore_offload'?'确认恢复直连硬件加速？仅当两个代理已退出、共享锁释放及已知残留清除才执行原防火墙策略重载，可能导致短时网络中断；不改 UCI，也不启动代理。':force?'确认强制停止 '+target+'？先尝试服务停止；必要时仅注销目标 procd 服务，随后用 pidfd 向核验过的目标进程发送 TERM，仍未退出才发送 KILL。可能短时断网；不会自动清除防火墙、共享 eBPF 或配置。':'确认停止 '+target+'？可能短时断网。不会改动运行许可或开机自启，也不会自动启动另一个核心。';
            if (!window.confirm(prompt)) return;
            busy=true;draw(current);message.textContent='正在处理…';
            return calls[m]().then(function(r){
                message.textContent=codes[r&&r.code]||'操作结果未知，请刷新检查。';
                if (r&&r.state) draw(r.state);
            }).catch(function(){message.textContent='调用失败，无法确认结果；请刷新状态。';}).finally(function(){busy=false;return refresh();});
        }
        methods.slice(1,5).forEach(function(m){
            var force=m.indexOf('force_')===0, target=m.indexOf('dae')>=0?'DAE':'Honk';
            buttons[m]=E('button',{'type':'button','class':'cbi-button '+(force?'cbi-button-remove':'cbi-button-action'),'click':function(){return action(m);}},(force?'强制停止 ':'正常停止 ')+target);
        });
        buttons.restore_offload=E('button',{'type':'button','class':'cbi-button cbi-button-apply','click':function(){return action('restore_offload');}},'恢复直连硬件加速');
        var table=E('table',{'class':'table'},[
            E('thead',{},E('tr',{'class':'tr table-titles'},['代理核心','安装状态','实际进程数','procd 注册','运行许可','开机自启'].map(function(t){return E('th',{'class':'th'},t);}))),rows]);
        var out=E('div',{'class':'cbi-map'},[
            E('h2',{},'代理核心切换'),E('p',{},'DAE 与 Honk 共用 eBPF 转发资源和核心锁，不能同时运行。本页只停止指定核心，不改 DNS、路由、防火墙或对方服务。'),
            E('p',{},'运行许可和自启配置保持原值，重启或触发配置重载可能再次启动；长期切换时请到原服务页面关闭其自启。'),
            table,summary,E('p',{},[buttons.stop_dae,' ',buttons.force_dae]),E('p',{},[buttons.stop_honk,' ',buttons.force_honk]),
            E('p',{},[buttons.restore_offload,E('span',{},'  停止代理后不自动恢复，确认退出后手动执行。')]),
            message,E('button',{'type':'button','class':'cbi-button','click':refresh},'刷新状态')]);
        draw(current);
        poll.add(refresh,5);
        return out;
    },handleSave:null,handleSaveApply:null,handleReset:null
});
