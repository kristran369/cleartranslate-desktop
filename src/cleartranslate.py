#!/usr/bin/python3
"""Translate text between languages from the Linux desktop."""

import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
import threading
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ENDPOINT = "https://translate.googleapis.com/translate_a/t"
TEXT_LIMIT = 5000
LANGUAGES = {
    "vi": "Tiếng Việt",
    "en": "Tiếng Anh",
    "af": "Tiếng Afrikaans",
    "sq": "Tiếng Albania",
    "ar": "Tiếng Ả Rập",
    "bn": "Tiếng Bengal",
    "bg": "Tiếng Bulgaria",
    "ca": "Tiếng Catalan",
    "hr": "Tiếng Croatia",
    "da": "Tiếng Đan Mạch",
    "de": "Tiếng Đức",
    "et": "Tiếng Estonia",
    "tl": "Tiếng Filipino",
    "gu": "Tiếng Gujarati",
    "nl": "Tiếng Hà Lan",
    "ko": "Tiếng Hàn",
    "he": "Tiếng Hebrew",
    "hi": "Tiếng Hindi",
    "hu": "Tiếng Hungary",
    "el": "Tiếng Hy Lạp",
    "id": "Tiếng Indonesia",
    "kn": "Tiếng Kannada",
    "lv": "Tiếng Latvia",
    "lt": "Tiếng Litva",
    "ms": "Tiếng Mã Lai",
    "ml": "Tiếng Malayalam",
    "mr": "Tiếng Marathi",
    "no": "Tiếng Na Uy",
    "ru": "Tiếng Nga",
    "ja": "Tiếng Nhật",
    "fa": "Tiếng Ba Tư",
    "pl": "Tiếng Ba Lan",
    "fr": "Tiếng Pháp",
    "fi": "Tiếng Phần Lan",
    "pt": "Tiếng Bồ Đào Nha",
    "pa": "Tiếng Punjab",
    "ro": "Tiếng Romania",
    "cs": "Tiếng Séc",
    "sr": "Tiếng Serbia",
    "sk": "Tiếng Slovakia",
    "sl": "Tiếng Slovenia",
    "sw": "Tiếng Swahili",
    "ta": "Tiếng Tamil",
    "es": "Tiếng Tây Ban Nha",
    "te": "Tiếng Telugu",
    "th": "Tiếng Thái",
    "tr": "Tiếng Thổ Nhĩ Kỳ",
    "sv": "Tiếng Thụy Điển",
    "zh-CN": "Tiếng Trung (giản thể)",
    "zh-TW": "Tiếng Trung (phồn thể)",
    "uk": "Tiếng Ukraina",
    "ur": "Tiếng Urdu",
    "cy": "Tiếng Wales",
    "it": "Tiếng Ý",
}
SOURCE_LANGUAGES = {"auto": "Tự nhận diện", **LANGUAGES}
DEFAULT_SOURCE = "auto"
DEFAULT_TARGET = "vi"
PRIVACY_NOTICE = "Văn bản cần dịch được gửi tới Google Translate."


def settings_path():
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config_home / "cleartranslate-desktop" / "languages.json"


def load_languages():
    try:
        settings = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        settings = {}
    if not isinstance(settings, dict):
        settings = {}
    source = settings.get("source")
    target = settings.get("target")
    return (
        source if isinstance(source, str) and source in SOURCE_LANGUAGES else DEFAULT_SOURCE,
        target if isinstance(target, str) and target in LANGUAGES else DEFAULT_TARGET,
    )


def save_languages(source, target):
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    file = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    temporary = Path(file.name)
    try:
        with file:
            json.dump({"source": source, "target": target}, file)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def chunks(text):
    while len(text) > 440:
        boundary = 440
        for index in range(439, 299, -1):
            if text[index].isspace():
                boundary = index + 1
                break
        yield text[:boundary]
        text = text[boundary:]
    if text:
        yield text


def translate(text, source, target):
    if len(text) > TEXT_LIMIT:
        raise ValueError("Đoạn văn dài quá 5.000 ký tự. Hãy dịch từng phần.")
    if source == target:
        return text
    parts = []
    batches = []
    batch = []
    encoded_size = 0
    for piece in chunks(text):
        body = piece.strip()
        if not body:
            parts.append((piece, "", ""))
            continue
        start = piece.index(body)
        parts.append((piece[:start], body, piece[start + len(body):]))
        size = len(urlencode({"q": body})) + 1
        if batch and encoded_size + size > 5500:
            batches.append(batch)
            batch, encoded_size = [], 0
        batch.append(body)
        encoded_size += size
    if batch:
        batches.append(batch)
    translated = (result for group in batches for result in request_batch(group, source, target))
    return "".join(before + (next(translated).strip() if body else "") + after
                   for before, body, after in parts)


