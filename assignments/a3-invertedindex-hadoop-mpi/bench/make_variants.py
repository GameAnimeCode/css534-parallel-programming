#!/usr/bin/env python3
"""Generate the timed variant of ../src/mpi/invertedindexes.cpp.

  x_phases  the code in src/ with MPI_Wtime around the map loop and the reduce
            loop. Each rank prints one PHASES line on stderr with its map time,
            reduce time, file count and bytes read, so a run shows how evenly the
            files spread and how long the master waits on the workers.

Output goes to build/variants/, which is gitignored.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "src" / "mpi" / "invertedindexes.cpp"
OUT = HERE / "build" / "variants"


def swap(text, old, new, count=1):
    """Replace a snippet that must appear exactly `count` times."""
    found = text.count(old)
    if found != count:
        raise SystemExit(f"expected {count} of {old!r}, found {found}")
    return text.replace(old, new)


def phases(text):
    text = swap(text, '#include "mpi.h"\n', '#include "mpi.h"\n#include <cstdio>\n')
    text = swap(text, "  // Map\n", "  // Map\n  double mapStart = MPI_Wtime();\n  int nFiles = 0;\n  long nBytes = 0;\n")
    text = swap(text, "    // Stop all ranks on an unreadable file.\n",
                "    nFiles++;\n    nBytes += static_cast<long>(fs::file_size(inputPath + \"/\" + fileNames[i]));\n"
                "    // Stop all ranks on an unreadable file.\n")
    text = swap(text, "  // Reduce\n", "  double mapEnd = MPI_Wtime();\n  // Reduce\n")
    # The reduce loop is the last block of invertedIndexing(), which ends at the
    # first "}\n\nint main".
    text = swap(text, "  }\n}\n\nint main",
                "  }\n  double reduceEnd = MPI_Wtime();\n"
                "  fprintf(stderr, \"PHASES rank=%d map=%.6f reduce=%.6f files=%d bytes=%ld\\n\", myRank,\n"
                "          mapEnd - mapStart, reduceEnd - mapEnd, nFiles, nBytes);\n}\n\nint main")
    return text


def main():
    src = SRC.read_text()
    out = OUT / "x_phases"
    out.mkdir(parents=True, exist_ok=True)
    (out / "invertedindexes.cpp").write_text(phases(src))
    print(f"wrote {out.relative_to(HERE)}")


if __name__ == "__main__":
    main()
