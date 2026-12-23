// SPDX-License-Identifier: GPL-2.0-only
// SPDX-FileCopyrightText: 2026 SpadesV
'use strict';
'require view';
'require fs';
'require ui';

return view.extend({
    render: function() {
        return E([
            E('h2', _('Power off')),
            E('p', {}, _('Shuts down the operating system of your device')),
            E('hr'),
            E('button', {
                'class': 'cbi-button cbi-button-negative important',
                'click': () => {
                    ui.showModal(_('Confirm shutdown'), [
                        E('p', {}, _('The network connection will be interrupted. Continue?')),
                        E('div', { 'class': 'right' }, [
                            E('button', { 'class': 'btn', 'click': ui.hideModal }, _('Cancel')),
                            ' ',
                            E('button', {
                                'class': 'btn cbi-button-negative important',
                                'click': ui.createHandlerFn(this, 'handleShutdown')
                            }, _('Power off'))
                        ])
                    ]);
                }
            }, _('Perform shutdown'))
        ]);
    },
    handleShutdown: function() {
        return fs.exec('/usr/libexec/n1/poweroff').then(function(result) {
            if (result.code !== 0) {
                ui.hideModal();
                const reason = result.code === 75 ? _('A maintenance task is already running. Check the log.')
                    : result.code === 76 ? _('Maintenance is incomplete. Keep the device running and check the log via SSH.')
                    : _('The shutdown command failed.');
                ui.addNotification(null, E('p', {}, reason));
                return;
            }
            ui.showModal(_('Shutting down…'), [
                E('p', { 'class': 'spinning' }, _('Shutdown requested. Wait for the system to stop.'))
            ]);
        }).catch(function() {
            ui.showModal(_('Shutdown status unknown'), [
                E('p', {}, _('Unable to confirm the shutdown request. Check the device before disconnecting power.'))
            ]);
        });
    },
    handleSave: null,
    handleSaveApply: null,
    handleReset: null
});
