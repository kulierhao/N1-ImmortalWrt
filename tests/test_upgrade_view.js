// SPDX-License-Identifier: GPL-2.0-only
// SPDX-FileCopyrightText: 2026 SpadesV
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname,
    '../files/common/www/luci-static/resources/n1/upgrade.js'), 'utf8');
const translations = JSON.parse(fs.readFileSync(path.join(__dirname, '../config/i18n/zh-cn.json'), 'utf8'));
assert.match(source, /'require baseclass';/);
assert.match(translations['Checking image integrity, partition capacity and upgrade compatibility. Please wait…'], /请稍候/);

async function test(keep, fail, targetAddress, expectedHost, { change = false, replaced = false, extras = '0' } = {}) {
    const calls = [];
    const inputs = [];
    const reconnects = [];
    const notifications = [];
    const modals = [];
    let uploads = 0;
    let now = 10000;
    let checks = 0;
    let statusPolls = 0;
    let upgradePolls = 0;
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
        uploadFile: async file => { assert(file.endsWith('/firmware.img.gz')); uploads++; },
        showModal: (title, children) => { modal = { title, children }; modals.push(modal); },
        hideModal: () => { modal = null; },
        addNotification: (_, node) => notifications.push(node.children),
        awaitReconnect: host => reconnects.push(host)
    };
    const api = { exec: async (command, args) => {
        assert.equal(command, '/usr/libexec/n1/upgrade');
        calls.push(args);
        if (fail && args[0] === 'check') return { code: 1, stderr: 'invalid image' };
        if (args[0] === 'check') { checks++; statusPolls = 0; }
        if (args[0] === 'prepare') return { code: 0, stdout: '/mnt/mmcblk2p4/.n1-upgrade/firmware.img.gz' };
        if (args[0] === 'status') {
            if (calls.some(args => args[0] === 'start')) {
                const state = ['running\npreparing', 'running\nwriting', 'running\nboot', 'done'];
                return { code: 0, stdout: state[upgradePolls++] };
            }
            if (statusPolls++ === 0) return { code: 0, stdout: 'checking' };
            const digest = replaced && checks > 1 ? 'c' : 'b';
            return { code: 0, stdout: ['checked', '25.12.2', 'a'.repeat(40), digest.repeat(64),
                                      extras, targetAddress].join('\n') };
        }
        return { code: 0, stdout: '' };
    } };
    const window = { setInterval: fn => { poll = fn; return 1; }, clearInterval: () => {},
        setTimeout: (fn, delay) => { now += delay; fn(); }, location: { host: '10.20.3.42:8443' } };
    const view = new Function('baseclass', 'fs', 'ui', 'E', '_', 'window', 'Date', source)(
        baseclass, api, ui, E, x => x, window, { now: () => now });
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
        assert.deepEqual(notifications, ['invalid image']);
        return;
    }
    assert.equal(modal.title, 'Confirm upgrade');
    const checking = modals.find(modal => modal.title === 'Checking firmware…');
    assert.equal(checking.children[1].children[2].textContent, '2');
    assert.equal(JSON.stringify(modal.children).includes('Extra packages to reinstall'), keep && Number(extras) > 0);
    if (change) {
        button(modal, 'Change upgrade mode').attrs.click();
        assert.equal(modal.title, 'Firmware upgrade options');
        keep = !keep;
        inputs[inputs.length - 1].checked = keep;
        await button(modal, 'Check again').attrs.click();
        assert.equal(uploads, 1, 'Changing the mode must reuse the already uploaded file');
        assert.deepEqual(calls.filter(args => args[0] === 'check').at(-1),
            ['check', keep ? 'keep' : 'clean', 'b'.repeat(64)]);
        assert(!calls.some(args => args[0] === 'start'));
        if (replaced) {
            assert.equal(modal, null);
            assert.deepEqual(notifications, ['The firmware file has changed. Upload it again.']);
            return;
        }
    } else {
        button(modal, 'Cancel').attrs.click();
        assert(!calls.some(args => args[0] === 'start'));
        view.handleUpload();
        inputs[inputs.length - 1].checked = keep;
        await button(modal, 'Upload firmware').attrs.click();
    }
    await button(modal, 'Upgrade firmware').attrs.click();
    assert.deepEqual(calls.find(args => args[0] === 'start'),
        ['start', keep ? 'keep' : 'clean', 'b'.repeat(64)]);
    assert.equal(modal.title, 'Upgrading firmware…');
    assert.doesNotMatch(JSON.stringify(modal.children), /\b(?:\d{1,3}\.){3}\d{1,3}\b/);
    if (!keep)
        assert.match(JSON.stringify(modal.children), /default address listed in the firmware release notes/);
    for (const phase of ['Preparing settings and additional packages…',
        'Writing the new system…', 'Updating boot files…', 'Restarting the device…']) {
        assert.equal(reconnects.length, 0, 'Do not reconnect before reboot');
        poll();
        await new Promise(setImmediate);
        assert.equal(modal.children[0].textContent, phase);
    }
    assert.deepEqual(reconnects, expectedHost ? [expectedHost] : []);
}

(async function() {
    await test(true, false, '192.168.2.253', '10.20.3.42:8443');
    await test(false, false, '192.168.2.253', '192.168.2.253');
    await test(false, false, '192.168.6.253', '192.168.6.253');
    await test(false, false, '999.0.0.1');
    await test(false, false, '');
    await test(true, true);
    await test(true, false, '192.168.2.253', '192.168.2.253', { change: true, extras: '2' });
    await test(false, false, '192.168.2.253', '10.20.3.42:8443', { change: true });
    await test(true, false, '192.168.2.253', null, { change: true, replaced: true });
    console.log('Upgrade view: localized progress, explicit mode changes, checksum and address-free prompts passed.');
})().catch(error => { console.error(error); process.exit(1); });
