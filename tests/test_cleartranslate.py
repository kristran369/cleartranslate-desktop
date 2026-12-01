"""Unit tests for src/cleartranslate.py. No network, GTK, or LibreTranslate needed."""

import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse

from helpers import load

ct = load("cleartranslate.py", "cleartranslate")


class ValidCode(unittest.TestCase):
    def test_accepts_language_codes(self):
        for code in ("en", "vi", "fil", "zh-CN", "zh-Hans", "pt-BR"):
            with self.subTest(code=code):
                self.assertTrue(ct.valid_code(code))

    def test_rejects_bad_values(self):
        for code in ("", "e", "EN", "english", "../etc", "en-", "en_US", "en-US;rm", None, 7, ["en"]):
            with self.subTest(code=code):
                self.assertFalse(ct.valid_code(code))


class Chunks(unittest.TestCase):
    def test_short_text_is_one_chunk(self):
        self.assertEqual(list(ct.chunks("Xin chào")), ["Xin chào"])
        self.assertEqual(list(ct.chunks("")), [])

    def test_long_text_splits_at_spaces_without_losing_text(self):
        text = " ".join(f"word{i}" for i in range(400))
        parts = list(ct.chunks(text))
        self.assertGreater(len(parts), 1)
        self.assertEqual("".join(parts), text)
        for part in parts:
            self.assertLessEqual(len(part), 440)
        for part in parts[:-1]:
            self.assertTrue(part.endswith(" "), "a chunk should end at a space, not inside a word")

    def test_text_without_spaces_is_cut_at_440(self):
        parts = list(ct.chunks("x" * 1000))
        self.assertEqual([len(p) for p in parts], [440, 440, 120])


class Translate(unittest.TestCase):
    def test_same_language_or_blank_text_is_returned_unchanged(self):
        with mock.patch.object(ct, "request_batch") as remote:
            self.assertEqual(ct.translate("hello", "en", "en"), "hello")
            self.assertEqual(ct.translate("   ", "en", "vi"), "   ")
            remote.assert_not_called()

    def test_text_over_the_limit_is_refused(self):
        with self.assertRaises(ValueError):
            ct.translate("a" * (ct.TEXT_LIMIT + 1), "en", "vi")

    def test_google_keeps_spacing_around_each_chunk(self):
        def fake(items, source, target):
            return [f"<{item}>" for item in items]

        with mock.patch.object(ct, "request_batch", side_effect=fake) as remote:
            self.assertEqual(ct.translate("  Hello world.\n", "en", "vi"), "  <Hello world.>\n")
            remote.assert_called_once_with(["Hello world."], "en", "vi")

    def test_google_sends_long_text_in_several_batches(self):
        # Vietnamese letters take 6-9 bytes each once URL-encoded, so 4,000 characters
        # go over the 5,500-byte batch size even though they are under TEXT_LIMIT.
        text = " ".join(["Tôi đang học bảo mật trên Linux mỗi ngày."] * 95)
        self.assertLessEqual(len(text), ct.TEXT_LIMIT)
        batches = []

        def fake(items, source, target):
            batches.append(items)
            return list(items)

        with mock.patch.object(ct, "request_batch", side_effect=fake):
            result = ct.translate(text, "vi", "en")
        self.assertGreater(len(batches), 1)
        self.assertEqual(result.split(), text.split())

    def test_libre_engine_uses_the_local_service(self):
        with mock.patch.object(ct, "translate_local", return_value="Xin chào") as local, \
                mock.patch.object(ct, "request_batch") as remote:
            self.assertEqual(ct.translate("Hello", "en", "vi", engine="libre"), "Xin chào")
            local.assert_called_once_with("Hello", "en", "vi")
            remote.assert_not_called()


def fake_response(payload):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    response = mock.MagicMock()
    response.read.side_effect = lambda limit=-1: body
    response.__enter__.return_value = response
    return response