def request_batch(items, source, target):
    params = [("client", "dict-chrome-ex"), ("sl", source), ("tl", target)]
    params.extend(("q", item) for item in items)
    url = f"{ENDPOINT}?{urlencode(params)}"
    request = Request(url, headers={"Accept": "application/json", "Cache-Control": "no-store"})
    try:
        with urlopen(request, timeout=12) as response:
            data = json.loads(response.read(1_000_000))
    except HTTPError as error:
        message = ("Google Translate đang giới hạn lượt dịch. Hãy thử lại sau."
                   if error.code == 429 else f"Google Translate trả về lỗi {error.code}.")
        raise RuntimeError(message) from None
    except (URLError, OSError):
        raise RuntimeError("Không kết nối được Google Translate. Kiểm tra mạng rồi thử lại.") from None
    except (ValueError, UnicodeError):
        raise RuntimeError("Google Translate trả về dữ liệu không hợp lệ.") from None
    if not isinstance(data, list) or len(data) != len(items):
        raise RuntimeError("Google Translate trả về dữ liệu không hợp lệ.")
    results = [item[0] if isinstance(item, list) and item else item for item in data]
    if not all(isinstance(item, str) for item in results):
        raise RuntimeError("Google Translate trả về dữ liệu không hợp lệ.")
    return results


