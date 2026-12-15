#!/bin/sh
# Install a local checkout without committing or duplicating the private guide.
set -eu
umask 077
if [ "$#" -gt 1 ]; then
    echo 'Usage: ./setup.sh [path-to-guide.pdf]' >&2
    exit 2
fi
guide=${1:-}
case "$guide" in
    /*|'') ;;
    *) guide="$PWD/$guide" ;;
esac
cd "$(dirname "$0")"
target=AI_Master_Combined_Sequential_Guide.pdf
guide=${guide:-"$target"}
if [ ! -f "$guide" ] || [ ! -r "$guide" ]; then
    echo 'Pass the local 10,402-page guide to ./setup.sh. The books are outside Git.' >&2
    exit 1
fi
for required in uv npm tesseract shasum; do
    command -v "$required" >/dev/null || { echo "Install $required first." >&2; exit 1; }
done
tesseract --list-langs 2>/dev/null | grep -qx eng || { echo 'Install English data for Tesseract.' >&2; exit 1; }
expected=b912e2157799e6abf80b64f3c13fa5510038b2a7482e083a87c8e780af1e8809
actual=$(shasum -a 256 < "$guide")
if [ "${actual%% *}" != "$expected" ]; then
    echo 'This PDF differs from the edition used to build the course. No files changed.' >&2
    exit 1
fi
if [ -e "$target" ] || [ -L "$target" ]; then
    [ "$guide" -ef "$target" ] || { echo 'A different guide already exists here. No files changed.' >&2; exit 1; }
else
    ln -s "$guide" "$target"
fi
if [ ! -x .venv/bin/python ]; then
    uv venv .venv --python 3.14
fi
uv pip install --python .venv/bin/python -r requirements.txt
npm ci --ignore-scripts --no-fund --no-audit
echo 'Run .venv/bin/python -B application_server.py to open Orbit.'
