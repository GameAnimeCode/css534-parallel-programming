#!/usr/bin/env python3
"""Summarize the CSSMPI benchmark results for the writeup.

Reads results/runs.csv, results/hadoop.csv and results/phases.csv, then writes
  results/summary/*.csv   small tables that the pgfplots charts read
  results/tables/*.md     Markdown tables that writeup.qmd includes
and runs programmability.py for the Step 4 table.
Run it after pulling new results: python3 bench/summarize.py
"""
import csv
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE / "results"
SUMMARY = RES / "summary"
TABLES = RES / "tables"

LABELS = {"mapreduce_java": "MapReduce (Java)", "streaming_cpp": "Hadoop Streaming (C++)",
          "mpijava": "mpiJava (Java)", "mpi_cpp": "MPI (C++)", "prof_streaming": "Professor's Streaming (C++)"}
ORDER = ["mapreduce_java", "streaming_cpp", "mpijava", "mpi_cpp"]
# The handout's measurements, in seconds: Single (Local), 1 node, 4 nodes.
HANDOUT = {"mapreduce_java": (7.859, 105.973, 51.846), "streaming_cpp": (16.992, 107.487, 54.827),
           "mpijava": (None, 0.900, 0.639), "mpi_cpp": (None, 0.508, 0.401)}
# Where each cell of the performance table comes from: (experiment, nodes).
CELLS = {"hadoop": [("local", 1), ("yarn1", 1), ("yarn4", 4)], "mpi": [None, ("mpi", 1), ("mpi", 4)]}


def load(name):
    path = RES / name
    return list(csv.DictReader(path.open())) if path.exists() else []


def median(values):
    return statistics.median(values) if values else float("nan")


def mean(values):
    return statistics.fmean(values) if values else float("nan")


def write_csv(name, header, rows):
    SUMMARY.mkdir(parents=True, exist_ok=True)
    with (SUMMARY / name).open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def write_table(name, header, rows, caption, label, align=None):
    TABLES.mkdir(parents=True, exist_ok=True)
    align = align or ["l"] + ["r"] * (len(header) - 1)
    # Pandoc keeps a pipe table's natural widths only while every line stays
    # within 72 characters. Past that it sizes columns by the separator's
    # dashes, so those are then made as long as each column's widest cell.
    body = ["|" + "|".join(str(c) for c in row) + "|" for row in rows]
    widths = [3] * len(header)
    if any(len(ln) > 72 for ln in ["|" + "|".join(header) + "|"] + body):
        widths = [max(len(str(c)) for c in col) for col in zip(header, *rows)]
    sep = [("-" * (w - 1) + ":") if a == "r" else (":" + "-" * (w - 1)) if a == "l"
           else (":" + "-" * max(w - 2, 1) + ":") for a, w in zip(align, widths)]
    lines = ["|" + "|".join(header) + "|", "|" + "|".join(sep) + "|"] + body
    lines += ["", f": {caption} {{#{label}}}", ""]
    (TABLES / name).write_text("\n".join(lines))


REFERENCE = HERE.parent / "src" / "java" / "mapreduce" / "rfc-part-00000"


def triples(text, base_names=False):
    """Sorted (keyword, file, count) entries, as bench.py compares them."""
    out = []
    for line in text.splitlines():
        if "\t" not in line:
            continue
        key, rest = line.split("\t", 1)
        tokens = rest.replace("null", " ").split()
        out += [(key, f.rsplit("/", 1)[-1] if base_names else f, c) for f, c in zip(tokens[0::2], tokens[1::2])]
    return sorted(out)


def recheck(runs):
    """On YARN, Hadoop passes the mapper a full hdfs:// path and the professor's
    mapper prints it whole, so those runs fail the exact comparison. Compare them
    again by base name and mark them "base"."""
    ref = triples(REFERENCE.read_text())
    for r in runs:
        if r["program"] == "prof_streaming" and r["match"] != "yes":
            log = RES / "logs" / f"{r['experiment']}_{r['program']}_r{r['rep']}.txt"
            output = log.read_text().split("part-00000\n", 1)[-1]
            if triples(output, base_names=True) == ref:
                r["match"] = "base"


