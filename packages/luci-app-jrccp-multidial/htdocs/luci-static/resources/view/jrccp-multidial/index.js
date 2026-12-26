'use strict';
'require view';
'require rpc';
'require ui';

var statusCall = rpc.declare({
    object: 'jrccp.multidial', method: 'status'
});
var previewCall = rpc.declare({
    object: 'jrccp.multidial', method: 'preview', params: [ 'wan', 'count', 'balance' ]
});
var applyCall = rpc.declare({
    object: 'jrccp.multidial', method: 'apply', params: [ 'wan', 'count', 'balance', 'preview' ]
});
var errors = {
    INVALID_COUNT: _('拨号总路数必须在 1–8 之间。'),
    BUSY: _('已有操作正在执行，请稍后刷新。'),
    PENDING_UCI: _('存在待保存的网络或防火墙更改，请先处理。'),
    INVALID_WAN: _('所选接口不是可验证的独立 PPPoE WAN。'),
    WAN_NOT_UP: _('原 PPPoE WAN 尚未在线，请先让原线路正常拨通。'),
    NAME_CONFLICT: _('存在同名但不属于本插件的接口，已拒绝修改。'),
    CONFIG_CHANGED: _('应用期间其他地方变更了配置，请刷新重试。'),
    RELOAD_FAILED: _('配置已保存，但网络或防火墙重新加载失败，请检查系统日志。'),
    INVALID_BALANCE: _('启用负载均衡必须选择至少两路拨号。'),
    PROXY_ACTIVE: _('DAE/Honk 正在运行或允许自启。请自行停止并禁用代理后再启用均衡；本页面不会自动关闭代理。'),
    MWAN3_CONFLICT: _('检测到非本工具拥有的或已编辑的原生 MWAN3 配置，拒绝覆盖。请查看高级配置。'),
    MWAN3_GLOBALS: _('原生 MWAN3 标记掩码或路由表不匹配，拒绝启用。'),
    MWAN3_ACTIVE_FOREIGN: _('已有独立 MWAN3 实例，不会自动停止或接管。'),
    PREVIEW_REQUIRED: _('需要先预览并确认。'),
    PREVIEW_EXPIRED: _('预览已过期，请重新预览。'),
    PREVIEW_STALE: _('预览后配置发生变化，请刷新重试。'),
    UCI_VERIFY_FAILED: _('真实UCI暂存提交结果未通过核对，未替换现场配置。'),
    UCI_BATCH_FAILED: _('暂存UCI操作报错，未替换现场配置。'),
    UCI_COMMIT_FAILED: _('暂存UCI提交失败，未替换现场配置。'),
    MWAN3_STOP_FAILED: _('无法确认本工具的原生 MWAN3 已停止/禁用；原托管配置保留，可检查诊断后重试。'),
    MWAN3_START_UNCONFIRMED: _('已保存配置，但未确认原生 MWAN3 路由实际启用。请查看原生诊断。')
};
return view.extend({
    load: function() { return statusCall(); },
    render: function(data) {
        var candidates = Array.isArray(data.candidates) ? data.candidates : [];
        var sessions = Array.isArray(data.sessions) ? data.sessions : [];
        var active = sessions.length > 0;
        var selected = active ? sessions[0].source : '';
        var wan = E('select', { 'class': 'cbi-input-select', 'aria-label': _('主 PPPoE WAN') },
            [ E('option', { 'value': '' }, _('请选择已在线的独立 PPPoE WAN')) ].concat(
                candidates.map(function(c) {
                    var attr = { 'value': c.name };
                    if (!c.up) attr.disabled = true;
                    if (c.name === selected) attr.selected = true;
                    return E('option', attr, c.name + ' (' + c.device + ') — ' + (c.up ? _('已在线') : _('未在线')));
                })));
        var count = E('select', { 'class': 'cbi-input-select', 'aria-label': _('总拨号路数') },
            Array.from({length: 8}, function(_, i) {
                var attrs = { 'value': String(i + 1) };
                if (i + 1 === (active ? sessions.length + 1 : 1)) attrs.selected = true;
                return E('option', attrs, String(i + 1));
            }));
        var balance = E('input', { 'type': 'checkbox', 'aria-label': _('显式启用 IPv4 负载均衡') });
        balance.checked = data.balance_configured === true;
        var notify = function(message, kind) { ui.addNotification(null, E('p', {}, message), kind); };
        var busy = false;
        var applyBtn, offBtn;
        function change(target) {
            if (busy) return Promise.resolve();
            if (target > 1 && !candidates.some(function(c) { return c.name === wan.value && c.up; })) {
                notify(errors.INVALID_WAN, 'warning');
                return Promise.resolve();
            }
            var requested = target > 1 && balance.checked === true;
            if (requested && data.proxy_blocked === true) {
                notify(errors.PROXY_ACTIVE, 'warning'); return Promise.resolve();
            }
            var source = target > 1 ? wan.value : '';
            busy = true;
            applyBtn.disabled = offBtn.disabled = true;
            return previewCall(source, target, requested).then(function(plan) {
                if (!plan || plan.ok !== true || !plan.preview) {
                    notify(errors[plan && plan.error] || _('预览失败，未保存。'), 'warning');
                    return null;
                }
                var prompt = target > 1
                    ? _('确认创建额外 PPPoE 会话？请确保运营商允许多拨。应用可能使网络暂时断开。')
                    : _('确认删除本插件创建的附加 PPPoE 会话并关闭本工具管理的均衡？原 WAN 将保留。');
                prompt += '\n' + (requested ? _('同时启用 IPv4 LAN 连接级 1:1 分流；不改变代理状态，不保证单连接聚合。') : _('不启用本工具的负载均衡。'));
                if (plan.adopt_factory) prompt += '\n' + _('将仅接管逐项验证未修改的旧工厂 MWAN3 模板，原生全局及其它配置不被覆盖。');
                if (plan.remove_managed) prompt += '\n' + _('退出 JRCCP 均衡托管，移除本工具拥有的策略/成员；其它原生条目保留。');
                if (!window.confirm(prompt)) return null;
                return applyCall(source, target, requested, plan.preview);
            }).then(function(result) {
                if (result === null) return;
                if (!result || result.ok !== true) {
                    notify(errors[result && result.error] || _('应用失败，未能确认配置已保存。'), 'error');
                    if (result && result.managed_runtime_stopped) notify(_('本工具的原生 MWAN3 运行态已停止，但后续配置操作失败。原托管配置可能仍在，请刷新后检查或重试；不会自动重启。'), 'warning');
                    return;
                }
                if (result.warning) notify(errors[result.warning] || _('配置保存成功，但重新加载状态未知。'), 'warning');
                else notify(_('配置已保存。额外会话的在线状态仍需实际验证。'), 'info');
                window.setTimeout(function() { window.location.reload(); }, 1200);
            }).catch(function() {
                notify(_('调用失败，无法确认结果；请刷新状态，不要盲目重试。'), 'error');
            }).finally(function() { busy = false; applyBtn.disabled = offBtn.disabled = false; });
        }
        applyBtn = E('button', { 'class': 'cbi-button cbi-button-apply', 'type': 'button',
            'click': function() { return change(Number(count.value)); } }, _('应用所选路数'));
        offBtn = E('button', { 'class': 'cbi-button cbi-button-reset', 'type': 'button',
            'click': function() { return change(1); } }, _('关闭多拨（保留原 WAN）'));
        return E('div', { 'class': 'cbi-map' }, [
            E('h2', {}, _('JRCCP 多拨与负载均衡')),
            E('div', { 'class': 'cbi-map-descr' }, _('总路数包含原 WAN。本页面统一管理额外 IPv4 PPPoE 会话和原生 MWAN3 连接级负载均衡。默认关闭均衡；托管期间原生高级配置只读，退出托管后恢复编辑。主配置仍为原生 network/firewall/mwan3，未托管自定义策略不会被覆盖。不支持 IPv6-PD 多拨或单连接带宽叠加。运营商必须允许多会话。AP 模式无独立 PPPoE WAN 时不可开启。')),
            E('div', { 'class': 'alert-message warning' }, _('当前状态：') + (active ? _('已配置附加会话') : _('默认关闭 / 无附加会话')) +
                ' • ' + _('均衡配置：') + (data.balance_configured ? _('已配置') : _('未配置')) +
                ' • ' + _('原生路由运行态：') + (data.balance_active ? _('已检测到运行') : _('未确认运行'))),
            E('div', { 'class': 'cbi-section' }, [
                E('h3', {}, _('拨号设置')),
                E('div', { 'class': 'cbi-value' }, [ E('label', { 'class': 'cbi-value-title' }, _('主 WAN')), E('div', { 'class': 'cbi-value-field' }, wan) ]),
                E('div', { 'class': 'cbi-value' }, [ E('label', { 'class': 'cbi-value-title' }, _('总路数（1–8）')), E('div', { 'class': 'cbi-value-field' }, count) ]),
                E('div', { 'class': 'cbi-value' }, [ E('label', {'class':'cbi-value-title'}, _('显式启用 IPv4 LAN 负载均衡')), E('div', {'class':'cbi-value-field'}, balance) ]),
                E('p', {}, [ applyBtn, ' ', offBtn ]),
                E('p', {}, [ E('a', {href:L.url('admin/network/jrccp-multidial/globals')}, _('原生高级全局设置')), ' · ',
                    E('a', {href:L.url('admin/network/jrccp-multidial/interface')}, _('原生接口/策略（托管时只读）')), ' · ',
                    E('a', {href:L.url('admin/status/mwan3/overview')}, _('原生 MultiWAN 状态和诊断')) ])
            ]),
            E('h3', {}, _('附加会话状态')),
            E('table', { 'class': 'table' }, [
                E('tr', { 'class': 'tr table-titles' }, [
                    E('th', { 'class': 'th' }, _('接口')),
                    E('th', { 'class': 'th' }, _('从属 WAN')),
                    E('th', { 'class': 'th' }, _('在线状态'))
                ])
            ].concat(sessions.length ? sessions.map(function(s) {
                return E('tr', { 'class': 'tr' }, [
                    E('td', { 'class': 'td' }, s.name), E('td', { 'class': 'td' }, s.source),
                    E('td', { 'class': 'td' }, s.up ? _('在线') : _('未在线'))
                ]);
            }) : [ E('tr', {'class':'tr'}, E('td', {'class':'td','colspan':3}, _('无附加会话'))) ])),
            E('p', {}, E('button', { 'class': 'cbi-button', 'type': 'button',
                'click': function() { window.location.reload(); } }, _('刷新状态')))
        ]);
    },
    handleSave: null,
    handleSaveApply: null,
    handleReset: null
});
