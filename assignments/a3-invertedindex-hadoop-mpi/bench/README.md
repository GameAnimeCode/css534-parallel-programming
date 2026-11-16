# Program 3 Benchmarks

These scripts time the four inverted index programs on CSSMPI and turn the results into the tables and charts in `../writeup.qmd`. Every run happens on CSSMPI inside `~/prog3`, built with the course's own Makefiles, `compile.sh` and `javac`, and every run's output is compared with the professor's `rfc-part-00000`.

## Files

| File | Runs on | Purpose |
| :--- | :--- | :--- |
| `run_cssmpi.py` | local | Driver: `all`, `push`, `start`, `status`, `pull`, `clean`, plus `run`, `put` and `get` for one-off commands. Reads `.local/cssmpi.env`, masks connection details in all output, and refuses remote paths outside `~/prog3`. |
| `make_variants.py` | local | Writes `build/variants/x_phases/` (gitignored): the MPI program with `MPI_Wtime` around the map and reduce loops. |
| `bench.py` | CSSMPI | Builds everything, runs the phases one at a time, and puts the cluster settings back when it exits. Python 3.9, which CSSMPI has. |
| `summarize.py` | local | Reads `results/` and writes `results/summary/*.csv` (chart data) and `results/tables/*.md` (report tables), then runs `programmability.py`. |
| `programmability.py` | local | LoC, boilerplate share and highest CCN for the handout's Step 4 table. `results/programmability_lines.txt` lists every line it counted as boilerplate. |
| `results/` | local | Data pulled back from CSSMPI: `runs.csv`, `hadoop.csv`, `phases.csv`, `sizes.csv`, `machine.txt`, `progress.txt`, `logs/` and `outputs/`. |

All scripts are Python with no third-party packages.

## Setup

`.local/cssmpi.env` in the repo root holds the connection details, as for Program 2 (`USER_NAME`, `USER_PWD`, `USER_HOME_DIR`, `CLASS_HOME_DIR`, `SSH_PORT`, `SSH_ADDRESS`). The UW VPN has to be on.

On CSSMPI, `~/prog3` mirrors the course directory (see `../README.md`), `~/hadoop-3.4.1` is installed with cssmpi12 as the master, and `etc/hadoop` holds the `mapred-site.xml.hadoop`/`.yarn` and `workers1`/`workers4` copies. The mpd setup from Program 2 (`~/.mpd.conf`, passwordless SSH, MPICH2 1.2.1p1 first on `PATH`) must work.

## Running

```sh
assignments/a3-invertedindex-hadoop-mpi/bench/run_cssmpi.py all    # about 60 minutes
scripts/build-writeup.sh a3-invertedindex-hadoop-mpi
```

`all` pushes and builds, starts the suite, waits, pulls the results, summarizes them and cleans up. If the suite does not finish, it stops before cleaning. By hand:

```sh
assignments/a3-invertedindex-hadoop-mpi/bench/run_cssmpi.py push     # copy sources, variant, reference and bench.py; build
assignments/a3-invertedindex-hadoop-mpi/bench/run_cssmpi.py start    # every phase in the background (or name phases)
assignments/a3-invertedindex-hadoop-mpi/bench/run_cssmpi.py status
assignments/a3-invertedindex-hadoop-mpi/bench/run_cssmpi.py pull
python3 assignments/a3-invertedindex-hadoop-mpi/bench/summarize.py
assignments/a3-invertedindex-hadoop-mpi/bench/run_cssmpi.py clean
```

`push` overwrites `mapper.cpp`, `reducer.cpp` and `invertedindexes.cpp` in `~/prog3/cpp` with the versions in `../src` and rebuilds with `make mapper reducer` and `make invertedindexes`. Named targets matter: with the goal `all`, make's built-in `%: %.sh` rule rewrites the course script `all` from `all.sh`. Java builds with the course `compile.sh` and with `javac InvertedIndexing.java`, from the readable sources; the professor's own `.class` files are read-protected.

`clean` refuses to run while a benchmark is going. It closes any mpd ring, restores `~/mpd.hosts` if a backup is left, copies `mapred-site.xml.hadoop` over `mapred-site.xml` and `workers4` over `workers`, removes `~/prog3/bench`, and checks that the course files `all` and `part-00000` still match the class copies.

## Experiments

