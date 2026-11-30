#!/usr/bin/env python3
"""Summarize the CSSMPI benchmark results for the writeup.

Reads results/runs.csv, spark_tasks.csv, iters.csv and pregel.csv, then writes
  results/summary/*.csv    small tables that the pgfplots charts read
  results/tables/*.md      Markdown tables and the Amdahl derivations that
                           writeup.qmd includes
  results/snapshots/*.txt  short run excerpts for the report
Every file is written even with no data yet (cells read "n/a"), so the report
builds before the first run. Rep 0 is the smoke round and is left out.
Run it after pulling new results: python3 bench/summarize.py [results dir]
"""
import csv
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "results"
SUMMARY = RES / "summary"
TABLES = RES / "tables"
SNAP = RES / "snapshots"

# The handout's tables. Spark: (nodes, cores per node) -> seconds.
HANDOUT_SPARK = {(1, 1): 340.686, (1, 2): 277.405, (2, 1): 215.953, (2, 2): 215.827, (3, 1): 219.092,
                 (3, 2): 217.560, (4, 1): 220.728, (4, 2): 218.463, (5, 1): 194.968, (5, 2): 215.408,
                 (6, 1): 215.779, (6, 2): 216.201}
# Pregel+: nodes -> (load, communication, computation, dump, total).
HANDOUT_PREGEL = {1: (0.456048, 0.000003, 1.012994, 0.139599, 1.608644),
                  2: (0.563562, 0.021180, 0.511442, 0.163883, 1.260067),
                  3: (0.626985, 0.042669, 0.411929, 0.191949, 1.273532),
                  4: (0.702647, 0.077753, 0.386865, 0.210877, 1.378142),
                  5: (0.572339, 0.024263, 0.221767, 0.379961, 1.198330),
                  6: (0.747742, 0.107822, 0.368024, 0.493744, 1.717512)}
VARIANTS = [("base", "Original read", "2"), ("part", "Partitions", "1 per core"), ("cache", "Cache", "2"),
            ("both", "Partitions and cache", "1 per core")]


def load(name):
    path = RES / name
    rows = list(csv.DictReader(path.open())) if path.exists() else []
    return [r for r in rows if r.get("rep") != "0"]


def median(values):
    return statistics.median(values) if values else float("nan")


def mean(values):
    return statistics.fmean(values) if values else float("nan")


def fmt(value, digits=3):
    return "n/a" if value is None or value != value else f"{value:.{digits}f}"


def ratio(a, b):
    return a / b if a == a and b == b and b else float("nan")


def write_csv(name, header, rows):
    SUMMARY.mkdir(parents=True, exist_ok=True)
    with (SUMMARY / name).open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        # pgfplots skips "nan" points but cannot parse "n/a".
        w.writerows([["nan" if c == "n/a" else c for c in row] for row in rows])


def write_table(name, header, rows, caption, label, align=None):
    TABLES.mkdir(parents=True, exist_ok=True)
    align = align or ["r"] * len(header)
    # Pandoc keeps a pipe table's natural widths only while every line stays
    # within 72 characters. Past that it sizes columns by the separator's
    # dashes, so those are then made as long as each column's widest cell.
    body = ["|" + "|".join(str(c) for c in row) + "|" for row in rows]
    widths = [3] * len(header)
    if any(len(ln) > 72 for ln in ["|" + "|".join(header) + "|"] + body):
        # Two extra dashes per column keep a gap between neighboring headers.
        widths = [max(len(str(c)) for c in col) + 4 for col in zip(header, *rows)] if rows else widths
    sep = [("-" * (w - 1) + ":") if a == "r" else (":" + "-" * (w - 1)) for a, w in zip(align, widths)]
    lines = ["|" + "|".join(header) + "|", "|" + "|".join(sep) + "|"] + body
    lines += ["", f": {caption} {{#{label}}}", ""]
    (TABLES / name).write_text("\n".join(lines))


def write_text(name, text):
    TABLES.mkdir(parents=True, exist_ok=True)
    (TABLES / name).write_text(text)


def num(r, key):
    try:
        return float(r[key])
    except (KeyError, TypeError, ValueError):
        return None


# ---------------------------------------------------------------- Spark

def spark_groups(runs):
    """(program, nodes, cores) -> times of runs that printed distance 41."""
    out = defaultdict(list)
    for r in runs:
        if r["match"] == "yes" and r["time_s"]:
            out[(r["program"], int(r["nodes"]), int(r["cores"]))].append(float(r["time_s"]))
    return out


def counts_text(values_by_key):
    n = sorted({len(v) for v in values_by_key if v})
    return "n/a" if not n else (str(n[0]) if len(n) == 1 else f"{n[0]} to {n[-1]}")


