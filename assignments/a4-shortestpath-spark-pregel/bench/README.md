# Program 4 Benchmarks

These scripts time the Spark `ShortestPath` program and the Pregel+ `sssp` app on CSSMPI and turn the results into the tables and charts in `../writeup.qmd`. Every run happens on cssmpi12 inside `~/prog4` (Spark) or `~/pregel+/sssp` (Pregel+), built with the course's `sp_compile.sh` and `make`, and every run's printed distance is checked: 41 from 0 to 1500 for Spark, 44 from 2 to 1500 for Pregel+.

`spark_quick.sh` is the earlier one-run sweep of the 12 Spark cases. It is kept as it is and is not part of the suite.

## Files

| File | Runs on | Purpose |
| :--- | :--- | :--- |
| `run_cssmpi.py` | local | Driver: `all`, `push`, `start`, `status`, `pull`, `clean`, plus `run`, `put` and `get` for one-off commands. Reads `.local/cssmpi.env`, masks connection details in all output, and refuses remote paths outside `~/prog4`. |
| `make_variants.py` | local | Writes `build/variants/<name>/` (gitignored): one copy of `ShortestPath.java` per experiment, each changed in one place by a `swap()` that fails unless the snippet matches. |
| `bench.py` | CSSMPI | Builds everything, runs the phases one at a time, and puts the workers files back when it exits. Python 3.9, which CSSMPI has. |
| `summarize.py` | local | Reads `results/` and writes `results/summary/*.csv` (chart data), `results/tables/*.md` (report tables and the Amdahl derivations) and `results/snapshots/`. It writes every file even with no data, so the report builds before the first run. |
| `make_figures.py` | local | Writes `../figures/bfs-rounds.drawio.svg`, the Spark round and Pregel+ superstep diagram. |
| `results/` | local | Data pulled back from CSSMPI: `runs.csv`, `spark_tasks.csv`, `iters.csv`, `pregel.csv`, `machine.txt`, `progress.txt`, `prof_spark.txt` and `logs/`. |

All scripts are Python with no third-party packages.

## Setup

`.local/cssmpi.env` in the repo root holds the connection details, as for the earlier programs, and `SSH_ADDRESS` must be cssmpi12: `bench.py` refuses to run anywhere else, since it is the Spark master and the HDFS NameNode. The UW VPN has to be on.

On CSSMPI:

- `~/prog4` holds the course files: `sp_compile.sh`, the `jars` link, `graph.txt` (3000 vertices) and `google-collections-1.0.jar`.
- `~/spark-4.0.0-bin-hadoop3` is installed with `conf/spark-env.sh` set to master cssmpi12.uwb.edu, ports 58420 to 58423.
- `~/pregel+/sssp` is built and has only `graph.txt` in `input/`. `~/hadoop-3.4.1/etc/hadoop` holds `workers1` to `workers6`, each listing cssmpi12 up to cssmpi(11+N).
- `~/mpd.hosts` lists cssmpi13 to cssmpi17. The script does not change it.

## Running

```sh
assignments/a4-shortestpath-spark-pregel/bench/run_cssmpi.py all    # about 4.5 hours
scripts/build-writeup.sh a4-shortestpath-spark-pregel
```

`all` pushes and builds, starts the suite, waits, pulls the results, summarizes them, draws the figure and cleans up. If the suite does not finish, it stops before cleaning. By hand:

```sh
assignments/a4-shortestpath-spark-pregel/bench/run_cssmpi.py push           # copy sources, variants and bench.py; build
assignments/a4-shortestpath-spark-pregel/bench/run_cssmpi.py start smoke    # one Spark and one Pregel+ run, rep 0
assignments/a4-shortestpath-spark-pregel/bench/run_cssmpi.py run 'rm -rf bench/results/*'
assignments/a4-shortestpath-spark-pregel/bench/run_cssmpi.py start          # setup build pregel spark
assignments/a4-shortestpath-spark-pregel/bench/run_cssmpi.py status
assignments/a4-shortestpath-spark-pregel/bench/run_cssmpi.py pull
python3 assignments/a4-shortestpath-spark-pregel/bench/summarize.py
python3 assignments/a4-shortestpath-spark-pregel/bench/make_figures.py
assignments/a4-shortestpath-spark-pregel/bench/run_cssmpi.py clean
```

