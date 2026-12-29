#!/bin/sh
# Called by the Skill after the user confirms, existing compatible Python required.
set -eu
PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PATH
cd "$(dirname "$0")"
[ "$(uname -m)" = arm64 ] || { echo "仅支持 Apple 芯片 Mac" >&2; exit 2; }
engine=
for file in /usr/local/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3.12 /opt/homebrew/bin/python3.12 /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12; do
  [ -x "$file" ] || continue
  if codesign --verify --strict --all-architectures -R='anchor apple generic and certificate leaf[subject.OU] = "BMM5U3QVKW" and identifier "python3" and notarized' "$file" 2>/dev/null && "$file" -ISB -X pycache_prefix=/dev/null -c 'import sys;sys.path.insert(0,".");import runtime_loader;runtime_loader.verify_host();sys.exit(sys.version_info[:2]!=(3,12))'; then
    engine=$file; break
  fi
done
[ -n "$engine" ] || { echo "未找到受信、兼容的 Apple 芯片版 Python 3.12。请核实或升级现有环境。" >&2; exit 2; }
exec "$engine" -ISB -X utf8 -X pycache_prefix=/dev/null "$PWD/brain" runtime setup "$@"
