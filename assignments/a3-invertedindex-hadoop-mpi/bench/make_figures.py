#!/usr/bin/env python3
"""Draw figures/data-flow.drawio.svg for the writeup.

draw.io saves a diagram as an SVG with its editable model in the `content`
attribute. This script builds one list of shapes and writes both from it, so
the file renders in the PDF as it is and opens in draw.io for editing. The
Diagram class is the one from Program 2's bench.

Top: the Hadoop Streaming job. Bottom: the MPI program, with the file split
computed from the real rfc file names when ../rfc is present.
"""
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "figures" / "data-flow.drawio.svg"
RFC = HERE.parent / "rfc"

RANKS = 4
WIDTH, HEIGHT = 900, 290
FONT = "Helvetica"
INK, MUTED, RULE = "#1f2937", "#6b7280", "#d1d5db"
BOX, HDFS_FILL, WAIT_FILL = "#dbeafe", "#e5e7eb", "#fed7aa"
TO_HIGHER, TO_LOWER = "#1d4ed8", "#c2410c"  # arrow colors: data, results to the master


class Diagram:
    """Collects shapes as SVG elements and draw.io cells at the same time."""

    def __init__(self):
        self.svg, self.cells = [], []

    def _cell(self, attrs, geometry):
        cell_id = f"c{len(self.cells) + 2}"
        self.cells.append(f'<mxCell id="{cell_id}" {attrs} parent="1">{geometry}</mxCell>')

    def box(self, x, y, w, h, fill="none", stroke="none", dashed=False, label=""):
        dash = ' stroke-dasharray="3 2"' if dashed else ""
        self.svg.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
                        f'fill="{fill}" stroke="{stroke}"{dash}/>')
        style = (f"rounded=0;whiteSpace=wrap;html=0;fillColor={fill};strokeColor={stroke};"
                 f"dashed={int(dashed)};fontFamily={FONT};fontSize=14;fontColor={INK};")
        geometry = f'<mxGeometry x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" as="geometry"/>'
        self._cell(f'value={quoteattr(label)} style="{style}" vertex="1"', geometry)
        if label:
            for i, line in enumerate(label.split("\n")):
                self._svg_text(x + w / 2, y + h / 2 + 4 + (i - label.count("\n") / 2) * 16, line, 14, INK, "middle", False)

    def _svg_text(self, x, y, text, size, color, anchor, bold):
        weight = ' font-weight="bold"' if bold else ""
        self.svg.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" fill="{color}" '
                        f'text-anchor="{anchor}"{weight}>{escape(text)}</text>')

    def text(self, x, y, text, size=13, color=INK, anchor="start", bold=False):
        self._svg_text(x, y, text, size, color, anchor, bold)
        w, h = len(text) * size * 0.56, size + 4
        left = {"start": x, "middle": x - w / 2, "end": x - w}[anchor]
        align = {"start": "left", "middle": "center", "end": "right"}[anchor]
        style = (f"text;html=0;align={align};verticalAlign=middle;spacing=0;fontFamily={FONT};fontSize={size};"
                 f"fontColor={color};fontStyle={int(bold)};")
        geometry = f'<mxGeometry x="{left:.1f}" y="{y - size:.1f}" width="{w:.1f}" height="{h}" as="geometry"/>'
        self._cell(f'value={quoteattr(text)} style="{style}" vertex="1"', geometry)

    def line(self, x1, y1, x2, y2, color=RULE, arrow=False, width=1.0):
        mark = f' marker-end="url(#head-{color[1:]})"' if arrow else ""
        self.svg.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" '
                        f'stroke-width="{width}"{mark}/>')
        style = (f"endArrow={'block' if arrow else 'none'};html=0;strokeColor={color};strokeWidth={width};"
                 "endSize=4;")
        geometry = (f'<mxGeometry relative="1" as="geometry"><mxPoint x="{x1:.1f}" y="{y1:.1f}" as="sourcePoint"/>'
                    f'<mxPoint x="{x2:.1f}" y="{y2:.1f}" as="targetPoint"/></mxGeometry>')
        self._cell(f'value="" style="{style}" edge="1"', geometry)

    def write(self, path):
        model = ('<mxGraphModel dx="900" dy="400" grid="0" gridSize="10" guides="1" tooltips="1" connect="1" '
                 f'arrows="1" fold="1" page="0" pageScale="1" pageWidth="{WIDTH}" pageHeight="{HEIGHT}" '
                 'background="#ffffff" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
                 + "".join(self.cells) + "</root></mxGraphModel>")
        mxfile = f'<mxfile><diagram name="Page-1" id="data-flow">{model}</diagram></mxfile>'
        heads = "".join(
            f'<marker id="head-{c[1:]}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" '
            f'orient="auto"><path d="M0 0 L8 4 L0 8 z" fill="{c}"/></marker>' for c in (TO_HIGHER, TO_LOWER))
        path.parent.mkdir(exist_ok=True)
        path.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="{WIDTH}px" height="{HEIGHT}px" '
            f'viewBox="0 0 {WIDTH} {HEIGHT}" content={quoteattr(mxfile)}><defs>{heads}</defs>'
            f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#ffffff"/>' + "".join(self.svg) + "</svg>\n")



