# ClearTranslate Desktop

[Đọc hướng dẫn tiếng Việt](README.vi.md)

Translate selected text, copied text, or text you type on Linux. Tested on Linux Mint 22.3 with Xfce and X11.

## Install or upgrade

1. Download `cleartranslate-desktop_1.3.0_all.deb` from the [v1.3.0 release](https://github.com/kristran369/cleartranslate-desktop/releases/tag/v1.3.0).
2. Open a terminal in the download folder and run the following command.

   ```sh
   sudo apt install ./cleartranslate-desktop_1.3.0_all.deb
   ```

3. Open **ClearTranslate Desktop** from the application menu or run `cleartranslate`. A fresh installation uses Google Translate with automatic source detection and Vietnamese as the target. Existing engine and language preferences carry over.

The Debian package contains the desktop app and setup helper. Google Translate works online immediately. Offline translation is optional and downloads its models separately.

## Set up LibreTranslate for offline use

Run setup while you still have internet access. Use your regular desktop account and a session with a systemd user service.

1. If you do not have `uv`, install it using the [official uv installation guide](https://docs.astral.sh/uv/getting-started/installation/). On Linux with `curl`, you can use the following command.

   ```sh
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Choose one model download.

   | Download | Command |
   | --- | --- |
   | Common languages, including English, Vietnamese, Spanish, French, German, Simplified and Traditional Chinese, Japanese, Korean, Thai, Italian, Portuguese, and Indonesian | `cleartranslate-offline-setup` |
   | All available models (50 languages and about 9.7 GiB of model data in the tested setup) | `cleartranslate-offline-setup --all` |

   Run the command **without sudo**. You can start with the common languages and run `--all` later. The helper keeps already installed models and downloads the missing ones. Leave extra disk space for the Python environment, caches, and temporary downloads.

3. Open ClearTranslate and choose **LibreTranslate (ngoại tuyến)** in **Bộ dịch**. Set **Ngôn ngữ nguồn** (source language) or choose **Tự nhận diện** (auto-detect), then set **Dịch sang** (target language). Close and reopen the app after downloading additional models to refresh the lists.

The helper starts a service as your user and enables it at login. LibreTranslate uses the models installed on your machine. Some pairs translate through an intermediate language such as English, which can affect wording.

### Try an offline translation

```sh
cleartranslate --engine libre --source es --target vi --plain --text 'Buenos días. ¿Cómo estás?'
```

You can run the same command with internet disconnected after setup. The CLI options apply to that invocation. The window remembers its last engine and keeps separate language preferences for Google Translate and LibreTranslate.

### Troubleshoot the local service

Run the following commands from your desktop account.

```sh
systemctl --user status cleartranslate-offline.service
journalctl --user -u cleartranslate-offline.service -n 30 --no-pager
```

- If the service needs to be restarted, run `systemctl --user restart cleartranslate-offline.service`.
- If only a few languages appear, check that the model download finished, then reopen the app. If a download was interrupted, reconnect and rerun the same setup command.
- If setup reports that `uv` is missing, finish installing it and open a new terminal.
- To stop offline translation and keep it from starting at login, run `systemctl --user disable --now cleartranslate-offline.service`. Model files remain under `~/.local/share/cleartranslate-linux/libretranslate/`.

## Xfce keyboard shortcuts

Enable the optional shortcuts from your desktop account:

```sh
cleartranslate-shortcuts enable
```

| Shortcut | Action |
| --- | --- |
| **Ctrl + Alt + Y** | Translate highlighted text on X11 |
| **Ctrl + Alt + Shift + Y** | Translate copied text from the clipboard |

Both use your saved engine and languages. Run `cleartranslate-shortcuts remove` to remove the bindings installed by the package.

## Privacy

Google Translate sends the selected text to Google and needs internet access. LibreTranslate sends the text to the local service at `127.0.0.1:17652` and works offline after setup. If LibreTranslate is unavailable, ClearTranslate reports an error and keeps your selected engine.

## Build from source

From the repository root, run `./build-deb.sh`. The package is written to `dist/cleartranslate-desktop_1.3.0_all.deb`. The build uses `dpkg-deb` and standard shell utilities.

To run the GTK application directly, install the distro packages `python3-gi` and `gir1.2-gtk-3.0` and run `/usr/bin/python3 src/cleartranslate.py`. To set up the offline service from source, run `sh src/cleartranslate-offline-setup.sh` with optional `--all`.

## Run the tests

From the repository root, run the following command. The tests use only the Python standard library. They need no network, no GTK, and no LibreTranslate service.

```sh
python3 -m unittest discover -s tests -v
```

## License

ClearTranslate Desktop is released under the [MIT License](LICENSE).
