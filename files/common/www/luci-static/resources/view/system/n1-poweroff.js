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
            E('p', {}, _('Shut down this device.')),
            E('button', {
                'class': 'cbi-button cbi-button-negative',
                'click': function() {
                    ui.showModal(_('Confirm shutdown'), [
                        E('p', {}, _('Shut down the device? Network connections will be lost.')),
                        E('div', { 'class': 'right' }, [
                            E('button', { 'class': 'cbi-button', 'click': ui.hideModal }, _('Cancel')),
                            ' ',
                            E('button', {
                                'class': 'cbi-button cbi-button-negative',
                                'click': function() {
                                    ui.showModal(_('Shutting down…'), E('p', {}, _('Please wait for the device to shut down.')));
                                    return fs.exec('/sbin/poweroff').then(function(result) {
                                        if (result.code !== 0)
                                            throw new Error();
                                    }).catch(function() {
                                        ui.hideModal();
                                        ui.addNotification(null, E('p', {}, _('Unable to confirm shutdown. Check the device status.')));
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