def spark_matrix(g):
    base = median(g.get(("part", 1, 1), []))
    rows, csv_rows, used = [], [], []
    for n in range(1, 7):
        for per in (1, 2):
            v = g.get(("part", n, n * per), [])
            used.append(v)
            med = median(v)
            hand = HANDOUT_SPARK[(n, per)]
            # The grading speedup: the professor's 1-core time over this row's median.
            rows.append([n, per, n * per, fmt(med, 1), fmt(mean(v), 1), fmt(ratio(base, med), 3),
                         fmt(ratio(HANDOUT_SPARK[(1, 1)], med), 3)])
            csv_rows.append([n, per, n * per, fmt(med, 2), fmt(ratio(base, med), 3),
                             fmt(HANDOUT_SPARK[(1, 1)] / hand, 3)])
    runs = counts_text(used)
    write_table("spark_matrix.md", ["Nodes", "Cores/node", "Cores", "Median (s)", "Mean (s)", "Speedup",
                                    "vs. 340.686s"], rows, "Spark times on CSSMPI, medians.", "tbl-spark")
    write_csv("spark_matrix.csv", ["nodes", "per", "cores", "median", "speedup", "prof_speedup"], csv_rows)
    return runs


def spark_variants(g):
    rows, csv_rows = [], []
    final1 = median(g.get(("part", 1, 1), []))
    for i, (program, label, parts) in enumerate(VARIANTS):
        one, twelve = median(g.get((program, 1, 1), [])), median(g.get((program, 6, 12), []))
        rows.append([label, parts, fmt(one, 1), fmt(twelve, 1), fmt(ratio(one, twelve), 2),
                     fmt(ratio(final1, twelve), 2)])
        csv_rows.append([i, program, fmt(one, 2), fmt(twelve, 2)])
    write_table("spark_variants.md", ["Variant", "Partitions", "1 core (s)", "12 cores (s)", "Speedup",
                                      f"vs. {fmt(final1, 1)}s"], rows,
                "Spark variants, medians.", "tbl-variants",
                ["l", "l", "r", "r", "r", "r"])
    write_csv("spark_variants.csv", ["idx", "program", "c1", "c12"], csv_rows)


def spark_partitions(g):
    rows = []
    for cores in (6, 12):
        one, two = median(g.get(("part", 6, cores), [])), median(g.get(("part2x", 6, cores), []))
        rows.append([cores, cores, fmt(one, 1), 2 * cores, fmt(two, 1)])
    write_table("spark_partitions.md", ["Cores", "Partitions", "Median (s)", "Partitions", "Median (s)"], rows,
                "Partitions per core on 6 nodes, medians.", "tbl-partitions")


def cache_warnings(runs):
    rows = []
    for program, label, _ in VARIANTS:
        for n, cores in ((1, 1), (6, 12)):
            rs = [r for r in runs if r["program"] == program and int(r["nodes"]) == n and int(r["cores"]) == cores]
            if rs:
                rows.append([label, cores, len(rs), fmt(median([float(r["cache_warn"] or 0) for r in rs]), 0),
                             fmt(median([float(r["spill_lines"] or 0) for r in rs]), 0)])
    write_table("spark_cache.md", ["Variant", "Cores", "Runs", "Cache misses", "Spills"], rows,
                "Executor log lines per run, medians.", "tbl-cache", ["l", "r", "r", "r", "r"])


def spark_rounds(iters, tasks):
    """Per-round times of the x_iters runs and the event-log totals."""
    by_run = defaultdict(list)
    for r in iters:
        by_run[(int(r["cores"]), r["rep"])].append((int(r["round"]), int(r["active"]), int(r["ms"])))
    rounds = {1: defaultdict(list), 12: defaultdict(list)}
    loads, counts = defaultdict(list), defaultdict(list)
    active = {}
    for (cores, rep), seq in by_run.items():
        seq.sort()
        counts[cores].append(len(seq))
        loads[cores].append(seq[0][2] / 1000)
        for (k, a, ms), (_, _, nxt) in zip(seq, seq[1:]):
            rounds.setdefault(cores, defaultdict(list))[k].append((nxt - ms) / 1000)
            active[k] = a
    csv_rows = []
    for k in sorted(set(rounds[1]) | set(rounds[12])):
        csv_rows.append([k, active.get(k, ""), fmt(median(rounds[1].get(k, [])), 3),
                         fmt(median(rounds[12].get(k, [])), 3)])
    write_csv("spark_rounds.csv", ["round", "active", "c1", "c12"], csv_rows)
    t = defaultdict(list)
    for r in tasks:
        t[int(r["cores"])].append(r)
    rows = []
    for cores in (1, 12):
        rs = t.get(cores, [])
        col = lambda k: median([float(r[k]) / 1000 for r in rs if r[k] != ""]) if rs else float("nan")
        every = [x for lst in rounds[cores].values() for x in lst]
        rows.append([cores, fmt(median(counts[cores]), 0), fmt(median(loads[cores]), 2), fmt(median(every), 2),
                     fmt(col("window_ms"), 1), fmt(col("jobs_ms"), 1), fmt(col("task_ms"), 1), fmt(col("gc_ms"), 1),
                     fmt(col("fetch_wait_ms"), 1)])
    write_table("spark_rounds.md", ["Cores", "Rounds", "First", "Round", "Timed", "In jobs", "Tasks", "GC",
                                    "Fetch"], rows,
                "Spark time breakdown (s), medians.",
                "tbl-rounds")
    return t