| Phase | What it measures | Runs |
| :--- | :--- | :--- |
| `mpi` | C++ MPI and mpiJava at 1 to 4 ranks, alternating in each round. 1 and 4 ranks are the handout's "1 node" and "4 nodes" columns. | 10 per pair |
| `phases` | Map and reduce time, file count and bytes read per rank, from the `x_phases` variant. | 3 per rank count |
| `local` | Hadoop Single (Local) mode with `workers1`: MapReduce (Java), Hadoop Streaming (C++), and the professor's streaming binaries. | 10 each |
| `yarn4` | YARN with `workers4` (cssmpi12-15), same three programs. | 5 each |
| `yarn1` | YARN with `workers1` (cssmpi12), Java and C++ only. | 5 each |

The repeat counts follow the time budget of the due date: one YARN round on 1 node takes over four minutes, so the YARN cells have 5 runs, not 10. The professor's streaming binaries are skipped on 1 node for the same reason.

Each table cell uses the time the program reports, as the handout does: MapReduce (Java) prints `Elapsed time` around `JobClient.runJob`, Hadoop Streaming uses the `Start time`/`End time` lines that `run.sh` prints around the job command, C++ MPI prints `elapsed time` in microseconds and mpiJava prints `Elapsed time` in milliseconds. `bench.py` also records the wall time of the whole command, which adds JVM and client startup.

### Hadoop Sessions

One Hadoop session serves every run of a phase, instead of one per run as `all-rfc.sh` does:

1. Check that no Hadoop daemon of this user runs on cssmpi12-15, and stop if one does.
2. Copy `mapred-site.xml.hadoop` (Single) or `.yarn` over `mapred-site.xml` and `workers1` or `workers4` over `workers`. Only these copies choose the mode; `hadoop jar` and `yarn jar` behave the same.
3. `rm-hadoop-tmp-files.sh` and `reformat.sh`, answering its "Re-format filesystem?" prompt with `Y`, then wait for every DataNode and NodeManager to register.
4. Upload `rfc` once, to the paths `run.sh` uses.
5. Per run: delete the output directory, run the job command from `run.sh` with its timing lines, read `part-00000` with `hdfs dfs -cat`, and compare it.
6. `stop-all.sh`, and put `mapred-site.xml.hadoop` and `workers4` back.

Each run checks its job ID: `job_local...` for Single mode and `job_<digits>_...` for YARN. A run in the wrong mode is recorded without a time. `hadoop.csv` holds the job's phases from the client log timestamps (submit to running, running to map 100%, map 100% to done) and its counters (map tasks, total map task time, CPU and GC time).

### mpd Ring

The ring has to sit on the same four machines as Hadoop. `CSSmpdboot` ignores `-n` and starts every host in `~/mpd.hosts`, so `bench.py` backs the file up to `bench/mpd.hosts.orig`, writes cssmpi13 to 15 into it, boots from the home directory with output to `bench/mpdboot.log` (never a pipe, and kept out of `results/` since it holds addresses), and checks with `mpirun -np 4 /bin/hostname` that the ring is cssmpi12-15. One rank runs on cssmpi12. `mpdallexit` and the restore of `~/mpd.hosts` run when the phase ends, even after an error.

mpiJava needs the settings from `mpi_setup.txt`, which are not in the login profile, so `bench.py` sets `CLASSPATH`, `LD_LIBRARY_PATH` and `PATH` for the mpiJava runs only. `rfc_invertedindexing.sh` calls `java_mpirun.sh` by name, so the code folder goes on `PATH` too.

## Notes

- The professor's C++ MPI binary is read-protected; `results/prof_mpi.txt` holds what `mpirun` printed when it was tried. His streaming `mapper` and `reducer` are readable and run from the class directory through `-files`, never copied.
- mpiJava's output starts each list with `null`, since `emits[j]` begins as a null `String`. The comparison drops that token.
- Results are committed, so `bench.py` replaces the login, home directory, class directory and `10.x` addresses in every log. The cluster start and stop output goes to `bench/admin.log`, which stays on CSSMPI.
- Hadoop logs are trimmed before they are saved: timestamped lines are kept only for job progress, task start and finish, the streaming job, warnings and errors, and the per-task counter blocks Single mode prints are dropped. The job's own counters stay. Timings and counters are parsed from the full text first.
- `results/mapper_loop.txt` is a one-off check run by hand after the suite with `run_cssmpi.py run`: `./mapper` once per RFC file in a shell loop, 3 times, with the environment variables Hadoop sets, plus the same loop with `/bin/true`. It shows how much of a Single mode streaming task is the mapper itself.
- CSSMPI is shared. `runs.csv` records the master's 1-minute load next to every run.
