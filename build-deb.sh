#!/bin/sh
# Build the ClearTranslate Debian package with standard Linux packaging tools.
set -eu
umask 022

source_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
output_dir=${1:-"$source_dir/dist"}
mkdir -p -- "$output_dir"
output_dir=$(CDPATH='' cd -- "$output_dir" && pwd)
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
trap 'exit 1' HUP INT TERM

install -d -m 0755 "$stage/DEBIAN" "$stage/usr/bin" "$stage/usr/share/applications" \
  "$stage/usr/share/doc/cleartranslate-desktop"
chmod 0755 "$stage"
install -m 0644 "$source_dir/packaging/control" "$stage/DEBIAN/control"
install -m 0755 "$source_dir/src/cleartranslate.py" "$stage/usr/bin/cleartranslate"
install -m 0755 "$source_dir/src/cleartranslate-shortcuts.py" "$stage/usr/bin/cleartranslate-shortcuts"
install -m 0755 "$source_dir/src/cleartranslate-offline-setup.sh" "$stage/usr/bin/cleartranslate-offline-setup"
install -m 0644 "$source_dir/packaging/io.cleartranslate.LinuxDesktop.desktop" "$stage/usr/share/applications/"
install -m 0644 "$source_dir/packaging/README" "$stage/usr/share/doc/cleartranslate-desktop/README"
install -m 0644 "$source_dir/LICENSE" "$stage/usr/share/doc/cleartranslate-desktop/copyright"

(
  cd -- "$stage"
  LC_ALL=C find usr -type f -print0 | LC_ALL=C sort -z | xargs -0 md5sum > DEBIAN/md5sums
)
version=$(sed -n 's/^Version: //p' "$stage/DEBIAN/control")
dpkg-deb --root-owner-group --build "$stage" "$output_dir/cleartranslate-desktop_${version}_all.deb"