def group(runs, field="time_s"):
    """(experiment, program, nodes) -> values of field, from runs whose output matched."""
    out = defaultdict(list)
    for r in runs:
        if r["experiment"] != "smoke" and r["match"] in ("yes", "base") and r[field]:
            out[(r["experiment"], r["program"], int(r["nodes"]))].append(float(r[field]))
    return out


def cell(program, i):
    kind = "mpi" if program in ("mpijava", "mpi_cpp") else "hadoop"
    spot = CELLS[kind][i]
    return None if spot is None else (spot[0], program, spot[1])


def fmt(value, digits=3):
    return "n/a" if value is None or value != value else f"{value:.{digits}f}"


def performance(g):
    rows, hand_rows, csv_rows, counts = [], [], [], {}
    for idx, program in enumerate(ORDER):
        cells, meds = [], []
        for i in range(3):
            key = cell(program, i)
            values = g.get(key, []) if key else []
            med = median(values) if key else None
            meds.append(med)
            cells.append(f"{fmt(med)} ({fmt(mean(values))})" if key else "n/a")
            if key:
                counts[key] = len(values)
        rows.append([LABELS[program]] + cells)
        hand_rows.append([LABELS[program]] + [fmt(h) for h in HANDOUT[program]])
        csv_rows.append([idx, program] + ["" if m is None else f"{m:.4f}" for m in meds])
    head = ["Program", "Single", "1 node", "4 nodes"]
    n = sorted({(k[0], v) for k, v in counts.items()})
    runs = ", ".join(f"{e} {c}" for e, c in n)
    write_table("performance.md", head, rows, "Median (mean) time (s) on CSSMPI.", "tbl-performance")
    write_table("handout.md", head, hand_rows, "The professor's times (s) from the handout.", "tbl-handout")
    write_csv("performance.csv", ["idx", "program", "local", "n1", "n4"], csv_rows)
    return runs


def reference(g, wall):
    """The professor's streaming binaries against mine, from the same rounds."""
    rows = []
    for exp, label in (("local", "Single"), ("yarn4", "4 nodes")):
        mine, prof = g.get((exp, "streaming_cpp", 1 if exp == "local" else 4), []), \
            g.get((exp, "prof_streaming", 1 if exp == "local" else 4), [])
        if prof:
            rows.append([label, fmt(median(prof)), fmt(mean(prof)), fmt(median(mine)), fmt(mean(mine)), len(prof)])
    if rows:
        write_table("reference.md", ["Mode", "Prof. med.", "Prof. mean", "My med.", "My mean", "Runs"], rows,
                    "Streaming time (s) against the professor's binaries.", "tbl-reference")


def mpi_table(g, w):
    rows, csv_rows = [], []
    base = {p: median(g.get(("mpi", p, 1), [])) for p in ("mpi_cpp", "mpijava")}
    for n in (1, 2, 3, 4):
        c, j = median(g.get(("mpi", "mpi_cpp", n), [])), median(g.get(("mpi", "mpijava", n), []))
        cw, jw = median(w.get(("mpi", "mpi_cpp", n), [])), median(w.get(("mpi", "mpijava", n), []))
        rows.append([n, fmt(c), fmt(cw), fmt(base["mpi_cpp"] / c, 2),
                     fmt(j), fmt(jw), fmt(base["mpijava"] / j, 2)])
        csv_rows.append([n, f"{c:.4f}", f"{j:.4f}"])
    write_table("mpi.md", ["Ranks", "C++ (s)", "Wall (s)", "Speedup", "mpiJava (s)", "Wall (s)", "Speedup"], rows,
                "MPI timer and command wall time by rank count, medians of 10 runs.", "tbl-mpi", ["r"] * 7)
    write_csv("mpi.csv", ["ranks", "cpp", "java"], csv_rows)


def stamp(line):
    t = time.strptime(line[:19], "%Y-%m-%d %H:%M:%S")
    return time.mktime(t) + int(line[20:23]) / 1000


