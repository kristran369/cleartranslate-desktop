#!/usr/bin/python3
"""Translate English to Vietnamese from the Linux desktop."""

import argparse
import json
import sys
import threading
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ENDPOINT = "https://translate.googleapis.com/translate_a/t"
TEXT_LIMIT = 5000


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


def translate(text):
    if len(text) > TEXT_LIMIT:
        raise ValueError("Đoạn văn dài quá 5.000 ký tự. Hãy dịch từng phần.")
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
    translated = iter(result for group in batches for result in request_batch(group))
    return "".join(before + (next(translated).strip() if body else "") + after
                   for before, body, after in parts)


def request_batch(items):
    params = [("client", "dict-chrome-ex"), ("sl", "en"), ("tl", "vi")]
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


def desktop(args):
    import gi
    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    class TranslatorWindow(Gtk.Window):
        def __init__(self):
            super().__init__(title="ClearTranslate · Anh → Việt")
            self.set_default_size(490, 350)
            self.set_position(Gtk.WindowPosition.CENTER)
            self.set_border_width(16)
            self.set_icon_name("accessories-dictionary")
            self.connect("destroy", Gtk.main_quit)
            self.connect("key-press-event", self.on_key)
            self.generation = 0
            self.clipboard_read = 0

            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            self.add(outer)
            self.source = self.add_text(outer, "Tiếng Anh", editable=True, height=105)
            self.source.get_buffer().connect("changed", self.source_changed)
            self.result = self.add_text(outer, "Tiếng Việt", editable=False, height=115)
            self.status = Gtk.Label(label="Văn bản cần dịch được gửi tới Google Translate.", xalign=0)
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

        def open(self):
            if self.get_visible():
                return
            self.show_all()
            self.go.grab_focus()
            self.present()

        @staticmethod
        def add_text(parent, title, editable, height):
            label = Gtk.Label(label=title, xalign=0)
            parent.pack_start(label, False, False, 0)
            text = Gtk.TextView(editable=editable, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            text.set_left_margin(8)
            text.set_right_margin(8)
            text.set_top_margin(7)
            text.set_bottom_margin(7)
            text.set_cursor_visible(editable)
            label.set_mnemonic_widget(text)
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
            self.generation += 1
            self.clipboard_read += 1
            self.result.get_buffer().set_text("")
            self.copy.set_sensitive(False)
            self.go.set_sensitive(True)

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
                    self.status.set_text("Không lấy được văn bản. Hãy sao chép hoặc dán vào ô tiếng Anh.")
                return GLib.SOURCE_REMOVE

            Gtk.Clipboard.get(selection).request_text(received, None)
            GLib.timeout_add_seconds(3, timed_out)

        def start(self, *_):
            text = self.text(self.source)
            if not text:
                self.status.set_text("Nhập hoặc chọn văn bản tiếng Anh để dịch.")
                self.source.grab_focus()
                return
            self.generation += 1
            pending = self.generation
            self.go.set_sensitive(False)
            self.copy.set_sensitive(False)
            self.result.get_buffer().set_text("")
            self.status.set_text("Đang dịch bằng Google Translate…")

            def run():
                try:
                    result = translate(text)
                except (RuntimeError, ValueError) as error:
                    GLib.idle_add(self.finished, pending, "", str(error))
                else:
                    GLib.idle_add(self.finished, pending, result, "")

            threading.Thread(target=run, daemon=True).start()

        def finished(self, generation, result, error):
            if generation == self.generation:
                self.result.get_buffer().set_text(result)
                self.go.set_sensitive(True)
                self.copy.set_sensitive(bool(result))
                self.status.set_text(error or "Đã dịch · Google Translate")
                if args.gui_test:
                    print(result or error, flush=True)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--selection", action="store_true", help="Translate the X11 primary selection")
    source.add_argument("--clipboard", action="store_true", help="Translate the clipboard")
    source.add_argument("--text", help="Translate the given text")
    parser.add_argument("--plain", action="store_true", help="Write translation to stdout with --text")
    parser.add_argument("--gui-test", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if (args.plain or args.gui_test) and not args.text:
        parser.error("--plain and --gui-test require --text")
    try:
        if args.plain:
            print(translate(args.text))
        else:
            desktop(args)
    except (RuntimeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
