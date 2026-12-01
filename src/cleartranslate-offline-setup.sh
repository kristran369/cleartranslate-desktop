#!/bin/sh
# Install and start the local LibreTranslate service.
set -eu

case "${1:-}" in
    ""|--all) ;;
    *) echo "Usage: cleartranslate-offline-setup [--all]" >&2; exit 2 ;;
esac
if [ "$#" -gt 1 ]; then
    echo "Usage: cleartranslate-offline-setup [--all]" >&2
    exit 2
fi

if [ "$(id -u)" -eq 0 ]; then
    echo "Run this command from your desktop account without sudo." >&2
    exit 1
fi

uv=$(command -v uv || true)
if [ -z "$uv" ] && [ -x "$HOME/.local/bin/uv" ]; then
    uv="$HOME/.local/bin/uv"
fi
if [ -z "$uv" ]; then
    echo "Install uv before running this command. See https://docs.astral.sh/uv/getting-started/installation/" >&2
    exit 1
fi

base="$HOME/.local/share/cleartranslate-linux/libretranslate"
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
service=cleartranslate-offline.service
mkdir -p "$base" "$unit_dir"
"$uv" venv --allow-existing --python /usr/bin/python3 "$base/venv"
"$uv" pip install --python "$base/venv/bin/python" 'libretranslate==1.10.0'

XDG_DATA_HOME="$base/data" XDG_CACHE_HOME="$base/cache" XDG_CONFIG_HOME="$base/config" \
    "$base/venv/bin/python" -u - "${1:-}" <<'PY'
from concurrent.futures import ThreadPoolExecutor
import sys

from argostranslate import package
from minisbd import download_models

common = {"en", "vi", "es", "fr", "de", "zh", "zt", "ja", "ko", "th", "it", "pt", "id"}
package.update_package_index()
available = {}
for model in package.get_available_packages():
    pair = (model.from_code, model.to_code)
    if model.type == "translate" and (sys.argv[1] == "--all" or set(pair) <= common):
        available[pair] = model

installed = {(model.from_code, model.to_code) for model in package.get_installed_packages()}
pending = [model for pair, model in available.items() if pair not in installed]
print(f"{len(pending)} translation models to download.", flush=True)


def install(model):
    model.install()
    print(f"Installed {model.get_description()}", flush=True)


if pending:
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(install, pending))

installed = {(model.from_code, model.to_code) for model in package.get_installed_packages()}
if not {("en", "vi"), ("vi", "en")} <= installed:
    raise SystemExit("Could not install both English/Vietnamese translation models.")
download_models(sorted({code for pair in installed for code in pair}), print)
PY

unit=$(mktemp "$unit_dir/.$service.XXXXXX")
trap 'rm -f -- "$unit"' EXIT
cat >"$unit" <<'UNIT'
[Unit]
Description=ClearTranslate offline translation (LibreTranslate)

[Service]
Environment="XDG_DATA_HOME=%h/.local/share/cleartranslate-linux/libretranslate/data"
Environment="XDG_CACHE_HOME=%h/.local/share/cleartranslate-linux/libretranslate/cache"
Environment="XDG_CONFIG_HOME=%h/.local/share/cleartranslate-linux/libretranslate/config"
Environment=ARGOS_CHUNK_TYPE=MINISBD
Environment=PYTHONUNBUFFERED=1
ExecStart="%h/.local/share/cleartranslate-linux/libretranslate/venv/bin/libretranslate" --host 127.0.0.1 --port 17652 --disable-web-ui --disable-files-translation --threads 2
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
UNIT
mv -f -- "$unit" "$unit_dir/$service"
systemctl --user daemon-reload
systemctl --user enable "$service"
systemctl --user restart "$service"
echo 'Select LibreTranslate (ngoại tuyến) in ClearTranslate.'