`start` takes settings before the phases: `start SPARK_REPS=5 spark` adds a fifth Spark round to a finished suite, since runs whose log is complete are skipped. `SPARK_NODES=1,6` limits the node counts. `push` stops if `~/prog4/ShortestPath.java` or `Data.java` differs from `../src/spark`, printing the diff; `FORCE=1` pushes anyway.

`clean` refuses to run while a benchmark is going. It puts back the Spark and Hadoop `workers` files if a backup is left, closes any mpd ring, removes `~/prog4/bench`, and prints both workers files and the count of Spark and Hadoop daemons on cssmpi12. It does not stop daemons, since the cluster may be in use by hand.

## Experiments

| Phase | What it measures | Runs |
| :--- | :--- | :--- |
| `pregel` | `./run.sh N` on 1 to 6 computing nodes, the handout's Step 4 table: Load, Communication, Computation and Dump time as rank 0 prints them, plus supersteps, messages and the `mpiexec` wall time from `run.sh`'s time stamps. | 5 per node count |
| `spark` | The handout's 12 cases (1 to 6 nodes, 1 or 2 cores per node) on the final program, plus the experiments below. | 4 per cell |

The Spark phase also runs, in the same sessions:

| Program | Cells | Question |
| :--- | :--- | :--- |
| `base` | 1 node 1 core, 6 nodes 12 cores | What the partition change bought: the original `textFile(inputFile)`, 2 partitions. It matches `HEAD~1`'s `ShortestPath.java`. |
| `cache` | same | Whether caching each round's RDD helps the original read. |
| `both` | same | Partitions and caching together. |
| `part2x` | 6 nodes, 6 and 12 cores | One partition per core against two. |
| `x_iters` | 1 node 1 core, 6 nodes 12 cores | Where the time goes: one line per round, and the Spark event log for task, job, GC and shuffle wait totals. |
| `prof` | 1 node 1 core, 5 nodes 5 cores, 6 nodes 12 cores | The professor's `ShortestPath.jar`, run in place from the class directory if it is readable. `results/prof_spark.txt` records what was found. |

`part` at 1 node 1 core and at 6 nodes 12 cores is the matrix cell itself, so the variant table compares against runs from the same sessions.

### Repetitions and Time