def local_phases(r):
    """Single mode runs the map tasks one after another in the client JVM, and its
    "map 100%" line can come before they finish, so the map phase is taken from the
    log instead: from "Running job" to the start of the reduce task."""
    log = RES / "logs" / f"{r['experiment']}_{r['program']}_r{r['rep']}.txt"
    lines = log.read_text().splitlines()
    running = [ln for ln in lines if "mapreduce.Job: Running job" in ln]
    starts = [ln for ln in lines if "LocalJobRunner: Starting task: attempt_" in ln]
    maps = [ln for ln in starts if "_m_" in ln]
    reduces = [ln for ln in starts if "_r_" in ln]
    if not running or not maps or not reduces:
        return
    total = float(r["run_to_map100"]) + float(r["map100_to_done"])
    map_phase = stamp(reduces[0]) - stamp(running[0])
    r["maps"] = str(len(maps))
    r["map_ms"] = str((stamp(reduces[0]) - stamp(maps[0])) * 1000)
    r["run_to_map100"] = f"{map_phase:.3f}"
    r["map100_to_done"] = f"{total - map_phase:.3f}"


def hadoop_breakdown():
    rows = load("hadoop.csv")
    for r in rows:
        if r["experiment"] == "local" and r["run_to_map100"]:
            local_phases(r)
    groups = defaultdict(list)
    for r in rows:
        if r["experiment"] != "smoke" and r["run_to_map100"]:
            groups[(r["experiment"], r["program"])].append(r)
    md, csv_rows = [], []
    for exp, label in (("local", "Single"), ("yarn1", "1 node"), ("yarn4", "4 nodes")):
        for program in ("mapreduce_java", "streaming_cpp"):
            rs = groups.get((exp, program), [])
            if not rs:
                continue
            col = lambda k: median([float(r[k]) for r in rs if r[k]])
            maps = int(median([float(r["maps"]) for r in rs if r["maps"]])) if any(r["maps"] for r in rs) else 0
            task = col("map_ms") / maps / 1000 if maps and any(r["map_ms"] for r in rs) else float("nan")
            # Average map tasks running at once: total task time over the map phase.
            busy = col("map_ms") / 1000 / col("run_to_map100") if any(r["map_ms"] for r in rs) else float("nan")
            md.append([label, "Java" if program == "mapreduce_java" else "C++", fmt(col("start_to_run"), 1),
                       fmt(col("run_to_map100"), 1), fmt(col("map100_to_done"), 1), maps or "n/a",
                       fmt(task, 2), fmt(busy, 1)])
            csv_rows.append([f"{label} {'Java' if program == 'mapreduce_java' else 'C++'}", col("start_to_run"),
                             col("run_to_map100"), col("map100_to_done")])
    write_table("hadoop_phases.md", ["Cell", "Prog.", "Submit", "Map", "Reduce", "Maps", "Task (s)", "Busy"],
                md, "Hadoop job phases (s) from the client log, medians.", "tbl-hadoop-phases",
                ["l", "l", "r", "r", "r", "r", "r", "r"])
    write_csv("hadoop_phases.csv", ["cell", "submit", "map", "reduce"],
              [[i, c] + [f"{v:.2f}" for v in rest] for i, (c, *rest) in enumerate(csv_rows)])


def mpi_phases():
    rows = load("phases.csv")
    by_run = defaultdict(list)
    for r in rows:
        by_run[(int(r["ranks"]), r["rep"])].append(r)
    md = []
    for n in (1, 2, 3, 4):
        runs = [v for k, v in by_run.items() if k[0] == n]
        if not runs:
            continue
        mx = median([max(float(r["map"]) for r in run) for run in runs])
        mn = median([min(float(r["map"]) for r in run) for run in runs])
        red = median([float(r["reduce"]) for run in runs for r in run if r["rank"] == "0"])
        files = sorted({int(r["files"]) for run in runs for r in run})
        mb = sorted({int(r["bytes"]) / 1e6 for run in runs for r in run})
        md.append([n, fmt(mx), fmt(mn), fmt(red, 4), f"{files[0]}-{files[-1]}" if len(files) > 1 else files[0],
                   f"{mb[0]:.1f}-{mb[-1]:.1f}" if len(mb) > 1 else f"{mb[0]:.1f}"])
    write_table("mpi_phases.md", ["Ranks", "Map max", "Map min", "Reduce", "Files", "MB"], md,
                "C++ MPI map and reduce time (s) per rank, 3 runs each.", "tbl-mpi-phases", ["r"] * 6)


