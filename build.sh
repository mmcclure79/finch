#!/bin/sh
set -eu
cd "$(dirname "$0")"
python -m PyInstaller --onedir --name Finch --distpath ../portable --workpath /tmp/finch-work --specpath /tmp --paths "$PWD" "$PWD/portable.py"
cp IDENTITY.md easylist.txt easyprivacy.txt filters.txt Finch.png domains.txt allow.txt PORTABLE.md ../portable/Finch/
mkdir -p ../portable/Finch/Feather
cp Feather/feather.sh Feather/finch-identity.xml Feather/Feather.svg ../portable/Finch/Feather/
