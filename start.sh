#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ] || [ ! -f node_modules/.package-lock.json ] ||
   [ requirements.txt -nt .venv/.orbit-installed ] || [ package-lock.json -nt .venv/.orbit-installed ]; then
    ./setup.sh
fi
exec .venv/bin/python -B application_server.py "$@"
