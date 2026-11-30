#!/bin/sh
# Offline pip install into a fresh venv: a realistic agent "setup" step.
set -e
start=$(date +%s.%N)
python3 -m venv /work/venv
/work/venv/bin/pip install -q --no-index --find-links /wheels requests rich pyyaml jinja2 attrs pytest
end=$(date +%s.%N)
echo "{\"pip_install_s\": $(echo "$end - $start" | python3 -c 'import sys; print(round(eval(sys.stdin.read()),3))')}"
