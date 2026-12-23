#!/bin/sh
set -eu
cd "$(dirname "$0")"
base=${XDG_DATA_HOME:-"$HOME/.local/share"}
case "$base" in /*) ;; *) exit 1;; esac
command -v update-mime-database >/dev/null || { echo "Install shared-mime-info first."; exit 1; }
xml="$base/mime/packages/finch-identity.xml"
svg="$base/icons/hicolor/scalable/mimetypes/application-x-finch-identity.svg"
case "${1:-}" in
 install)
    install -Dm644 finch-identity.xml "$xml"
    install -Dm644 Feather.svg "$svg"
    ;;
 remove)
    for pair in xml svg; do
      if [ "$pair" = xml ]; then target=$xml; source=finch-identity.xml; else target=$svg; source=Feather.svg; fi
      if cmp -s "$source" "$target"; then unlink "$target"; fi
    done ;;
 *) echo "Run sh feather.sh install or sh feather.sh remove"; exit 1;;
esac
update-mime-database "$base/mime"
touch "$base/icons/hicolor"