One Spark run takes 60s to 340s, so the 10-run medians from the earlier programs do not fit. Estimated from the quick A/B runs, one Spark round is about 57 minutes: about 25 minutes in the 1-node session (the 1-core runs of every variant, and the professor's 1-core run at about 340s), about 15 minutes on 6 nodes, and under 6 minutes for each of 2 to 5 nodes, plus about 40s per cluster start and stop. Without a readable professor's jar it is about 45 minutes. Four rounds take about 3.8 hours. Pregel+ runs take about 10s each plus 60s to 90s of HDFS reformat and restart, so 30 runs take about 50 minutes. The whole suite is about 4.6 hours, which leaves room on a shared cluster. Rounds are the outer loop, so a suite stopped early still has whole rounds.

Spark therefore reports medians of 4 runs, with the mean beside them, and Pregel+ medians of 5.

### Spark Sessions

For each round and each node count from 1 to 6:

1. Check that no Hadoop daemon and no Spark daemon of this user runs on cssmpi12 to cssmpi17. Spark and Hadoop share ports 58420 to 58423.
2. Write the first N hosts into `$SPARK_HOME/conf/workers` (backed up to `bench/spark-workers.orig` once), start the master and the workers, and wait for the master's `/json/` page on port 58421 to show N live workers. One retry, then the suite stops.
3. Run the session's programs with the handout's command, `spark-submit --class ShortestPath --master spark://cssmpi12.uwb.edu:58420 --executor-memory 1G --total-executor-cores C <jar> graph.txt 0 1500`. The order rotates by one each round so no program always runs first.
4. `$SPARK_HOME/sbin/stop-all.sh` by full path in a `finally`, because Hadoop's `stop-all.sh` is also on `PATH`.

With N workers and C cores, the standalone master spreads the cores over the workers, so `C = N` puts one core on each node and `C = 2N` two. Each worker gets one executor with 1G.

Each cell uses the `Elapsed time is` the program prints. `bench.py` also records the wall time of `spark-submit`. After each run it reads the executors' `stderr` under `$SPARK_HOME/work/<app-id>/` (the home directory is shared by all nodes) for "Not enough space to cache" and spill lines, then deletes that folder, which also holds Spark's copy of the submitted jar. The `x_iters` runs write an event log to `bench/events/`, which is parsed for the jobs and tasks inside the program's own timer and then deleted. The event log adds some work, so `x_iters` times are not used in the speedup tables.

### Pregel+ Runs

Each run follows `all.sh`, with stdin handled:

1. Check that no Spark or Hadoop daemon of this user is up.
2. Copy `workersN` over `workers` (backed up to `bench/hadoop-workers.orig` once), since `start-dfs.sh` always reads `workers`. `rm-hadoop-tmp-files.sh workersN`, then `reformat.sh` with `Y` answers on stdin, and wait for N DataNodes and the end of safe mode.
3. `timeout 600 ./run.sh N` in `~/pregel+/sssp`, with output to a file and stdin from `/dev/null`. `run.sh` boots the mpd ring with `CSSmpdboot`, which hangs on a pipe, and `mpiexec` forwards stdin to rank 0.
4. `mpdallexit` and `$HADOOP_HOME/sbin/stop-all.sh` in a `finally`.

The node counts rotate each round. The ring always holds all six hosts in the order cssmpi12, 17, 16, 15, 14, 13, so `mpiexec -n 4` puts ranks on cssmpi12, 17, 16 and 15 while the DataNodes are cssmpi12 to 15. The run reads its input from HDFS either way.

The handout's Total column is Load + Communication + Computation + Dump. Its rows add up that way to the last digit (2 nodes: 0.563562 + 0.021180 + 0.511442 + 0.163883 = 1.260067), even though Pregel+ starts its computation timer before the supersteps and so counts communication inside Computation too. `bench.py` computes Total the same way so the columns compare.

## Notes

- Results are committed, so `bench.py` replaces the login, home directory, class directory and `10.x` addresses in every log, and keeps only the lines it parses. Spark logs keep the command, the executor grants, the timer lines, the distance, warnings and errors. Pregel+ logs keep the timers, the supersteps, the time stamps and the line for vertex 1500; the `CSSmpdboot` output, which lists every host's address, is dropped. Cluster start and stop output goes to `bench/admin.log`, which stays on CSSMPI.
- `results/machine.txt` records the CPU, Java, Spark, Hadoop and MPI versions and the line count and checksum of `graph.txt`.
- CSSMPI is shared. `runs.csv` and `pregel.csv` record cssmpi12's 1-minute load next to every run.
- `BENCH_LOCAL=1` runs the Spark phase against a standalone master and worker instances on the local machine, with `localhost` in place of the cssmpi hosts, to test the script. It is capped so it cannot take over the machine: at most 2 workers of 2 cores (4 cores in total), runs that ask for more cores are skipped, every Spark process runs under `nice -n 19`, and the Pregel+ phase is refused. Each run still takes 2 to 4 minutes, so run nothing else heavy beside it, and prefer `SPARK_NODES=1 SPARK_REPS=1`.
