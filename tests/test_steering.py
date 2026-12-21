#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the N1 steering hook with isolated UCI, helper and queue files."""
import os
import subprocess
import tempfile
from pathlib import Path

files = Path(__file__).resolve().parents[1] / 'files/common'
preset = (files / 'etc/uci-defaults/zz-spadesv-n1').read_text()
assert "set network.globals.steering_flows='32768'" in preset
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    def tool(name, body):
        p = root / name
        p.write_text('#!/bin/sh\nset -eu\n' + body)
        p.chmod(0o755)
    tool('uci', """case "$3" in
        'network.@globals[0].packet_steering') echo "$MODE" ;;
        'network.@globals[0].steering_flows') echo "$FLOWS" ;;
        *) exit 1 ;;
    esac
    """)
    tool('irq', 'echo "$N1_RFS_FLOWS" > result')
    tool('native', '''case "$*" in
        0) count=0 ;;
        "-l $FLOWS 2") count="$FLOWS" ;;
        *) exit 1 ;;
    esac
    echo "$count" > net/eth0/queues/rx-0/rps_flow_cnt
    ''')
    tool('logger', 'exit 0')
    (root/'net/eth0/device').mkdir(parents=True)
    (root/'net/eth0/queues/rx-0').mkdir(parents=True)
    hook = (files/'usr/libexec/platform/packet-steering.sh').read_text()
    hook = hook.replace('/usr/bin/perl /usr/sbin/balethirq.pl', './irq')
    hook = hook.replace('/usr/libexec/network/packet-steering.uc', './native')
    hook = hook.replace('/sys/class/net/', './net/').replace('/proc/sys/net/core/rps_sock_flow_entries', 'result')
    for mode, flows, expected in [('1','32768','32768'), ('1','128','128'), ('1','','0'),
                                  ('2','256','256'), ('0','32768','0'), ('1','65537',None),
                                  ('1','-1',None), ('3','128',None)]:
        (root/'result').unlink(missing_ok=True)
        env = dict(os.environ, PATH=tmp+':'+os.environ['PATH'], MODE=mode, FLOWS=flows)
        result = subprocess.run(['sh','-c',hook], cwd=root, env=env)
        assert (result.returncode == 0) == (expected is not None), (mode, flows)
        if expected is not None:
            assert (root/'result').read_text().strip() == expected
        else:
            assert not (root/'result').exists()
print('N1 steering defaults, user changes, disabled, all-CPU and invalid inputs passed.')
