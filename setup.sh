#!/bin/sh
# Jobs needs only Python and the local browser assets.
set -eu
umask 077
if [ "$#" -gt 1 ]; then
    echo 'Usage: ./setup.sh [--profile | --study | path-to-guide.pdf]' >&2
    exit 2
fi
guide=${1:-}
case "$guide" in
    /*|''|--profile|--study) ;;
    *) guide="$PWD/$guide" ;;
esac
cd "$(dirname "$0")"
if [ "$guide" = --profile ]; then
    [ -x .venv/bin/python ] || ./setup.sh
    exec .venv/bin/python -B candidate.py
fi
command -v npm >/dev/null || { echo "Install Node.js with npm first." >&2; exit 1; }
if command -v uv >/dev/null; then
    [ -x .venv/bin/python ] || uv venv .venv --python 3.14
    uv pip install --python .venv/bin/python -r requirements.txt
else
    python3 -c 'import sys; sys.exit(sys.version_info < (3,11))' 2>/dev/null ||
        { echo "Install uv or Python 3.11+ with venv." >&2; exit 1; }
    [ -x .venv/bin/python ] || python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
fi
npm ci --ignore-scripts --no-fund --no-audit
touch .venv/.orbit-installed
if [ -n "$guide" ]; then
    target=AI_Master_Combined_Sequential_Guide.pdf
    [ "$guide" != --study ] || guide="$target"
    .venv/bin/python - "$guide" "$target" <<'PY'
from pathlib import Path
from hashlib import file_digest
import sys
guide, target = map(Path, sys.argv[1:])
if not guide.is_file():
    sys.exit("The optional guide is not bundled. Pass your local course PDF to ./setup.sh or run ./start.sh for Jobs.")
with guide.open("rb") as file:
    if file_digest(file, "sha256").hexdigest() != "b912e2157799e6abf80b64f3c13fa5510038b2a7482e083a87c8e780af1e8809":
        sys.exit("This file does not match the supported course edition. Run ./start.sh for Jobs without the guide.")
if not target.exists() and not target.is_symlink():
    target.symlink_to(guide.resolve())
elif not guide.samefile(target):
    sys.exit("A different file exists at the guide path. Keep it or move it before linking a new PDF.")
PY
    if [ ! -f "$HOME/.local/share/interview-dashboard/guide.sqlite3" ]; then
        tesseract --list-langs 2>/dev/null | grep -qx eng || { echo 'Install Tesseract with English data to index the guide.' >&2; exit 1; }
        .venv/bin/python -B guide_index.py
    fi
fi
echo 'Start Orbit with ./start.sh'
