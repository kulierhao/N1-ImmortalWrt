// SPDX-License-Identifier: GPL-2.0-only
// SPDX-FileCopyrightText: 2026 SpadesV
'use strict';
'require view';
'require fs';
'require ui';

return view.extend({
    render: function() {
        return E('div', {}, [
            E('h2', {}, '关机'),
            E('p', {}, '停止系统并卸载文件系统。N1 可能仍有供电；确认系统停止后再断电。'),
            E('button', {
                'class': 'cbi-button cbi-button-negative',
                'click': function() {
                    ui.showModal('确认关机', [
                        E('p', {}, '关机后网络和管理页面将断开。确定继续？'),
                        E('div', { 'class': 'right' }, [
                            E('button', { 'class': 'cbi-button', 'click': ui.hideModal }, '取消'),
                            ' ',
                            E('button', {
                                'class': 'cbi-button cbi-button-negative',
                                'click': function() {
                                    ui.showModal('正在关机', E('p', {}, '已请求关机，请等待系统停止。'));
                                    return fs.exec('/sbin/poweroff').catch(function(err) {
                                        ui.addNotification(null, E('p', {}, String(err)));
                                    });
                                }
                            }, '关机')
                        ])
                    ]);
                }
            }, '关机')
        ]);
    },
    handleSave: null,
    handleSaveApply: null,
    handleReset: null
});
