// SPDX-License-Identifier: GPL-2.0-only
// SPDX-FileCopyrightText: 2026 SpadesV
'use strict';
// Exercise the actual patched view without a browser or package operations.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const source = fs.readFileSync(process.argv[2], 'utf8');
const end = source.indexOf('return view.extend({');
assert(end > 0);
String.prototype.format = function(...args) {
    let index = 0;
    return this.replace(/%1024mB|%[hsd]/g, () => String(args[index++]));
};
const document = {
    querySelectorAll: () => [{parentNode:{style:{}},setAttribute(){},querySelector(){return {};}}],
    querySelector: () => ({value:'all'})
};
const E = (tag, attributes, children) => ({tag,attributes,children});
const test = new Function('L','rpc','document','E','_', source.slice(0,end) + `
    handlePage = function() {};
    return {packages, display, rows:currentDisplayRows,
        mode(value) { currentDisplayMode=value; },
        pins(value) { n1PackagePins=value; }};
`)({hasViewPermission:()=>true}, {declare:()=>()=>{}}, document,E,x=>x);
const name='luci-i18n-argon-config-zh-cn';
test.packages.installed.pkgs[name]={name,version:'3.1.4-r1',status:['installed'],size:1024};
test.packages.available.pkgs[name]={name,version:'26.298.29275~c84adb9',size:1024};
test.pins({[name]:'3.1.4-r1'});
test.mode('updates');test.display('');assert.equal(test.rows.length,0);
test.mode('available');test.display('');assert.equal(test.rows.length,1);
assert.equal(test.rows[0][1],'3.1.4-r1');assert.equal(test.rows[0][4].children,'Pinned version');
// Removing the real world constraint restores normal upgrade behavior.
test.pins({});test.mode('updates');test.display('');assert.equal(test.rows.length,1);
// Unrelated packages must still be offered updates.
test.packages.installed.pkgs.htop={name:'htop',version:'3.0',status:['installed'],size:1024};
test.packages.available.pkgs.htop={name:'htop',version:'3.1',size:1024};
test.pins({[name]:'3.1.4-r1'});test.display('');
assert.equal(test.rows.length,1);assert.equal(test.rows[0][0],'htop');
console.log('Pinned package display, explicit unpinning and unrelated updates passed.');
