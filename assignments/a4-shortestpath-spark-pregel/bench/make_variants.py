#!/usr/bin/env python3
"""Generate the Spark variants of ../src/spark/ShortestPath.java.

Each variant changes one thing in the final program, so a timing difference
points at that change:

  part     the final program as it is in src/: textFile() with one partition
           per executor core (spark.cores.max)
  base     the original read, jsc.textFile(inputFile), which gives 2 partitions
           for the 21MB graph whatever the core count
  cache    base plus cache(): the initial mapToPair and each round's mapValues
           are cached, and the previous round's network is unpersisted once the
           while condition's count() has built the new one
  both     part plus the same caching
  part2x   part with two partitions per core instead of one
  x_iters  part with one ITER line per while-loop round on stderr: the round,
           the active vertex count the condition already computed, and the ms
           since the timer started. It adds no Spark action.

Output goes to build/variants/<name>/ShortestPath.java (gitignored), next to a
copy of Data.java.
"""
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "src" / "spark"
OUT = HERE / "build" / "variants"

READ = """    // Add partition per executor core, so every core gets a task.
    int partitions = conf.getInt("spark.cores.max", jsc.defaultParallelism());
    JavaRDD<String> lines = jsc.textFile(inputFile, partitions);
"""
CORES = 'int partitions = conf.getInt("spark.cores.max", jsc.defaultParallelism());'
LOOP = '    while (network.filter(d -> d._2().status.equals("ACTIVE")).count() > 0) {\n'
INITIAL_END = "      return new Tuple2<>(curr, d);\n    });\n"
ROUND_END = "        return new Data(value.neighbors, value.distance, prev, status);\n      });\n"
TIMER_END = "    long endTime = System.currentTimeMillis();\n"


def swap(text, old, new, count=1):
    """Replace a snippet that must appear exactly `count` times."""
    found = text.count(old)
    if found != count:
        raise SystemExit(f"expected {count} of {old!r}, found {found}")
    return text.replace(old, new)


def base(text):
    return swap(text, READ, "    JavaRDD<String> lines = jsc.textFile(inputFile);\n")


def cache(text):
    text = swap(text, INITIAL_END, "      return new Tuple2<>(curr, d);\n    }).cache();\n")
    text = swap(text, ROUND_END,
                "        return new Data(value.neighbors, value.distance, prev, status);\n      }).cache();\n")
    return swap(text, LOOP,
                "    JavaPairRDD<String, Data> previous = null;\n" + LOOP +
                "      // count() above built the new network, so the last one can go.\n"
                "      if (previous != null) {\n        previous.unpersist();\n      }\n"
                "      previous = network;\n")


def part2x(text):
    return swap(text, CORES, CORES.replace("int partitions = ", "int partitions = 2 * "))


def iters(text):
    text = swap(text, LOOP,
                "    long active;\n    int round = 0;\n"
                '    while ((active = network.filter(d -> d._2().status.equals("ACTIVE")).count()) > 0) {\n'
                "      round++;\n"
                '      System.err.println("ITER " + round + " active=" + active + " ms="\n'
                "          + (System.currentTimeMillis() - startTime));\n")
    return swap(text, TIMER_END, TIMER_END +
                '    System.err.println("ITER_END rounds=" + round + " ms=" + (endTime - startTime));\n')


VARIANTS = {
    "part": lambda t: t,
    "base": base,
    "cache": lambda t: cache(base(t)),
    "both": cache,
    "part2x": part2x,
    "x_iters": iters,
}


def main():
    src = (SRC / "ShortestPath.java").read_text()
    for name, make in VARIANTS.items():
        out = OUT / name
        out.mkdir(parents=True, exist_ok=True)
        (out / "ShortestPath.java").write_text(make(src))
        shutil.copy2(SRC / "Data.java", out / "Data.java")
    print(f"wrote {', '.join(VARIANTS)} in {OUT.relative_to(HERE)}")


if __name__ == "__main__":
    main()
