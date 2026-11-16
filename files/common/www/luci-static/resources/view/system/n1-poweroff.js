// SPDX-License-Identifier: GPL-2.0-only
// SPDX-FileCopyrightText: 2026 SpadesV
'use strict';
'require view';
'require fs';
'require ui';

return view.extend({
    render: function() {
        return E('div', {}, [
            E('h2', {}, _('Power off')),
            E('p', {}, _('Shut down the system on this device')),
            E('button', {
                'class': 'cbi-button cbi-button-negative',
                'click': function() {
                    ui.showModal(_('Confirm shutdown'), [
                        E('p', {}, _('The network and management page will disconnect. Continue?')),
                        E('div', { 'class': 'right' }, [
                            E('button', { 'class': 'cbi-button', 'click': ui.hideModal }, _('Cancel')),
                            ' ',
                            E('button', {
                                'class': 'cbi-button cbi-button-negative',
                                'click': function() {
                                    ui.showModal(_('Shutting down…'), E('p', {}, _('Shutdown requested. Wait for the system to stop.')));
                                    return fs.exec('/sbin/poweroff').catch(function(err) {
                                        ui.addNotification(null, E('p', {}, String(err)));
                                    });
                                }
                            }, _('Power off'))
                        ])
                    ]);
                }
            }, _('Power off'))
        ]);
    },
    handleSave: null,
    handleSaveApply: null,
    handleReset: null
});