def amdahl_spark(t, g):
    med = lambda cores, k: median([float(r[k]) for r in t.get(cores, [])]) / 1000 if t.get(cores) else float("nan")
    window, task, task12 = med(1, "window_ms"), med(1, "task_ms"), med(12, "task_ms")
    if task != task:
        write_text("amdahl_spark.md", "> \\fillin{Spark numbers: run the suite and summarize.py.}\n")
        return
    s = (window - task) / window
    pred = 1 / (s + (1 - s) / 12)
    meas = ratio(median(g.get(("part", 1, 1), [])), median(g.get(("part", 6, 12), [])))
    write_text("amdahl_spark.md", f"""> **Spark.** The tasks divide across cores, and the driver's scheduling between them stays serial. On 1 core the tasks ran for {task:.2f}s of the {window:.2f}s timed (@tbl-rounds):
>
> $$s = \\frac{{{window:.2f} - {task:.2f}}}{{{window:.2f}}} \\approx {s:.4f} \\qquad S(12) = \\frac{{1}}{{{s:.4f} + \\frac{{{1 - s:.4f}}}{{12}}}} \\approx {pred:.2f}$$
>
> The measured speedup is {fmt(meas, 2)}. The law assumes the task time stays fixed, but it grew to {task12:.1f}s on 12 cores.
""")


# ---------------------------------------------------------------- Pregel+

COLS = ["load", "comm", "comp", "dump", "total"]


def pregel(rows):
    g = defaultdict(list)
    for r in rows:
        if r["match"] == "yes" and r["total"]:
            g[int(r["nodes"])].append(r)
    med = {n: {k: median([float(r[k]) for r in g.get(n, [])]) for k in COLS + ["wall", "supersteps", "msgs"]}
           for n in range(1, 7)}
    base = med[1]["total"]
    md, csv_rows = [], []
    for n in range(1, 7):
        m = med[n]
        md.append([n] + [fmt(m[k], 4) for k in COLS] + [fmt(ratio(base, m["total"]), 3)])
        h = HANDOUT_PREGEL[n]
        csv_rows.append([n] + [fmt(m[k], 4) for k in COLS] + [fmt(ratio(base, m["total"]), 3),
                                                              f"{HANDOUT_PREGEL[1][4] / h[4]:.3f}"])
    head = ["Nodes", "Load (s)", "Comm. (s)", "Comp. (s)", "Dump (s)", "Total (s)", "Speedup"]
    runs = counts_text([g.get(n, []) for n in range(1, 7)])
    write_table("pregel.md", head, md, "Pregel+ times on CSSMPI, medians.", "tbl-pregel")
    write_table("pregel_extra.md", ["Nodes", "Supersteps", "Messages", "mpiexec (s)"],
                [[n, fmt(med[n]["supersteps"], 0), fmt(med[n]["msgs"], 0), fmt(med[n]["wall"], 2)]
                 for n in range(1, 7)], "Pregel+ run statistics, medians.",
                "tbl-pregel-extra")
    write_csv("pregel.csv", ["nodes", "load", "comm", "comp", "dump", "total", "speedup", "prof_speedup"],
              csv_rows)
    return med, runs


def amdahl_pregel(med):
    one, two = med[1], med[2]
    if one["total"] != one["total"]:
        write_text("amdahl_pregel.md", "> \\fillin{Pregel+ numbers: run the suite and summarize.py.}\n")
        return
    s = (one["load"] + one["dump"]) / one["total"]
    pred = 1 / (s + (1 - s) / 2)
    write_text("amdahl_pregel.md", f"""> **Pregel+.** Only the computation divides across workers, so Load and Dump count as serial. On 1 node they take {one['load']:.4f}s and {one['dump']:.4f}s of the {one['total']:.4f}s Total (@tbl-pregel):
>
> $$s = \\frac{{{one['load']:.4f} + {one['dump']:.4f}}}{{{one['total']:.4f}}} \\approx {s:.4f} \\qquad S(2) = \\frac{{1}}{{{s:.4f} + \\frac{{{1 - s:.4f}}}{{2}}}} \\approx {pred:.2f}$$
>
> The measured speedup on 2 nodes is {fmt(ratio(one['total'], two['total']), 2)}. The law assumes the serial part stays fixed, but Load and Dump grew from {one['load'] + one['dump']:.3f}s to {two['load'] + two['dump']:.3f}s.
""")


