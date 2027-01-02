# Ichor

A small, fast, quiet web browser for Linux, written in [Blood](https://github.com/anomalyco/blood).

The window, tabs, address bar and everything around the page are Blood. Pages are drawn by the
WebKitGTK already on your system, so there is no second browser engine to download, update and keep
in memory. The idea and feel come from [Search](https://github.com/driceroland/Search), a lovely
MIT-licensed browser that only runs on the Mac.

> **Status: day one.** It opens a window and shows a web page. Do not use it as your browser yet.

## Build

Use Blood 0.0.30, Clang with C23 `#embed` support, LLD, Bash and `pkg-config`.
Install the development files for GTK 4.22+, libadwaita 1.6+, WebKitGTK 6.0
(2.52+), JavaScriptCoreGTK, libsoup 3, GLib, libsecret, libcurl, OpenSSL,
SQLite, PulseAudio, FLAC, Wayland and EGL. The reminder helpers also need
GTK 3 and JSON-GLib.

`tools/build.sh` takes the same arguments as `blood build`. Use it for the
browser and its test driver: it finds the headers and library directories
for this machine. Set `BLOOD_CC` if Clang is not named `clang`.

Build the [content blocker](blocker/README.md) once with Rust, Cargo, Python 3,
curl and binutils. This downloads the filter lists and builds the page extension
locally. Then build and run the browser with the system WebKitGTK:

```sh
tools/filters.sh
tools/spelling.sh
tools/build.sh ichor.main -o build/ichor
./build/ichor https://example.com
```

For a local build on the computer that will run it, with LLD installed:

```sh
env BLOOD_CPU=native tools/build.sh ichor.main --release --opt 3 --lto thin -o build/ichor
```

Keep the default target for binaries you share with other computers.

Run the logic tests and two smoke tests. The latter use Mutter, D-Bus and
PyGObject on a private Wayland display with a temporary home:

```sh
blood test core
tools/build.sh drive.main -o build/ichor-driven
tools/test-ui.sh page blocker
```

## License

MIT. Ichor is not affiliated with Search, Office Commun, Anomaly or Apple.
