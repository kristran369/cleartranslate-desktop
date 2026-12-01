"""Unit tests for src/cleartranslate-shortcuts.py with a fake xfconf store (no Xfce needed)."""

import unittest
from unittest import mock

from helpers import load

sc = load("cleartranslate-shortcuts.py", "cleartranslate_shortcuts")

SELECTION = "/commands/custom/<Primary><Alt>y"
CLIPBOARD = "/commands/custom/<Primary><Shift><Alt>y"


class FakeXfconf:
    """Behaves like `xfconf-query -c xfce4-keyboard-shortcuts` on a dict."""

    def __init__(self, store=None, refuse_write=None):
        """refuse_write: a property whose write "succeeds" but stores a different value."""
        self.store = dict(store or {})
        self.refuse_write = refuse_write

    def __call__(self, *args):
        if args == ("-l",):
            return "\n".join(self.store)
        prop = args[1]
        if len(args) == 2:
            if prop not in self.store:
                raise RuntimeError(f"Property {prop} does not exist")
            return self.store[prop]
        if args[2] == "-r":
            self.store.pop(prop, None)
            return ""
        value = args[-1]
        if "-n" not in args and prop not in self.store:
            raise RuntimeError(f"Property {prop} does not exist")
        self.store[prop] = "something else" if prop == self.refuse_write else value
        return ""


class KeyIdentity(unittest.TestCase):
    def test_modifier_names_and_order_do_not_matter(self):
        same = ("/commands/custom/<Primary><Alt>y", "/xfwm4/custom/<Control><Alt>Y",
                "/commands/custom/<Alt><Ctrl>y", "/commands/custom/<Mod1><Primary>y")
        for prop in same:
            with self.subTest(prop=prop):
                self.assertEqual(sc.key_identity(prop), sc.key_identity("<Primary><Alt>y"))
        self.assertNotEqual(sc.key_identity(CLIPBOARD), sc.key_identity("<Primary><Alt>y"))


class Configure(unittest.TestCase):
    def run_with(self, fake, action):
        with mock.patch.object(sc, "xfconf", fake):
            sc.configure(action)
        return fake.store

    def test_enable_adds_both_shortcuts_and_is_repeatable(self):
        fake = FakeXfconf({"/commands/custom/<Super>e": "thunar"})
        expected = {
            "/commands/custom/<Super>e": "thunar",
            SELECTION: "/usr/bin/cleartranslate --selection",
            CLIPBOARD: "/usr/bin/cleartranslate --clipboard",
        }
        self.assertEqual(self.run_with(fake, "enable"), expected)
        self.assertEqual(self.run_with(fake, "enable"), expected)

    def test_remove_only_removes_our_shortcuts(self):
        fake = FakeXfconf({
            SELECTION: "/usr/bin/cleartranslate --selection",
            CLIPBOARD: "some-other-app",
            "/commands/custom/<Super>e": "thunar",
        })
        self.assertEqual(self.run_with(fake, "remove"),
                         {CLIPBOARD: "some-other-app", "/commands/custom/<Super>e": "thunar"})

    def test_key_used_by_another_app_is_not_overwritten(self):
        start = {CLIPBOARD: "some-other-app"}
        fake = FakeXfconf(start)
        with mock.patch.object(sc, "xfconf", fake):
            with self.assertRaisesRegex(RuntimeError, "ứng dụng khác"):
                sc.configure("enable")
        self.assertEqual(fake.store, start)

    def test_window_manager_binding_on_the_same_key_is_a_conflict(self):
        start = {"/xfwm4/custom/<Control><Alt>y": "maximize_window_key"}
        fake = FakeXfconf(start)
        with mock.patch.object(sc, "xfconf", fake):
            with self.assertRaises(RuntimeError):
                sc.configure("enable")
        self.assertEqual(fake.store, start)

    def test_old_standalone_install_is_migrated(self):
        with mock.patch.dict("os.environ", {"XDG_DATA_HOME": "/data"}):
            old = "/usr/bin/python3 /data/cleartranslate-linux/cleartranslate.py --selection"
            fake = FakeXfconf({SELECTION: old})
            store = self.run_with(fake, "enable")
        self.assertEqual(store[SELECTION], "/usr/bin/cleartranslate --selection")

    def test_failed_write_is_rolled_back(self):
        fake = FakeXfconf({"/commands/custom/<Super>e": "thunar"}, refuse_write=CLIPBOARD)
        with mock.patch.object(sc, "xfconf", fake):
            with self.assertRaisesRegex(RuntimeError, "Không xác nhận"):
                sc.configure("enable")
        self.assertEqual(fake.store, {"/commands/custom/<Super>e": "thunar"})


if __name__ == "__main__":
    unittest.main()