# ---------------------------------------------------------------- checks, snapshots

def verify(runs, prows):
    md = []
    labels = {"part": "Spark, final", "base": "Spark, original read", "cache": "Spark, cache",
              "both": "Spark, partitions and cache", "part2x": "Spark, 2 partitions per core",
              "x_iters": "Spark, timed rounds", "prof": "Spark, professor's jar"}
    for program, label in labels.items():
        rs = [r for r in runs if r["program"] == program]
        if rs:
            dists = sorted({r["distance"] for r in rs})
            md.append([label, len(rs), sum(r["match"] == "yes" for r in rs), ", ".join(d or "none" for d in dists)])
    if prows:
        dists = sorted({f"{float(r['distance']):g}" if r["distance"] else "" for r in prows})
        md.append(["Pregel+ sssp", len(prows), sum(r["match"] == "yes" for r in prows),
                   ", ".join(d or "none" for d in dists)])
    write_table("verify.md", ["Program", "Runs", "Expected", "Distances"], md,
                "Distances produced by each run.",
                "tbl-verify", ["l", "r", "r", "l"])
    return sum(int(x[1]) for x in md), sum(int(x[2]) for x in md)


def fold(line, width=96):
    out = []
    while len(line) > width:
        # Look past the continuation indent, or a long token would loop forever.
        cut = line.rfind(" ", 5, width)
        cut = cut if cut > 5 else width
        out.append(line[:cut])
        line = "    " + line[cut:].lstrip()
    return out + [line]


def snapshot(src, dest, keep=None):
    path = RES / "logs" / src
    SNAP.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        (SNAP / dest).write_text(f"({src} not run yet)\n")
        return
    lines = []
    for ln in path.read_text().splitlines():
        if keep and not any(k in ln for k in keep):
            continue
        # Drop Spark's date and time prefix, which only adds width.
        ln = ln[18:] if len(ln) > 18 and ln[:2].isdigit() and ln[2] == "/" else ln
        lines += fold(ln)
    (SNAP / dest).write_text("\n".join(lines) + "\n")


def snapshots():
    spark_keep = ["$ ", "Connected to Spark", "Granted executor", "Elapsed", "takes distance", "Timer"]
    snapshot("spark_part_n1_c1_r1.txt", "spark_n1_c1.txt", spark_keep)
    snapshot("spark_part_n6_c12_r1.txt", "spark_n6_c12.txt", spark_keep)
    path = RES / "logs" / "pregel_n6_r1.txt"
    snapshot("pregel_n6_r1.txt", "pregel_n6.txt")
    if path.exists():
        # Keep the first and last supersteps only.
        lines = (SNAP / "pregel_n6.txt").read_text().splitlines()
        steps = [i for i, ln in enumerate(lines) if ln.startswith(("Superstep", "#msgs"))]
        if len(steps) > 8:
            cut = set(steps[4:-4])
            lines = [ln for i, ln in enumerate(lines) if i not in cut or i == steps[4]]
            lines = [("..." if i == steps[4] else ln) for i, ln in enumerate(lines)]
        (SNAP / "pregel_n6.txt").write_text("\n".join(lines) + "\n")


def main():
    runs, tasks, iters, prows = load("runs.csv"), load("spark_tasks.csv"), load("iters.csv"), load("pregel.csv")
    g = spark_groups(runs)
    spark_runs = spark_matrix(g)
    spark_variants(g)
    spark_partitions(g)
    cache_warnings(runs)
    t = spark_rounds(iters, tasks)
    amdahl_spark(t, g)
    med, pregel_runs = pregel(prows)
    amdahl_pregel(med)
    checks, matched = verify(runs, prows)
    snapshots()
    stats = {"spark_runs": len(runs), "pregel_runs": len(prows), "checks": checks, "matched": matched,
             "spark_reps": spark_runs, "pregel_reps": pregel_runs}
    SUMMARY.mkdir(parents=True, exist_ok=True)
    (SUMMARY / "stats.csv").write_text("key,value\n" + "".join(f"{k},{v}\n" for k, v in stats.items()))
    print("summary written:", ", ".join(sorted(p.name for p in TABLES.glob("*.md"))))
    print(stats)


if __name__ == "__main__":
    main()
