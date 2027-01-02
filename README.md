# Ichor

A small, fast, quiet web browser for Linux, written in [Blood](https://github.com/anomalyco/blood).

The window, tabs, address bar and everything around the page are Blood. Pages are drawn by the
WebKitGTK already on your system, so there is no second browser engine to download, update and keep
in memory. The idea and feel come from [Search](https://github.com/driceroland/Search), a lovely
MIT-licensed browser that only runs on the Mac.

> **Status: day one.** It opens a window and shows a web page. Do not use it as your browser yet.

## Build

Needs Blood 0.0.30, Clang 16 or newer (18 on Linux arm64), GTK 4 and WebKitGTK 6.0.

```sh
blood build ichor.main -o build/ichor
./build/ichor https://example.com
```

For a local build on the computer that will run it, with LLD installed:

```sh
env BLOOD_CPU=native blood build ichor.main --release --opt 3 --lto thin -o build/ichor
```

Keep the default target for binaries you share with other computers.

Tests run on an invisible display, so they never touch your desktop:

```sh
tools/headless.sh ./build/ichor https://example.com /tmp/page.png
```

## License

MIT. Ichor is not affiliated with Search, Office Commun, Anomaly or Apple.
