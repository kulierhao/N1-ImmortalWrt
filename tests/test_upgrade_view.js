// SPDX-License-Identifier: GPL-2.0-only
// SPDX-FileCopyrightText: 2026 SpadesV
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname,
    '../files/common/www/luci-static/resources/n1/upgrade.js'), 'utf8');
assert.match(source, /'require baseclass';/);

async function test(keep, fail, targetAddress, expectedHost) {
    const calls = [];
    const inputs = [];
    const reconnects = [];
    let poll;
    let extensions = 0;
    const baseclass = { extend: members => { extensions++; return members; } };
    let modal;
    const E = (tag, attrs, children) => {
        const node = { tag, attrs, children, checked: !!attrs.checked };
        if (tag === 'input') inputs.push(node);
        return node;
    };
    const ui = {
        createHandlerFn: (context, fn) => (...args) => fn.apply(context, args),
        uploadFile: async file => assert(file.endsWith('/firmware.img.gz')),
        showModal: (title, children) => { modal = { title, children }; },
        hideModal: () => { modal = null; },
        addNotification: () => {},
        awaitReconnect: host => reconnects.push(host)
    };
    const api = { exec: async (command, args) => {
        assert.equal(command, '/usr/libexec/n1/upgrade');
        calls.push(args);
        if (fail && args[0] === 'check') return { code: 1, stderr: 'invalid image' };
        if (args[0] === 'prepare') return { code: 0, stdout: '/mnt/mmcblk2p4/.n1-upgrade/firmware.img.gz' };
        if (args[0] === 'status') {
            if (calls.some(args => args[0] === 'start')) return { code: 0, stdout: 'done' };
            return { code: 0, stdout: ['checked', '25.12.2', 'a'.repeat(40), 'b'.repeat(64),
                                      '0', targetAddress].join('\n') };
        }
        return { code: 0, stdout: '' };
    } };
    const window = { setInterval: fn => { poll = fn; return 1; }, clearInterval: () => {},
        setTimeout: fn => fn(), location: { host: '10.20.3.42:8443' } };
    const view = new Function('baseclass', 'fs', 'ui', 'E', '_', 'window', source)(
        baseclass, api, ui, E, x => x, window);
    assert.equal(extensions, 1, 'LuCI module must extend baseclass');
    view.handleUpload();
    const tree = modal.children;
    assert.equal(inputs.length, 1);
    assert.equal(inputs[0].attrs.type, 'checkbox');
    assert.equal(inputs[0].checked, true);
    inputs[0].checked = keep;
    function button(node, title) {
        if (!node) return null;
        if (Array.isArray(node)) return node.map(n => button(n, title)).find(Boolean);
        if (typeof node !== 'object') return null;
        if (node.tag === 'button' && node.children === title) return node;
        return button(node.children, title);
    }
    assert.equal(modal.title, 'Firmware upgrade options');
    button(tree, 'Cancel').attrs.click();
    assert.equal(modal, null);
    assert.equal(calls.length, 0, 'Cancelling options must not prepare or upload firmware');
    view.handleUpload();
    inputs[inputs.length - 1].checked = keep;
    await button(modal, 'Upload firmware').attrs.click();
    assert(calls.some(args => args[0] === 'check' && args[1] === (keep ? 'keep' : 'clean')));
    assert(!calls.some(args => args[0] === 'start'));
    if (fail) {
        assert.equal(modal, null);
        return;
    }
    assert.equal(modal.title, 'Confirm upgrade');
    button(modal, 'Cancel').attrs.click();
    assert(!calls.some(args => args[0] === 'start'));
    view.handleUpload();
    inputs[inputs.length - 1].checked = keep;
    await button(modal, 'Upload firmware').attrs.click();
    await button(modal, 'Upgrade firmware').attrs.click();
    assert.deepEqual(calls.find(args => args[0] === 'start'),
        ['start', keep ? 'keep' : 'clean', 'b'.repeat(64)]);
    assert.equal(modal.title, 'Upgrading firmware…');
    if (!keep && !expectedHost)
        assert.match(JSON.stringify(modal.children), /default address listed in the firmware release notes/);
    poll();
    await new Promise(setImmediate);
    assert.deepEqual(reconnects, expectedHost ? [expectedHost] : []);
}

(async function() {
    await test(true, false, '192.168.2.253', '10.20.3.42:8443');
    await test(false, false, '192.168.2.253', '192.168.2.253');
    await test(false, false, '192.168.6.253', '192.168.6.253');
    await test(false, false, '999.0.0.1');
    await test(false, false, '');
    await test(true, true);
    console.log('Upgrade view: checksum, confirmation, failure guards and keep/reset reconnect addresses passed.');
})().catch(error => { console.error(error); process.exit(1); });
