"""Extract portable resources from reviewed Search revisions. Only maintainers need Swift."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "pkg/gtkweb/shim/search"
PORT = "8509d70f6e5644620ae351451580f11add092712"
MAC = "92ae8dfb771c00b4b7eb3764d0001888b1a53f38"


def source(repo, rev, file):
    # Always read exact git objects, independent of local edits.
    return subprocess.check_output(["git", "-C", repo, "show", f"{rev}:{file}"], text=True)


def section(file, start, stop):
    first = file.index(start)
    return file[first:file.index(stop, first + len(start))]


def extract(port, mac):
    def read(name):
        return source(mac, MAC, "Sources/Search/" + name + ".swift")

    (OUT / "LICENSE").write_text(source(mac, MAC, "LICENSE"))
    (OUT / "shim.h").write_text(source(port, PORT, "Sources/CWebKitGTK/shim.h"))
    look = source(port, PORT, "Sources/SearchLinux/Look.swift")
    css = look.split('private static let css = """\n')[1].split('"""')[0]
    (OUT / "look.css").write_text(textwrap.dedent(css).strip() + "\n")

    # Keep the native data definitions and rules. Exclude Apple-only delivery,
    # test domains, and page-world script injection. This runs no page code.
    shield = read("Shield")
    reader = read("Reader")
    yt = read("YouTubeAds")
    sc = read("SoundCloudAds")
    swift = [
        'import Foundation',
        section(reader, 'enum Reader {', "    /// The site's own markdown"),
        '}',
        'enum YouTubeAds {',
        section(yt, '    static let paths =', '    /// The requests'),
        section(yt, '    static let tiles =', '    /// Where the tiles'),
        '    static let sites = ["*youtube.com"]',
        section(yt, '    static func filter(path:', '\n}'),
        '}',
        'enum SoundCloudAds {',
        '    static let sites = ["*soundcloud.com"]',
        section(sc, '    static let audioAds =', '\n}'),
        '}',
        'enum Shield {',
        section(shield, '    private static let unwanted =', '    static var redditSites'),
        '    static let redditSites = ["*reddit.com"]',
        section(shield, '    static func networkFilter(', '    func compile()'),
        '    static func export() throws {',
        section(shield, '        var rules:', '        guard let data ='),
        '        let bytes = try JSONSerialization.data(withJSONObject: rules, options: [.sortedKeys,.withoutEscapingSlashes])',
        '        try bytes.write(to: URL(fileURLWithPath: "shield.json"))',
        '    }',
        '}',
        'try Shield.export()',
        'try Reader.script.write(toFile: "reader.js", atomically: true, encoding: .utf8)',
        'try Reader.sheet.write(toFile: "reader.css", atomically: true, encoding: .utf8)',
    ]
    with tempfile.TemporaryDirectory() as d:
        main = Path(d) / "extract.swift"
        main.write_text("\n".join(swift))
        exe = str(Path(d) / "extract")
        subprocess.run(["swiftc", str(main), "-o", exe], check=True)
        subprocess.run([exe], check=True, cwd=d)
        rules = json.loads((Path(d) / "shield.json").read_text())
        (OUT / "shield.json").write_text("[\n" + ",\n".join(
            json.dumps(r, sort_keys=True, ensure_ascii=False) for r in rules) + "\n]\n")
        script = (Path(d) / "reader.js").read_text()
        sheet = json.dumps((Path(d) / "reader.css").read_text(), ensure_ascii=False)
        (OUT / "reader.js").write_text(
            "(function(sheet, readerLook) {\n" + script + "\n})(" + sheet + ', "system")\n')
        print(f"Exported {len(rules)} Search rules, reader script, GTK stylesheet and WebKitGTK helpers")


if __name__ == "__main__":
    extract(*sys.argv[1:])
