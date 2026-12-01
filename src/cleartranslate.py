#!/usr/bin/python3
"""Translate text between languages from the Linux desktop."""

import argparse
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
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
LOCAL_PORT = 17652
ENGINES = {"libre": "LibreTranslate (ngoại tuyến)", "google": "Google Translate"}
NOTICES = {
    "libre": "LibreTranslate xử lý văn bản trên máy này.",
    "google": "Văn bản cần dịch được gửi tới Google Translate.",
}
LOCAL_BASE = {code: (LANGUAGES[code], {"en", "vi"}) for code in ("en", "vi")}
LOCAL_LABELS = {
    "zh-Hans": LANGUAGES["zh-CN"], "zh-Hant": LANGUAGES["zh-TW"],
    "pt-BR": "Tiếng Bồ Đào Nha (Brazil)",
    "nb": LANGUAGES["no"],
}


def valid_code(code):
    return isinstance(code, str) and re.fullmatch(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?", code) is not None


def local_catalog():
    try:
        data = local_json("GET", "/languages", timeout=1)
    except RuntimeError:
        return LOCAL_BASE
    catalog = {}
    for entry in data if isinstance(data, list) else ():
        if not isinstance(entry, dict) or not valid_code(entry.get("code")):
            continue
        code = entry["code"]
        name, targets = entry.get("name"), entry.get("targets")
        if not isinstance(name, str) or not isinstance(targets, list):
            continue
        label = LOCAL_LABELS.get(code, LANGUAGES.get(code, name))
        catalog[code] = (label, {target for target in targets if valid_code(target)})
    return catalog or LOCAL_BASE


def language_options(engine, catalog=None, source="auto"):
    if engine == "google":
        return SOURCE_LANGUAGES, LANGUAGES
    catalog = catalog or LOCAL_BASE
    codes = sorted(catalog, key=lambda code: (code not in ("vi", "en"), catalog[code][0].casefold()))
    names = {code: catalog[code][0] for code in codes}
    sources = {"auto": SOURCE_LANGUAGES["auto"], **names}
    reachable = catalog[source][1] if source in catalog else names
    return sources, {code: name for code, name in names.items() if code in reachable} or names


def settings_path():
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config_home / "cleartranslate-desktop" / "languages.json"


def load_settings():
    try:
        settings = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        settings = {}
    if not isinstance(settings, dict):
        settings = {}
    valid = {}
    for key, options, default in (
        ("engine", ENGINES, "google"),
        ("source", SOURCE_LANGUAGES, DEFAULT_SOURCE),
        ("target", LANGUAGES, DEFAULT_TARGET),
    ):
        value = settings.get(key)
        valid[key] = value if isinstance(value, str) and value in options else default
    local_source = settings.get("local_source")
    local_target = settings.get("local_target")
    valid["local_source"] = local_source if local_source == "auto" or valid_code(local_source) else "en"
    valid["local_target"] = local_target if valid_code(local_target) else DEFAULT_TARGET
    return valid


def save_settings(changes):
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    settings = load_settings()
    settings.update(changes)
    file = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    temporary = Path(file.name)
    try:
        with file:
            json.dump(settings, file)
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


def translate(text, source, target, engine="google"):
    if len(text) > TEXT_LIMIT:
        raise ValueError("Đoạn văn dài quá 5.000 ký tự. Hãy dịch từng phần.")
    if source == target or not text.strip():
        return text
    if engine == "libre":
        return translate_local(text, source, target)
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


def translate_local(text, source, target):
    data = local_json("POST", "/translate", {"q": text, "source": source, "target": target})
    if not isinstance(data, dict) or not isinstance(data.get("translatedText"), str):
        raise RuntimeError("LibreTranslate trả về dữ liệu không hợp lệ.")
    return data["translatedText"]


def local_json(method, path, body=None, timeout=60):
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    connection = HTTPConnection("127.0.0.1", LOCAL_PORT, timeout=timeout)
    try:
        connection.request(method, path, body=payload,
                           headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status == 400 and method == "POST":
            raise RuntimeError("LibreTranslate không dịch được cặp này. Hãy kiểm tra mô hình đã cài.")
        if response.status != 200:
            raise RuntimeError(f"LibreTranslate trả về lỗi {response.status}.")
        return json.loads(response.read(1_000_000))
    except (OSError, HTTPException):
        raise RuntimeError("Không kết nối được LibreTranslate. Kiểm tra dịch vụ ngoại tuyến trên máy.") from None
    except (ValueError, UnicodeError):
        raise RuntimeError("LibreTranslate trả về dữ liệu không hợp lệ.") from None
    finally:
        connection.close()


def language_keys(engine):
    return ("local_source", "local_target") if engine == "libre" else ("source", "target")


def desktop(args, engine, source_language, target_language, catalog=None):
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
            self.local_catalog = catalog
            sources, _ = language_options(engine, self.local_catalog)
            active_source = source_language if source_language in sources else "auto"
            sources, targets = language_options(engine, self.local_catalog, active_source)
            self.engine = self.add_chooser(outer, "Bộ dịch", ENGINES, engine)
            self.source_language = self.add_chooser(outer, "Ngôn ngữ nguồn", sources, active_source)
            self.source = self.add_text(outer, editable=True, height=105)
            self.source.get_buffer().connect("changed", self.source_changed)
            self.target_language = self.add_chooser(outer, "Dịch sang", targets, target_language)
            self.result = self.add_text(outer, editable=False, height=115)
            self.status = Gtk.Label(label=NOTICES[engine], xalign=0)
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
            self.source_handler = self.source_language.connect("changed", self.language_changed, 0)
            self.target_handler = self.target_language.connect("changed", self.language_changed, 1)
            self.engine.connect("changed", self.engine_changed)

        def open(self):
            if self.get_visible():
                return
            self.show_all()
            self.go.grab_focus()
            self.present()

        @staticmethod
        def add_chooser(parent, title, options, selected):
            row = Gtk.Box(spacing=8)
            parent.pack_start(row, False, False, 0)
            label = Gtk.Label(label=title, xalign=0)
            row.pack_start(label, False, False, 0)
            chooser = Gtk.ComboBoxText()
            TranslatorWindow.set_options(chooser, options, selected)
            label.set_mnemonic_widget(chooser)
            row.pack_end(chooser, False, False, 0)
            return chooser

        @staticmethod
        def set_options(chooser, options, selected):
            chooser.remove_all()
            for code, name in options.items():
                chooser.append(code, name)
            if not chooser.set_active_id(selected):
                fallback = DEFAULT_TARGET if DEFAULT_TARGET in options else next(iter(options))
                chooser.set_active_id(fallback)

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
            self.status.set_text(NOTICES[self.engine.get_active_id()])

        def update_settings(self, changes):
            self.clear_result()
            try:
                save_settings(changes)
            except OSError:
                self.status.set_text("Không lưu được tùy chọn dịch.")

        def language_changed(self, chooser, index):
            engine = self.engine.get_active_id()
            source_key, target_key = language_keys(engine)
            code = chooser.get_active_id()
            if index == 0 and engine == "libre":
                selected_target = self.target_language.get_active_id()
                self.configure_targets(engine, code, selected_target)
                self.update_settings({source_key: code, target_key: self.target_language.get_active_id()})
            else:
                key = source_key if index == 0 else target_key
                self.update_settings({key: code})

        def configure_targets(self, engine, source, target):
            _, targets = language_options(engine, self.local_catalog, source)
            with self.target_language.handler_block(self.target_handler):
                self.set_options(self.target_language, targets, target)

        def engine_changed(self, chooser):
            engine = chooser.get_active_id()
            if engine == "libre":
                self.local_catalog = local_catalog()
            settings = load_settings()
            source_key, target_key = language_keys(engine)
            sources, _ = language_options(engine, self.local_catalog)
            with self.source_language.handler_block(self.source_handler):
                source = settings[source_key] if settings[source_key] in sources else "auto"
                self.set_options(self.source_language, sources, source)
            self.configure_targets(engine, self.source_language.get_active_id(), settings[target_key])
            self.update_settings({"engine": engine})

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
            engine = self.engine.get_active_id()
            self.status.set_text(f"Đang dịch bằng {ENGINES[engine]}…")

            def run():
                try:
                    result = translate(text, source, target, engine)
                except (RuntimeError, ValueError) as error:
                    GLib.idle_add(self.finished, pending, "", str(error))
                else:
                    message = ("Ngôn ngữ nguồn và đích giống nhau." if source == target
                               else f"Đã dịch · {ENGINES[engine]}")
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
    parser.add_argument("--engine", choices=ENGINES, help="Override the saved translation engine")
    parser.add_argument("--source", metavar="LANG",
                        help="Source language code or auto")
    parser.add_argument("--target", metavar="LANG",
                        help="Target language code, for example vi, en, or ja")
    parser.add_argument("--plain", action="store_true", help="Write translation to stdout with --text")
    parser.add_argument("--gui-test", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if (args.plain or args.gui_test) and not args.text:
        parser.error("--plain and --gui-test require --text")
    settings = load_settings()
    engine = args.engine or settings["engine"]
    source_key, target_key = language_keys(engine)
    source_language = args.source or settings[source_key]
    target_language = args.target or settings[target_key]
    catalog = local_catalog() if engine == "libre" else None
    sources, targets = language_options(engine, catalog, source_language)
    if args.source and source_language not in sources:
        parser.error("Ngôn ngữ nguồn chưa có trong bộ dịch đã chọn.")
    if args.target and target_language not in targets:
        parser.error("Ngôn ngữ đích chưa có cho cặp dịch đã chọn.")
    try:
        if args.plain:
            print(translate(args.text, source_language, target_language, engine))
        else:
            return desktop(args, engine, source_language, target_language, catalog)
    except (RuntimeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
