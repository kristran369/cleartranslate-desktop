#!/usr/bin/python3
"""Enable or remove the bundled ClearTranslate shortcuts for the current Xfce user."""

import argparse
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

CHANNEL = "xfce4-keyboard-shortcuts"
KEYS = {
    "<Primary><Alt>y": "--selection",
    "<Primary><Shift><Alt>y": "--clipboard",
}
COMMAND = "/usr/bin/cleartranslate"


def xfconf(*arguments):
    try:
        result = subprocess.run(
            ["xfconf-query", "-c", CHANNEL, *arguments],
            capture_output=True, text=True, check=False,
        )
    except FileNotFoundError:
        raise RuntimeError("Cần Xfce và xfconf-query để thiết lập phím tắt.") from None
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Xfce không áp dụng được thay đổi.")
    return result.stdout.strip()


def key_identity(property_name):
    accelerator = property_name.rsplit("/", 1)[-1].lower()
    aliases = {"ctrl": "primary", "control": "primary", "mod1": "alt"}
    modifiers = (aliases.get(key, key) for key in re.findall(r"<([^>]+)>", accelerator))
    return frozenset(modifiers), re.sub(r"<[^>]+>", "", accelerator)


def previous_installation(command, option):
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    old_app = data_home / "cleartranslate-linux" / "cleartranslate.py"
    try:
        return shlex.split(command) == ["/usr/bin/python3", str(old_app), option]
    except ValueError:
        return False


def set_binding(prop, value, *, new=False):
    if new:
        xfconf("-p", prop, "-n", "-t", "string", "-s", value)
    else:
        xfconf("-p", prop, "-s", value)


def configure(action):
    properties = xfconf("-l").splitlines()
    changes = []
    for key, option in KEYS.items():
        expected = f"{COMMAND} {option}"
        matches = [p for p in properties
                   if p.startswith(("/commands/custom/", "/xfwm4/custom/"))
                   and key_identity(p) == key_identity(key)]
        if action == "enable" and len(matches) > 1:
            raise RuntimeError(f"Có nhiều cấu hình cho phím {key}. Không thay đổi.")
        current_property = matches[0] if matches else f"/commands/custom/{key}"
        old = xfconf("-p", current_property) if matches else None

        if action == "remove":
            if current_property.startswith("/commands/custom/") and old == expected:
                changes.append((current_property, old, None))
        elif old is None or (current_property.startswith("/commands/custom/")
                             and previous_installation(old, option)):
            changes.append((current_property, old, expected))
        elif old != expected or not current_property.startswith("/commands/custom/"):
            raise RuntimeError(f"Phím {key} đang được dùng bởi ứng dụng khác. Không thay đổi.")

    applied = []
    try:
        for prop, old, new in changes:
            if new is None:
                xfconf("-p", prop, "-r")
            else:
                set_binding(prop, new, new=old is None)
            applied.append((prop, old, new))
            if new is not None and xfconf("-p", prop) != new:
                raise RuntimeError(f"Không xác nhận được {prop}.")
    except RuntimeError:
        for prop, old, new in reversed(applied):
            try:
                if old is None:
                    xfconf("-p", prop, "-r")
                else:
                    set_binding(prop, old, new=new is None)
            except RuntimeError as error:
                print(f"Không khôi phục được {prop}: {error}", file=sys.stderr)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("enable", "remove"))
    args = parser.parse_args()
    if os.geteuid() == 0:
        print("Hãy chạy lệnh này bằng tài khoản desktop, không dùng sudo.", file=sys.stderr)
        return 1
    if "XFCE" not in os.environ.get("XDG_CURRENT_DESKTOP", "").upper():
        print("Thiết lập tự động này dành cho Xfce.", file=sys.stderr)
        return 1
    try:
        configure(args.action)
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 1
    if args.action == "enable":
        print("ClearTranslate: Ctrl+Alt+Y để dịch phần bôi đen.")
        print("ClearTranslate: Ctrl+Alt+Shift+Y để dịch nội dung đã sao chép.")
    else:
        print("Đã gỡ các phím tắt trỏ đến gói ClearTranslate.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