def arrow(d, x1, y1, x2, y2, color=TO_HIGHER):
    d.line(x1, y1, x2, y2, color, arrow=True, width=1.5)


def streaming(d):
    d.text(20, 18, "Hadoop Streaming: one map task per file, sorted by keyword, one reducer", 15, bold=True)
    top = 34
    d.box(20, top + 18, 110, 70, HDFS_FILL, "#9ca3af", label="HDFS\nrfc/*.txt\n169 files")
    for i, label in enumerate(("mapper < rfc1001.txt", "mapper < rfc1002.txt", "...", "mapper < rfc959.txt")):
        y = top + i * 26
        if label == "...":
            d.text(250, y + 16, "...", 14, MUTED, "middle")
            continue
        d.box(170, y, 160, 22, BOX, "#60a5fa", label=label)
        arrow(d, 130, top + 53, 168, y + 11)
        arrow(d, 330, y + 11, 398, top + 53)
    d.box(400, top + 23, 150, 60, WAIT_FILL, "#fb923c", label="shuffle and sort\nby keyword")
    arrow(d, 550, top + 53, 588, top + 53)
    d.box(590, top + 23, 120, 60, BOX, "#60a5fa", label="reducer\nsums per file")
    arrow(d, 710, top + 53, 748, top + 53)
    d.box(750, top + 23, 130, 60, HDFS_FILL, "#9ca3af", label="part-00000")
    d.text(340, top + 100, 'each map emits "TCP<tab>rfc791.txt 12" per keyword found', 13, MUTED)


def file_split():
    names = sorted(p.name for p in RFC.glob("*.txt")) if RFC.is_dir() else []
    return names, [len(names[r::RANKS]) for r in range(RANKS)] if names else [43, 42, 42, 42]


def mpi(d):
    names, counts = file_split()
    top = 180
    d.text(20, top - 14, f"MPI: rank r reads files r, r + {RANKS}, r + {2 * RANKS}, ... of the sorted list", 15,
           bold=True)
    d.box(20, top + 20, 110, 70, HDFS_FILL, "#9ca3af", label="rfc/\nshared home\nsorted names")
    for r in range(RANKS):
        y = top + r * 26
        first = ", ".join(names[r::RANKS][:2]) if names else f"file {r}, file {r + RANKS}"
        d.box(170, y, 300, 22, BOX, "#60a5fa", label=f"rank {r}: {counts[r]} files ({first}, ...)")
        arrow(d, 130, top + 55, 168, y + 11)
        if r > 0:
            arrow(d, 470, y + 11, 588, top + 11, TO_LOWER)
    d.box(590, top, 150, 48, WAIT_FILL, "#fb923c", label="rank 0 appends\nin rank order")
    arrow(d, 740, top + 24, 778, top + 24)
    d.box(780, top, 100, 48, HDFS_FILL, "#9ca3af", label="stdout")
    d.text(590, top + 66, "per keyword, ranks 1 to 3 send", 13, MUTED)
    d.text(590, top + 82, "the length, then the characters", 13, MUTED)


def main():
    d = Diagram()
    streaming(d)
    mpi(d)
    d.write(OUT)
    print(f"wrote {OUT.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
