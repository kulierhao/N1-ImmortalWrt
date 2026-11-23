// SPDX-License-Identifier: GPL-2.0-only
// SPDX-FileCopyrightText: 2026 SpadesV
'use strict';
'require baseclass';
'require fs';
'require ui';

function run(args) {
    return fs.exec('/usr/libexec/n1/upgrade', args).then(function(result) {
        if (result.code !== 0)
            throw new Error(result.stderr || _('Operation failed'));
        return result.stdout.trim();
    });
}

function waitCheck(elapsed) {
    const started = Date.now();
    const deadline = started + 15 * 60 * 1000;
    return new Promise(function(resolve, reject) {
        function poll() {
            elapsed.textContent = String(Math.floor((Date.now() - started) / 1000));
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

function lanAddresses(value) {
    return (value || '').trim().split(/\s+/)
        .map(address => address.split('/')[0])
        .filter(address => /^(0|[1-9]\d{0,2})(\.(0|[1-9]\d{0,2})){3}$/.test(address) &&
            address.split('.').every(octet => Number(octet) <= 255));
}

function monitor(keep, defaultAddress) {
    const host = keep ? window.location.host : defaultAddress;
    ui.showModal(_('Upgrading firmware…'), [
        E('p', { 'class': 'spinning' }, _('Wait for the device to restart.')),
        E('p', {}, keep
            ? _('Reconnect using your current management address.')
            : _('Reconnect using the default address listed in the firmware release notes.'))
    ]);
    function reconnect() {
        window.clearInterval(timer);
        if (host)
            window.setTimeout(function() { ui.awaitReconnect(host); }, 10000);
    }
    const timer = window.setInterval(function() {
        run(['status']).then(function(status) {
            const [state, ...log] = status.split('\n');
            if (state === 'done') return reconnect();
            if (state !== 'failed') return;
            window.clearInterval(timer);
            ui.showModal(_('Upgrade failed'), [
                E('pre', { 'style': 'white-space:pre-wrap' }, log.join('\n')),
                E('button', { 'class': 'cbi-button', 'click': ui.hideModal }, _('Close'))
            ]);
        }).catch(reconnect);
    }, 2000);
}

return baseclass.extend({
    lanAddresses: lanAddresses,

    handleUpload: function() {
        const keep = E('input', { 'type': 'checkbox', 'checked': 'checked' });

        function showOptions(verifiedDigest) {
            const proceed = ui.createHandlerFn(null, function() {
                const retain = keep.checked;
                const mode = retain ? 'keep' : 'clean';
                const firmware = verifiedDigest ? Promise.resolve() : run(['prepare']).then(function(file) {
                    return ui.uploadFile(file);
                });
                return firmware.then(function() {
                    const elapsed = E('span', {}, '0');
                    ui.showModal(_('Checking firmware…'), [
                        E('p', { 'class': 'spinning' },
                            _('Checking image integrity, partition capacity and upgrade compatibility. Please wait…')),
                        E('p', {}, [_('Elapsed time'), ' ', elapsed, ' ', _('seconds')])
                    ]);
                    return run(['check', mode]).then(function() { return waitCheck(elapsed); });
                }).then(function(info) {
                    if (verifiedDigest && info[2] !== verifiedDigest)
                        throw new Error(_('The firmware file has changed. Upload it again.'));

                    const content = [
                        E('p', {}, [E('strong', {}, _('Upgrade mode')), ' ',
                            retain ? _('Keep installed packages, settings and password.') : _('Reset settings and password.')]),
                        E('p', {}, _('Version') + ': ' + info[0]),
                        E('p', {}, ['SHA256: ', E('code', { 'style': 'overflow-wrap:anywhere' }, info[2])])
                    ];
                    if (retain && Number(info[3]) > 0)
                        content.push(E('p', {}, [_('Extra packages to reinstall'), ' ', info[3]]));

                    content.push(E('p', {}, _('Do not disconnect power. Keep a bootable USB drive for recovery.')),
                        E('div', { 'class': 'right' }, [
                            E('button', { 'class': 'cbi-button', 'click': ui.hideModal }, _('Cancel')), ' ',
                            E('button', { 'class': 'cbi-button', 'click': function() { showOptions(info[2]); } },
                                _('Change upgrade mode')), ' ',
                            E('button', {
                                'class': 'cbi-button cbi-button-negative',
                                'click': ui.createHandlerFn(null, function() {
                                    return run(['start', mode, info[2]])
                                        .then(function() { monitor(retain, lanAddresses(info[4])[0]); })
                                        .catch(function(error) {
                                            ui.addNotification(null, E('p', {}, error?.message || String(error)));
                                        });
                                })
                            }, _('Upgrade firmware'))
                        ]));
                    ui.showModal(_('Confirm upgrade'), content);
                }).catch(function(error) {
                    ui.hideModal();
                    ui.addNotification(null, E('p', {}, error?.message || String(error)));
                });
            });

            ui.showModal(_('Firmware upgrade options'), [
                E('p', {}, E('label', {}, [keep, ' ', _('Keep packages and settings')])),
                E('p', {}, _('Personal files on the shared partition are preserved in both modes.')),
                E('div', { 'class': 'right' }, [
                    E('button', { 'class': 'cbi-button', 'click': ui.hideModal }, _('Cancel')), ' ',
                    E('button', { 'class': 'btn cbi-button-action', 'click': proceed },
                        verifiedDigest ? _('Check again') : _('Upload firmware'))
                ])
            ]);
        }
        showOptions();
    }
});