def desktop(args, source_language, target_language):
    import gi
    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    class TranslatorWindow(Gtk.Window):
        def __init__(self):
            super().__init__(title="ClearTranslate")
            self.set_default_size(490, 350)
            self.set_position(Gtk.WindowPosition.CENTER)
            self.set_border_width(16)
            self.set_icon_name("accessories-dictionary")
            self.connect("destroy", Gtk.main_quit)
            self.connect("key-press-event", self.on_key)
            self.generation = 0
            self.clipboard_read = 0
            self.test_failed = False

            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            self.add(outer)
            self.source_language = self.add_language(outer, "Ngôn ngữ nguồn", SOURCE_LANGUAGES, source_language)
            self.source = self.add_text(outer, editable=True, height=105)
            self.source.get_buffer().connect("changed", self.source_changed)
            self.target_language = self.add_language(outer, "Dịch sang", LANGUAGES, target_language)
            self.result = self.add_text(outer, editable=False, height=115)
            self.status = Gtk.Label(label=PRIVACY_NOTICE, xalign=0)
            self.status.set_line_wrap(True)
            outer.pack_start(self.status, False, False, 2)
            buttons = Gtk.Box(spacing=8)
            outer.pack_start(buttons, False, False, 0)
            paste = Gtk.Button.new_with_label("Dùng nội dung đã sao chép")
            paste.connect("clicked", lambda *_: self.get_clipboard(Gdk.SELECTION_CLIPBOARD))
            buttons.pack_start(paste, False, False, 0)
            self.copy = Gtk.Button.new_with_label("Sao chép bản dịch")
            self.copy.set_sensitive(False)
            self.copy.connect("clicked", self.copy_result)
            buttons.pack_end(self.copy, False, False, 0)
            self.go = Gtk.Button.new_with_label("Dịch")
            self.go.get_style_context().add_class("suggested-action")
            self.go.connect("clicked", self.start)
            buttons.pack_end(self.go, False, False, 0)
            self.source_language.connect("changed", self.language_changed)
            self.target_language.connect("changed", self.language_changed)

        def open(self):
            if self.get_visible():
                return
            self.show_all()
            self.go.grab_focus()
            self.present()

        @staticmethod
        def add_language(parent, title, languages, selected):
            row = Gtk.Box(spacing=8)
            parent.pack_start(row, False, False, 0)
            label = Gtk.Label(label=title, xalign=0)
            row.pack_start(label, False, False, 0)
            chooser = Gtk.ComboBoxText()
            for code, name in languages.items():
                chooser.append(code, name)
            chooser.set_active_id(selected)
            label.set_mnemonic_widget(chooser)
            row.pack_end(chooser, False, False, 0)
            return chooser

        @staticmethod
        def add_text(parent, editable, height):
            text = Gtk.TextView(editable=editable, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            text.set_left_margin(8)
            text.set_right_margin(8)
            text.set_top_margin(7)
            text.set_bottom_margin(7)
            text.set_cursor_visible(editable)
            text.get_accessible().set_name("Văn bản cần dịch" if editable else "Bản dịch")
            scroller = Gtk.ScrolledWindow()
            scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroller.set_min_content_height(height)
            scroller.set_shadow_type(Gtk.ShadowType.IN)
            scroller.add(text)
            parent.pack_start(scroller, True, True, 0)
            return text

        @staticmethod
        def text(view):
            buffer = view.get_buffer()
            return buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False).strip()

        def source_changed(self, *_):
            self.clipboard_read += 1
            self.clear_result()

        def clear_result(self):
            self.generation += 1
            self.result.get_buffer().set_text("")
            self.copy.set_sensitive(False)
            self.go.set_sensitive(True)
            self.status.set_text(PRIVACY_NOTICE)

        def language_changed(self, *_):
            self.clear_result()
            try:
                save_languages(self.source_language.get_active_id(), self.target_language.get_active_id())
            except OSError:
                self.status.set_text("Không lưu được lựa chọn ngôn ngữ.")

        def get_clipboard(self, selection):
            self.clipboard_read += 1
            pending = self.clipboard_read
            self.status.set_text("Đang lấy văn bản…")

            def received(_clipboard, text, _data):
                if self.clipboard_read != pending:
                    return
                self.clipboard_read += 1
                self.open()
                if text and text.strip():
                    self.source.get_buffer().set_text(text.strip())
                    self.start()
                else:
                    self.status.set_text("Chưa có văn bản. Bạn có thể nhập, dán hoặc sao chép rồi thử lại.")

            def timed_out():
                if self.clipboard_read == pending:
                    self.clipboard_read += 1
                    self.open()
                    self.status.set_text("Không lấy được văn bản. Hãy sao chép hoặc dán vào ô nhập.")
                return GLib.SOURCE_REMOVE

            Gtk.Clipboard.get(selection).request_text(received, None)
            GLib.timeout_add_seconds(3, timed_out)

        def start(self, *_):
            text = self.text(self.source)
            if not text:
                self.status.set_text("Nhập hoặc chọn văn bản để dịch.")
                self.source.grab_focus()
                return
            self.generation += 1
            pending = self.generation
            self.go.set_sensitive(False)
            self.copy.set_sensitive(False)
            self.result.get_buffer().set_text("")
            source = self.source_language.get_active_id()
            target = self.target_language.get_active_id()
            self.status.set_text("Đang dịch bằng Google Translate…")

            def run():
                try:
                    result = translate(text, source, target)
                except (RuntimeError, ValueError) as error:
                    GLib.idle_add(self.finished, pending, "", str(error))
                else:
                    message = ("Ngôn ngữ nguồn và đích giống nhau." if source == target
                               else "Đã dịch · Google Translate")
                    GLib.idle_add(self.finished, pending, result, "", message)

            threading.Thread(target=run, daemon=True).start()

        def finished(self, generation, result, error, message=""):
            if generation == self.generation:
                self.result.get_buffer().set_text(result)
                self.go.set_sensitive(True)
                self.copy.set_sensitive(bool(result))
                self.status.set_text(error or message)
                if args.gui_test:
                    if error:
                        print(error, file=sys.stderr, flush=True)
                        self.test_failed = True
                    else:
                        print(result, flush=True)
                    self.destroy()
            return GLib.SOURCE_REMOVE

        def copy_result(self, *_):
            clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clipboard.set_text(self.text(self.result), -1)
            clipboard.store()
            self.status.set_text("Đã sao chép bản dịch.")

        def on_key(self, _window, event):
            if event.keyval == Gdk.KEY_Escape:
                self.destroy()
                return True
            if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and event.state & Gdk.ModifierType.CONTROL_MASK:
                self.start()
                return True
            return False

    if not Gtk.init_check()[0]:
        raise RuntimeError("Không mở được cửa sổ ClearTranslate trong phiên desktop hiện tại.")
    window = TranslatorWindow()

    def initialize():
        if args.text:
            window.open()
            window.source.get_buffer().set_text(args.text)
            window.start()
        elif args.selection:
            window.get_clipboard(Gdk.SELECTION_PRIMARY)
        elif args.clipboard:
            window.get_clipboard(Gdk.SELECTION_CLIPBOARD)
        else:
            window.open()
        return GLib.SOURCE_REMOVE

    GLib.idle_add(initialize)
    Gtk.main()
    return int(window.test_failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--selection", action="store_true", help="Translate the X11 primary selection")
    source.add_argument("--clipboard", action="store_true", help="Translate the clipboard")
    source.add_argument("--text", help="Translate the given text")
    parser.add_argument("--source", choices=SOURCE_LANGUAGES, metavar="LANG",
                        help="Source language code or auto")
    parser.add_argument("--target", choices=LANGUAGES, metavar="LANG",
                        help="Target language code, for example vi, en, or ja")
    parser.add_argument("--plain", action="store_true", help="Write translation to stdout with --text")
    parser.add_argument("--gui-test", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if (args.plain or args.gui_test) and not args.text:
        parser.error("--plain and --gui-test require --text")
    saved_source, saved_target = load_languages()
    source_language = args.source or saved_source
    target_language = args.target or saved_target
    try:
        if args.plain:
            print(translate(args.text, source_language, target_language))
        else:
            return desktop(args, source_language, target_language)
    except (RuntimeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
