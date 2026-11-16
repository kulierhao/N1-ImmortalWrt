// SPDX-License-Identifier: GPL-2.0-only
// SPDX-FileCopyrightText: 2026 SpadesV
'use strict';
'require view';
'require fs';
'require ui';

function run(args) {
    return fs.exec('/usr/libexec/n1/upgrade', args).then(function(result) {
        if (result.code !== 0)
            throw new Error(result.stderr || _('Operation failed'));
        return result.stdout.trim();
    });
}

function waitCheck() {
    const deadline = Date.now() + 15 * 60 * 1000;
    return new Promise(function(resolve, reject) {
        function poll() {
            run(['status']).then(function(status) {
                const lines = status.split('\n');
                if (lines[0] === 'checked')
                    return resolve(lines.slice(1));
                if (lines[0] === 'failed')
                    return reject(new Error(lines.slice(1).join('\n')));
                if (Date.now() >= deadline)
                    return reject(new Error(_('Firmware check timed out. Check the upgrade log before retrying.')));
                window.setTimeout(poll, 2000);
            }).catch(reject);
        }
        poll();
    });
}

function monitor(keep) {
    ui.showModal(_('Upgrading firmware…'), [
        E('p', { 'class': 'spinning' }, _('Wait for the device to restart. With reset settings, reconnect at 192.168.2.2.'))
    ]);
    function reconnect() {
        window.clearInterval(timer);
        window.setTimeout(function() {
            ui.awaitReconnect(keep ? window.location.host : '192.168.2.2');
        }, 10000);
    }
    const timer = window.setInterval(function() {
        run(['status']).then(function(status) {
            const state = status.split('\n')[0];
            if (state === 'done') return reconnect();
            if (state !== 'failed') return;
            window.clearInterval(timer);
            ui.showModal(_('Upgrade failed'), [
                E('pre', { 'style': 'white-space:pre-wrap' }, status),
                E('button', { 'class': 'cbi-button', 'click': ui.hideModal }, _('Close'))
            ]);
        }).catch(reconnect);
    }, 2000);
}

return view.extend({
    render: function() {
        const keep = E('input', { 'type': 'checkbox', 'checked': 'checked' });
        const upload = ui.createHandlerFn(this, function() {
            const retain = keep.checked;
            return run(['prepare']).then(function(path) {
                return ui.uploadFile(path);
            }).then(function() {
                ui.showModal(_('Checking firmware…'), E('p', { 'class': 'spinning' }, _('Please wait…')));
                return run(['check', retain ? 'keep' : 'clean']);
            }).then(waitCheck).then(function(info) {
                ui.showModal(_('Confirm upgrade'), [
                    E('p', {}, _('Version') + ': ' + info[0]),
                    E('p', {}, ['SHA256: ', E('code', { 'style': 'overflow-wrap:anywhere' }, info[2])]),
                    E('p', {}, retain ? _('Keep installed packages, settings and password.') : _('Reset settings and password.')),
                    E('p', {}, _('Additional packages to restore') + ': ' + (info[3] || '0')),
                    E('p', {}, _('Do not disconnect power. Keep a bootable USB drive for recovery.')),
                    E('div', { 'class': 'right' }, [
                        E('button', { 'class': 'cbi-button', 'click': ui.hideModal }, _('Cancel')), ' ',
                        E('button', {
                            'class': 'cbi-button cbi-button-negative',
                            'click': ui.createHandlerFn(null, function() {
                                return run(['start', retain ? 'keep' : 'clean', info[2]])
                                    .then(function() { monitor(retain); })
                                    .catch(function(error) { ui.addNotification(null, E('p', {}, String(error))); });
                            })
                        }, _('Upgrade firmware'))
                    ])
                ]);
            }).catch(function(error) {
                ui.hideModal();
                ui.addNotification(null, E('p', {}, String(error)));
            });
        });
        return E('div', {}, [
            E('h2', {}, _('N1 Firmware Upgrade')),
            E('p', {}, _('Upload the .img.gz firmware from this project. The same file is used for USB installation and upgrades.')),
            E('p', {}, E('label', {}, [keep, ' ', _('Keep packages and settings')])),
            E('p', {}, _('Additional packages are checked and restored before switching systems. Data on EMMC_SHARED is preserved.')),
            E('button', { 'class': 'cbi-button cbi-button-action', 'click': upload }, _('Upload firmware'))
        ]);
    },
    handleSave: null,
    handleSaveApply: null,
    handleReset: null
});
