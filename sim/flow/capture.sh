#!/usr/bin/env bash
# Capture only this demo pipeline. No shell history, TTY or unrelated processes.
set -euo pipefail
cd "$(dirname "$0")/../../build/soc/flow"
umask 077
strace -f -yy -xx -s 64 -e trace=read,write -o host.log \
    bash --noprofile --norc -c 'set -o pipefail; printf "A 你\n" | ./pair --chat' > rtl.log
grep -Fx 'B received 你' rtl.log