def verify(runs):
    groups = defaultdict(list)
    for r in runs:
        if r["experiment"] in ("smoke", "phases"):
            continue
        groups[(r["program"], r["experiment"])].append(r)
    names = {"local": "Single", "yarn1": "YARN, 1 node", "yarn4": "YARN, 4 nodes", "mpi": "MPI, 1-4 ranks"}
    md = []
    for program in ORDER + ["prof_streaming"]:
        for exp in ("local", "yarn1", "yarn4", "mpi"):
            rs = groups.get((program, exp))
            if rs:
                exact, base = sum(r["match"] == "yes" for r in rs), sum(r["match"] == "base" for r in rs)
                text = f"{exact} of {len(rs)}" if not base else f"{base} of {len(rs)}, by base name"
                md.append([LABELS[program], names[exp], text])
    write_table("verify.md", ["Program", "Run", "Match"], md, "Outputs that match `rfc-part-00000`.", "tbl-verify",
                ["l", "l", "r"])
    return sum(len(v) for v in groups.values()), sum(r["match"] in ("yes", "base") for v in groups.values() for r in v)


def fold(line, width=96):
    """Wrap a long line at spaces, indenting the continuation."""
    out = []
    while len(line) > width:
        cut = line.rfind(" ", 0, width)
        cut = cut if cut > 0 else width
        out.append(line[:cut])
        line = "    " + line[cut:].lstrip()
    return out + [line]


def snapshots():
    """Short excerpts of one run per C++ program for the report: the command,
    the job's progress and timing lines, and the output, folded to fit the page."""
    SNAP = RES / "snapshots"
    SNAP.mkdir(exist_ok=True)
    keep = ("Start time", "End time", "Running job", "completed successfully", "Launched map", "Launched reduce",
            " map 0% ", " map 100% ")
    log = (RES / "logs" / "yarn4_streaming_cpp_r1.txt").read_text().splitlines()
    lines = []
    for i, ln in enumerate(log):
        if ln.startswith("$ ") or any(k in ln for k in keep) or (i > 0 and log[i - 1].endswith("time = ")):
            ln = ln[24:] if ln[:4].isdigit() and ln[4] == "-" else ln
            lines += fold(ln.strip() if "Launched" in ln else ln)
        elif lines and lines[-1].startswith("$ hdfs dfs -cat"):
            break
    output = (RES / "logs" / "yarn4_streaming_cpp_r1.txt").read_text().split("part-00000\n", 1)[1]
    lines += [x for ln in output.splitlines() if ln and ln != "time_ok" for x in fold(ln)]
    (SNAP / "streaming_yarn4.txt").write_text("\n".join(lines) + "\n")
    mpi = (RES / "logs" / "mpi_mpi_cpp_n4_r1.txt").read_text().splitlines()
    (SNAP / "mpi_n4.txt").write_text("\n".join(x for ln in mpi for x in fold(ln)) + "\n")


def main():
    runs = load("runs.csv")
    recheck(runs)
    g, w = group(runs), group(runs, "wall_s")
    runs_text = performance(g)
    reference(g, w)
    mpi_table(g, w)
    hadoop_breakdown()
    mpi_phases()
    checks, matched = verify(runs)
    snapshots()
    used = [r for r in runs if r["experiment"] != "smoke"]
    stats = {"runs": len(used), "checks": checks, "matched": matched, "counts": runs_text.replace(",", ";")}
    (SUMMARY / "stats.csv").write_text("key,value\n" + "".join(f"{k},{v}\n" for k, v in stats.items()))
    subprocess.run([sys.executable, str(HERE / "programmability.py")], check=True)
    print("summary written:", ", ".join(sorted(p.name for p in TABLES.glob("*.md"))))
    print(stats)


if __name__ == "__main__":
    main()
