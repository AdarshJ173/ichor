#!/usr/bin/env bash
# Fetch the Lucide icons Ichor uses into one small file: name, tab, shapes. Run it again after adding a name.
set -euo pipefail
cd "$(dirname "$0")/../pkg/gtkweb/shim/icons"
tag=1.96.0
names=(
    # The frame.
    plus x minus arrow-left arrow-right arrow-up arrow-down rotate-cw panel-left panel-right menu ellipsis search
    shield shield-check shield-off lock triangle-exclamation-point info sun moon sun-moon hat-glasses undo-2 link printer maximize
    settings log-out download clock-arrow-left bookmark pin pin-off volume-2 volume-x copy pencil trash check
    chevron-left chevron-right chevron-up chevron-down folder folder-open external-link columns-2 rows-2 grid-2x2
    layers corner-down-left square clock eye type sliders-horizontal power monitor camera camera-off mic mic-off play pause screen-share clipboard map-pin bell key-round
    file circle-exclamation-point refresh-ccw star-off face-slightly-smiling zoom-in zoom-out book-open-text square-pen circle
    # Tasks.
    list-todo square-kanban flag calendar-days grip-vertical circle-check slash
    # Settings.
    keyboard cookie bot gauge app-window
    # Kinds of files.
    image film package file-text file-archive file-spreadsheet file-code presentation
    # Offered for spaces.
    house briefcase book-open graduation-cap gamepad-2 list-music clapperboard palette code terminal heart star leaf coffee
    plane shopping-bag message-circle mail calendar globe flask-conical dumbbell wallet cloud flame zap rocket
    sparkles droplet feather cat mountain key pen-tool sprout anchor newspaper headphones
)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
base=https://raw.githubusercontent.com/lucide-icons/lucide/$tag
printf '%s\n' "${names[@]}" | sort -u | xargs -P 8 -I{} curl -fsSL --retry 2 --max-time 20 "$base/icons/{}.svg" -o "$work/{}.svg"
curl -fsSL --retry 2 --max-time 20 "$base/LICENSE" -o LICENSE
python3 -I - "$work" >lucide.txt <<'PY'
import pathlib, re, sys
import xml.etree.ElementTree as ET
SHAPES = {"path", "circle", "rect", "line", "polyline", "polygon", "ellipse"}
root = {"width": "24", "height": "24", "viewBox": "0 0 24 24", "fill": "none", "stroke": "currentColor",
        "stroke-width": "2", "stroke-linecap": "round", "stroke-linejoin": "round"}
for file in sorted(pathlib.Path(sys.argv[1]).glob("*.svg")):
    svg = ET.fromstring(file.read_text())
    assert dict(svg.attrib) == root, (file.name, svg.attrib)
    out = []
    for shape in svg:
        tag = shape.tag.split("}")[1]
        assert tag in SHAPES and not len(shape), (file.name, tag)
        # Only plain geometry gets in: no scripts, links or styles.
        assert all(re.fullmatch(r"[-a-zA-Z0-9., #]*", v) for v in shape.attrib.values()), file.name
        fill = {k: ("url(#gpa:foreground)" if v == "currentColor" else v) for k, v in shape.attrib.items()}
        out.append(f"<{tag}" + "".join(f" {k}='{v}'" for k, v in fill.items()) + "/>")
    print(f"{file.stem}\t{''.join(out)}")
PY
echo "$(wc -l <lucide.txt) icons, $(wc -c <lucide.txt) bytes"
