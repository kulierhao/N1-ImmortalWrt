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
    return new Promise(function(resolve, reject) {
        function poll() {
            run(['status']).then(function(status) {
                var lines = status.split('\n');
                if (lines[0] === 'checked') return resolve(lines.slice(1).join('\n'));
                if (lines[0] === 'failed') return reject(new Error(lines.slice(1).join('\n')));
                window.setTimeout(poll, 2000);
            }).catch(reject);
        }
        poll();
    });
}

return view.extend({
    render: function() {
        var hash = E('input', { 'class': 'cbi-input-text', 'type': 'text',
            'maxlength': 64, 'placeholder': 'SHA256', 'style': 'width:100%' });
        var keep = E('input', { 'type': 'checkbox', 'checked': 'checked' });
        var output = E('pre', { 'style': 'white-space:pre-wrap' });
        var button = E('button', { 'class': 'cbi-button cbi-button-action',
            'click': ui.createHandlerFn(this, function() {
                var expected = hash.value.trim().toLowerCase();
                if (!/^[0-9a-f]{64}$/.test(expected)) {
                    ui.addNotification(null, E('p', {}, _('Enter the SHA256 from the release page.')));
                    return;
                }
                button.disabled = true;
                return run(['prepare']).then(function(path) {
                    return ui.uploadFile(path);
                }).then(function() {
                    output.textContent = _('Checking firmware…');
                    return run(['check', expected]);
                }).then(function() {
                    return waitCheck();
                }).then(function(info) {
                    var lines = info.split('\n');
                    ui.showModal(_('Confirm upgrade'), [
                        E('p', {}, _('Version') + ': ' + lines[0]),
                        E('p', {}, (keep.checked ? _('Keep current settings and password.') : _('Reset settings and password.'))),
                        E('p', {}, _('Do not disconnect power. Keep a bootable USB drive for recovery.')),
                        E('div', { 'class': 'right' }, [
                            E('button', { 'class': 'cbi-button', 'click': ui.hideModal }, _('Cancel')), ' ',
                            E('button', { 'class': 'cbi-button cbi-button-negative', 'click': ui.createHandlerFn(this, function() {
                                return run(['start', keep.checked ? 'keep' : 'clean', expected]).then(function() {
                                    ui.showModal(_('Upgrading firmware…'), [E('p', {}, _('Wait for the device to restart. With reset settings, reconnect at 192.168.2.2.'))]);
                                    var timer = window.setInterval(function() {
                                        run(['status']).then(function(status) {
                                            if (status.split('\n')[0] === 'failed') {
                                                window.clearInterval(timer);
                                                ui.showModal(_('Upgrade failed'), [E('pre', { 'style': 'white-space:pre-wrap' }, status),
                                                    E('button', { 'class': 'cbi-button', 'click': ui.hideModal }, _('Close'))]);
                                            }
                                        }).catch(function() {});
                                    }, 5000);
                                }).catch(function(error) { ui.hideModal(); ui.addNotification(null, E('p', {}, String(error))); });
                            }) }, _('Upgrade firmware'))
                        ])
                    ]);
                    output.textContent = info;
                }).catch(function(error) {
                    ui.hideModal();
                    ui.addNotification(null, E('p', {}, String(error)));
                }).finally(function() { button.disabled = false; });
            })
        }, _('Upload firmware'));
        return E('div', {}, [
            E('h2', {}, _('N1 Firmware Upgrade')),
            E('p', {}, _('Upload the N1 upgrade.tar package from this project. Disk images and official armsr images are not supported here.')),
            E('p', {}, _('Enter the SHA256 from the release page.')), hash,
            E('p', {}, E('label', {}, [keep, ' ', _('Keep settings')])),
            E('p', {}, _('Installed packages are replaced by the firmware components. The shared partition is preserved.')),
            button, output
        ]);
    },
    handleSave: null,
    handleSaveApply: null,
    handleReset: null
});
