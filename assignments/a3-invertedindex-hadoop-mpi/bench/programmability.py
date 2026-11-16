#!/usr/bin/env python3
"""Static programmability numbers for the four inverted index programs (handout Step 4).

  LoC          lines that hold code after comments and blank lines are removed
  Boilerplate  the share of those lines that hold a construct from the handout's
               boilerplate list for that library (rules below)
  CCN          the highest cyclomatic complexity of any function: 1 + the number
               of if, for, while, case, catch, &&, || and ?: in it, which is how
               lizard counts it ("else if" counts once, as an if)

Executable sizes come from results/sizes.csv, written on cssmpi by bench.py.
Writes results/summary/programmability.csv, results/tables/programmability.md
and results/programmability_lines.txt, which lists every line counted as
boilerplate so the rules can be checked by eye.
"""
import csv
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "src"
RES = HERE / "results"

PROGRAMS = [
    ("MapReduce (Java)", "mapreduce_java", [SRC / "java" / "mapreduce" / "InvertedIndexes.java"]),
    ("Hadoop Streaming (C++)", "streaming_cpp", [SRC / "mapreduce" / "mapper.cpp", SRC / "mapreduce" / "reducer.cpp"]),
    ("mpiJava (Java)", "mpijava", [SRC / "java" / "mpiJava" / "InvertedIndexing.java"]),
    ("MPI (C++)", "mpi_cpp", [SRC / "mpi" / "invertedindexes.cpp"]),
]

# Bytecode for Java is the class files; for C++ it is the executables.
SIZE_FILES = {
    "mapreduce_java": ["InvertedIndexes.class", "InvertedIndexes$Map.class", "InvertedIndexes$Reduce.class"],
    "streaming_cpp": ["mapper", "reducer"],
    "mpijava": ["InvertedIndexing.class"],
    "mpi_cpp": ["invertedindexes"],
}

# Boilerplate per library, from the handout's Step 4 table. A line counts when
# it matches a pattern or lies inside a whole function named in FUNCTIONS. A
# matched statement keeps counting while its parentheses are open, and a lone
# "{" right after it counts with it, so brace style does not change the share.
RULES = {
    "mapreduce_java": [r"\bJobConf conf\b", r"conf\.get\s*\(", r"public void (map|reduce)\s*\(",
                       r"^\s*throws IOException\s*\{"],
    "streaming_cpp": [r"\bgetenv\s*\("],
    "mpijava": [r"MPI\.Init", r"MPI\.COMM_WORLD\.(Rank|Size|Send|Recv)", r"MPI\.Finalize",
                r"if\s*\(\s*myrank\s*==\s*0\s*\)", r"static int (myrank|nprocs)", r"final static int master",
                r"Object\[\] recvObject"],
    "mpi_cpp": [r"\bMPI_(Init|Comm_rank|Comm_size|Finalize|Send|Recv|Abort)\b", r"if\s*\(\s*myRank\s*==\s*master\s*\)",
                r"^int (myRank|nProcs);", r"^const int (master|tag)\b",
                # manual (de)serialization of each keyword's list
                r"\bint bufferLength\b", r"string buffer\(", r"emits\[j\] \+= buffer;"],
}
FUNCTIONS = {"mapreduce_java": ["main", "configure"]}

DECISIONS = re.compile(r"\b(if|for|while|case|catch)\b|&&|\|\||\?")
NOT_FUNCTIONS = {"if", "for", "while", "switch", "catch", "return", "sizeof", "new"}


def strip_comments(text):
    """Remove comments and string contents but keep line breaks."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            out.append("\n" * text.count("\n", i, end))
            i = end + 2
        elif c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            out.append(c + " " * 0 + c)
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def functions(code):
    """(name, first line, last line, body text) for each top-level function body."""
    found, depth, i = [], 0, 0
    stack = []  # depth at which a function body opened
    for m in re.finditer(r"[{}]", code):
        if m.group() == "{":
            head = code[:m.start()].rstrip()
            head = re.sub(r"\s*(throws\s+[\w.,\s]+|const)$", "", head)
            name = re.search(r"(\w+)\s*\([^()]*(?:\([^()]*\)[^()]*)*\)$", head)
            if not stack and name and name.group(1) not in NOT_FUNCTIONS:
                stack.append((name.group(1), m.start(), depth))
            depth += 1
        else:
            depth -= 1
            if stack and stack[-1][2] == depth:
                fname, start, _ = stack.pop()
                head_start = code.rfind("\n", 0, code.rfind(fname, 0, start)) + 1
                found.append((fname, code.count("\n", 0, head_start) + 1, code.count("\n", 0, m.end()) + 1,
                              code[start:m.end()]))
    return found


def ccn(body):
    return 1 + len(DECISIONS.findall(re.sub(r"else\s+if", "if", body)))


def analyze(key, paths):
    loc, marked, worst, lines_out = 0, 0, ("", 0), []
    for path in paths:
        original = path.read_text().split("\n")
        code = strip_comments(path.read_text())
        lines = code.split("\n")
        funcs = functions(code)
        for name, first, last, body in funcs:
            if ccn(body) > worst[1]:
                worst = (f"{path.name}:{name}", ccn(body))
        whole = {ln for name, first, last, _ in funcs if name in FUNCTIONS.get(key, []) for ln in range(first, last + 1)}
        rules = [re.compile(r) for r in RULES[key]]
        depth, previous = 0, False
        for number, line in enumerate(lines, 1):
            if not line.strip():
                continue
            loc += 1
            hit = (number in whole or depth > 0 or any(r.search(line) for r in rules)
                   or (previous and line.strip() == "{"))
            depth = depth + line.count("(") - line.count(")") if hit else 0
            previous = hit
            if hit:
                marked += 1
                lines_out.append(f"{path.name}:{number}: {original[number - 1].strip()}")
    return loc, marked, worst, lines_out


def sizes():
    rows = list(csv.DictReader((RES / "sizes.csv").open()))
    mine = {(r["program"], r["file"]): int(r["bytes"]) for r in rows if r["owner"] == "mine"}
    return {k: sum(mine[(k, f)] for f in files) for k, files in SIZE_FILES.items()}


def main():
    size = sizes()
    table, csv_rows, listing = [], [], []
    for label, key, paths in PROGRAMS:
        loc, marked, (where, worst), lines_out = analyze(key, paths)
        pct = 100 * marked / loc
        table.append([label, loc, f"{size[key]:,}", f"{pct:.1f}%", worst])
        csv_rows.append([key, loc, size[key], marked, f"{pct:.1f}", worst, where])
        listing += [f"== {label}: {marked} of {loc} lines, highest CCN {worst} in {where}"] + lines_out + [""]
    (RES / "summary").mkdir(parents=True, exist_ok=True)
    with (RES / "summary" / "programmability.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["program", "loc", "bytes", "boilerplate_lines", "boilerplate_pct", "ccn", "ccn_function"])
        w.writerows(csv_rows)
    (RES / "programmability_lines.txt").write_text("\n".join(listing))
    lines = ["|Library|LoC|Executable (bytes)|Boilerplate %|CCN|", "|:--|--:|--:|--:|--:|"]
    lines += ["|" + "|".join(str(c) for c in row) + "|" for row in table]
    lines += ["", ": Programmability. {#tbl-programmability}", ""]
    (RES / "tables").mkdir(parents=True, exist_ok=True)
    (RES / "tables" / "programmability.md").write_text("\n".join(lines))
    for row in csv_rows:
        print(row)


if __name__ == "__main__":
    main()
