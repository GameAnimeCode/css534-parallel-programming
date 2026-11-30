#!/usr/bin/env python3
"""Draw figures/bfs-rounds.drawio.svg for the writeup.

draw.io saves a diagram as an SVG with its editable model in the `content`
attribute. This script builds one list of shapes and writes both from it, so
the file renders in the PDF as it is and opens in draw.io for editing. The
Diagram class is the one from Program 2's bench.

Top: one round of the Spark while loop, with the three transformations, the
shuffle between flatMapToPair and reduceByKey, and the count() that the
driver waits on. Bottom: one Pregel+ superstep across the MPI workers.
"""
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "figures" / "bfs-rounds.drawio.svg"

PARTS = 3  # partitions or workers drawn
WIDTH, HEIGHT = 900, 320
FONT = "Helvetica"
INK, MUTED, RULE = "#1f2937", "#6b7280", "#d1d5db"
BOX, HDFS_FILL, WAIT_FILL = "#dbeafe", "#e5e7eb", "#fed7aa"
TO_HIGHER, TO_LOWER = "#1d4ed8", "#c2410c"  # arrow colors: data, back to the driver or next step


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
        mxfile = f'<mxfile><diagram name="Page-1" id="bfs-rounds">{model}</diagram></mxfile>'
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


def column(d, x, top, w, label, names, fill=BOX, stroke="#60a5fa"):
    """A labelled column of PARTS boxes; returns the y centers."""
    d.text(x + w / 2, top - 6, label, 13, INK, "middle", True)
    ys = []
    for i, name in enumerate(names):
        y = top + i * 30
        d.box(x, y, w, 24, fill, stroke, label=name)
        ys.append(y + 12)
    return ys


def spark(d):
    d.text(20, 18, "Spark: one round of the while loop, one task per partition", 15, bold=True)
    top = 52
    parts = [f"partition {i}" for i in range(PARTS - 1)] + ["partition k"]
    a = column(d, 20, top, 120, "network", parts, HDFS_FILL, "#9ca3af")
    b = column(d, 180, top, 140, "flatMapToPair", ["vertex + offers"] * PARTS)
    c = column(d, 400, top, 130, "reduceByKey", ["min per vertex"] * PARTS)
    e = column(d, 565, top, 130, "mapValues", ["ACTIVE if shorter"] * PARTS)
    for i in range(PARTS):
        arrow(d, 140, a[i], 178, b[i])
        arrow(d, 695, e[i], 728, top + 42)
        for j in range(PARTS):
            arrow(d, 320, b[i], 398, c[j], TO_LOWER if i != j else TO_HIGHER)
        arrow(d, 530, c[i], 563, e[i])
    d.text(359, top + 98, "shuffle", 12, TO_LOWER, "middle")
    d.box(730, top + 12, 150, 60, WAIT_FILL, "#fb923c", label="driver: filter,\ncount() > 0 ?")
    d.text(805, top + 94, "yes: next round", 12, MUTED, "middle")
    d.text(20, top + 116, "Every round is a new job: the driver schedules its stages and waits for count() before "
           "the next round starts.", 12, MUTED)


def pregel(d):
    top = 210
    d.text(20, top - 14, "Pregel+: one superstep, one MPI rank per computing node", 15, bold=True)
    workers = [f"worker {i}: vertices" for i in range(PARTS - 1)] + ["worker n-1: vertices"]
    a = column(d, 20, top + 18, 170, "", workers, HDFS_FILL, "#9ca3af")
    b = column(d, 240, top + 18, 190, "", ["compute(): min of messages"] * PARTS)
    c = column(d, 470, top + 18, 190, "", ["combiner: min per target"] * PARTS)
    for i in range(PARTS):
        arrow(d, 190, a[i], 238, b[i])
        arrow(d, 430, b[i], 468, c[i])
        arrow(d, 660, c[i], 698, top + 48)
    d.box(700, top + 18, 180, 60, WAIT_FILL, "#fb923c", label="MPI exchange\nand barrier")
    d.text(790, top + 98, "messages are next step's input", 12, MUTED, "middle")


def main():
    d = Diagram()
    spark(d)
    pregel(d)
    d.write(OUT)
    print(f"wrote {OUT.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