class RequestBatch(unittest.TestCase):
    def test_builds_the_request_and_reads_results(self):
        with mock.patch.object(ct, "urlopen", return_value=fake_response([["Xin chào", "en"], "Tạm biệt"])) as get:
            self.assertEqual(ct.request_batch(["Hello", "Bye"], "auto", "vi"), ["Xin chào", "Tạm biệt"])
        request = get.call_args.args[0]
        url = urlparse(request.full_url)
        self.assertEqual(url.scheme, "https")
        query = parse_qs(url.query)
        self.assertEqual(query["sl"], ["auto"])
        self.assertEqual(query["tl"], ["vi"])
        self.assertEqual(query["q"], ["Hello", "Bye"])
        self.assertEqual(get.call_args.kwargs.get("timeout"), 12)

    def test_rate_limit_gives_a_clear_message(self):
        error = HTTPError(ct.ENDPOINT, 429, "Too Many Requests", {}, io.BytesIO())
        with mock.patch.object(ct, "urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "giới hạn"):
                ct.request_batch(["Hello"], "en", "vi")

    def test_network_error_becomes_runtime_error(self):
        with mock.patch.object(ct, "urlopen", side_effect=URLError("offline")):
            with self.assertRaisesRegex(RuntimeError, "Không kết nối"):
                ct.request_batch(["Hello"], "en", "vi")

    def test_bad_replies_are_rejected(self):
        for payload in (b"not json", {"a": 1}, ["only one"], [1, 2], [None, "x"]):
            with self.subTest(payload=payload):
                with mock.patch.object(ct, "urlopen", return_value=fake_response(payload)):
                    with self.assertRaises(RuntimeError):
                        ct.request_batch(["Hello", "Bye"], "en", "vi")


class LocalService(unittest.TestCase):
    def test_translate_local_checks_the_reply(self):
        with mock.patch.object(ct, "local_json", return_value={"translatedText": "Xin chào"}) as call:
            self.assertEqual(ct.translate_local("Hello", "en", "vi"), "Xin chào")
            call.assert_called_once_with("POST", "/translate", {"q": "Hello", "source": "en", "target": "vi"})
        for reply in ({}, {"translatedText": 5}, ["x"], None):
            with self.subTest(reply=reply):
                with mock.patch.object(ct, "local_json", return_value=reply):
                    with self.assertRaises(RuntimeError):
                        ct.translate_local("Hello", "en", "vi")

    def test_local_json_only_talks_to_localhost(self):
        with mock.patch.object(ct, "HTTPConnection") as connection:
            connection.return_value.getresponse.return_value.status = 200
            connection.return_value.getresponse.return_value.read.return_value = b"[]"
            ct.local_json("GET", "/languages")
        connection.assert_called_once()
        self.assertEqual(connection.call_args.args[:2], ("127.0.0.1", ct.LOCAL_PORT))

    def test_local_json_errors(self):
        cases = ((400, "POST", "cặp này"), (500, "GET", "lỗi 500"))
        for status, method, message in cases:
            with self.subTest(status=status):
                with mock.patch.object(ct, "HTTPConnection") as connection:
                    connection.return_value.getresponse.return_value.status = status
                    with self.assertRaisesRegex(RuntimeError, message):
                        ct.local_json(method, "/translate", {"q": "x"})
        with mock.patch.object(ct, "HTTPConnection") as connection:
            connection.return_value.request.side_effect = ConnectionRefusedError()
            with self.assertRaisesRegex(RuntimeError, "Không kết nối được LibreTranslate"):
                ct.local_json("GET", "/languages")

    def test_catalog_falls_back_when_the_service_is_down(self):
        with mock.patch.object(ct, "local_json", side_effect=RuntimeError("down")):
            self.assertEqual(ct.local_catalog(), ct.LOCAL_BASE)

    def test_catalog_skips_bad_entries(self):
        reply = [
            {"code": "en", "name": "English", "targets": ["vi", "es", "BAD CODE"]},
            {"code": "../x", "name": "Evil", "targets": ["en"]},
            {"code": "es", "name": 5, "targets": ["en"]},
            {"code": "ja", "name": "Japanese", "targets": "en"},
            "not a dict",
        ]
        with mock.patch.object(ct, "local_json", return_value=reply):
            catalog = ct.local_catalog()
        self.assertEqual(set(catalog), {"en"})
        self.assertEqual(catalog["en"], (ct.LANGUAGES["en"], {"vi", "es"}))


class LanguageOptions(unittest.TestCase):
    def test_google_offers_every_language(self):
        sources, targets = ct.language_options("google")
        self.assertIn("auto", sources)
        self.assertNotIn("auto", targets)
        self.assertEqual(targets, ct.LANGUAGES)

    def test_libre_targets_follow_the_installed_pairs(self):
        catalog = {
            "en": ("English", {"vi", "es"}),
            "vi": ("Tiếng Việt", {"en"}),
            "es": ("Spanish", {"en"}),
        }
        sources, targets = ct.language_options("libre", catalog, "vi")
        self.assertEqual(list(sources)[0], "auto")
        self.assertEqual(set(list(sources)[1:3]), {"vi", "en"})       # vi and en come first
        self.assertEqual(set(targets), {"en"})
        _, targets = ct.language_options("libre", catalog, "auto")
        self.assertEqual(set(targets), {"en", "vi", "es"})


class Settings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.tmp.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def write(self, text):
        path = ct.settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_path_uses_xdg_config_home(self):
        self.assertEqual(ct.settings_path(),
                         Path(self.tmp.name) / "cleartranslate-desktop" / "languages.json")

    def test_defaults_when_the_file_is_missing_or_broken(self):
        defaults = {"engine": "google", "source": "auto", "target": "vi",
                    "local_source": "en", "local_target": "vi"}
        self.assertEqual(ct.load_settings(), defaults)
        for text in ("{broken", "[1, 2]", '"text"'):
            with self.subTest(text=text):
                self.write(text)
                self.assertEqual(ct.load_settings(), defaults)

    def test_invalid_values_fall_back_one_by_one(self):
        self.write(json.dumps({"engine": "deepl", "source": "en", "target": "auto",
                               "local_source": "../x", "local_target": "ja"}))
        self.assertEqual(ct.load_settings(), {"engine": "google", "source": "en", "target": "vi",
                                              "local_source": "en", "local_target": "ja"})

    def test_save_then_load(self):
        ct.save_settings({"engine": "libre", "local_source": "auto", "local_target": "en"})
        ct.save_settings({"target": "ja"})
        settings = ct.load_settings()
        self.assertEqual(settings["engine"], "libre")
        self.assertEqual(settings["local_source"], "auto")
        self.assertEqual(settings["local_target"], "en")
        self.assertEqual(settings["target"], "ja")
        files = list(ct.settings_path().parent.iterdir())
        self.assertEqual(files, [ct.settings_path()], "no temporary files should be left behind")

    def test_failed_save_keeps_the_old_file_and_leaves_no_temp_file(self):
        ct.save_settings({"target": "ja"})
        with self.assertRaises(TypeError):
            ct.save_settings({"target": object()})      # cannot be written as JSON
        self.assertEqual(ct.load_settings()["target"], "ja")
        files = list(ct.settings_path().parent.iterdir())
        self.assertEqual(files, [ct.settings_path()], "the half-written temp file must be removed")


if __name__ == "__main__":
    unittest.main()
