# ClearTranslate Desktop

Translate English to Vietnamese on Linux. ClearTranslate works with selected text, the clipboard, and text you type.

**Tested on Linux Mint 22.3 with Xfce and X11.**

## Install

Download the `.deb` from the [v1.0.0 release](https://github.com/kristran369/cleartranslate-desktop/releases/tag/v1.0.0). In the download folder, run:

```sh
sudo apt install ./cleartranslate-desktop_1.0.0_all.deb
```

Open **ClearTranslate Desktop** from your application menu.

## Xfce keyboard shortcuts

Enable shortcuts as your desktop user:

```sh
cleartranslate-shortcuts enable
```

| Shortcut | Action |
| --- | --- |
| Ctrl+Alt+Y | Translate highlighted text on X11 |
| Ctrl+Alt+Shift+Y | Translate text already copied to the clipboard |

You can remove these bindings with `cleartranslate-shortcuts remove`.

## Privacy

ClearTranslate sends text you choose to translate to Google Translate. Translation requires an internet connection.

## Build from source

On Linux Mint or Ubuntu, use the standard `dpkg-deb` and coreutils commands. From the repository root, run:

```sh
./build-deb.sh
```

The package is written to `dist/cleartranslate-desktop_1.0.0_all.deb`.

The Python application and Xfce helper are in `src/`. The Debian package metadata and application launcher are in `packaging/`. To launch the GTK window directly from source, install `python3-gi` and `gir1.2-gtk-3.0` from your distro and run `/usr/bin/python3 src/cleartranslate.py`.
