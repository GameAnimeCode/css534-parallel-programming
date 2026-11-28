# Program 4: Shortest-Path Search with Spark and Pregel+

A BFS-style shortest-path search over a weighted graph, written twice: once as a chain of Spark RDD transformations in Java, and once as a vertex program on Pregel+ (C++, MPI, HDFS). The assignment text is in `CSS-534_Program-04.pdf` and the professor's hints for the three Spark `WORK` blocks are in `Prog4_Hints.docx`. Lab 4 runs pySpark and a small Spark Java program in local and cluster mode.

## Files

| Path | What it is |
|---|---|
| `src/spark/` | Spark version: `ShortestPath.java` (started from `ShortestPath_template.java`), `Data.java`, the graph generator `GraphGen.java`/`GraphMap.java` (the handout calls the second one `Map`), and the professor's `sp_compile.sh`, `sp_run.sh`, `compile.sh`, `run.sh`. `sp_run.sh` uses master port 58420 (see Ports below). |
| `src/pregel/` | The course's Pregel+ tree: `system/`, the four sample apps (`bfs`, `pagerank`, `sssp`, `trianglecount`), and the shared `Makefile`, `run.sh`, `all.sh` that each app links to. Program 4 changes only `sssp/pregel_app_sssp.h`'s `toVertex()`. |
| `lab/` | Lab 4: the Spark samples from `~css534/programming/Spark` with their data and `compile.sh`/`run.sh`. `MyClass.java` is not here; write it from slide 10 of `12.DataParallel1.ppt`. |
| `docs/` | Handouts, kept locally and not in git: the Spark 4.0.0 install doc, the Pregel+ installation and code summaries, the Pregel lecture, and the Hadoop install doc. |
| `cluster/` | Four containers that act as a local Spark, HDFS, and MPI cluster. |
| `writeup.qmd` | The report. Build it with `scripts/build-writeup.sh a4-shortestpath-spark-pregel`. |

Not copied from cssmpi, because the course marks them as answer keys: `ShortestPath.java`/`.class`/`.jar`, `MyClass.*`, `JavaWordCountFlatMap2.*`, and `pregel+/sssp_weight`.

## Changes from the course copies

All of these remove a hard-coded host, port, or NetID. None touches the code the assignment asks for.

- `src/pregel/run.sh` uses `/user/$USER` in HDFS in place of `/user/css534`, as Program 3's `run.sh` does.
- Each `run.cpp` builds the same `/user/$USER/input` and `/output` paths from `getenv("USER")`, so the NetID the handout asks for never lands in git.
- `system/utils/ydhdfs1.h` and `ydhdfs2.h` connect to the NameNode `"default"`. libhdfs then reads `fs.defaultFS` from `core-site.xml` on the Hadoop classpath, so the same code reaches `cssmpi12.uwb.edu:58420` on cssmpi and `node1:58420` locally. The `.org` files are the upstream originals.
- `src/spark/sp_run.sh` submits to port 58420 in place of 58000.

## Toolchain

The dev container adds Spark 4.0.0 (`spark-4.0.0-bin-hadoop3`, the build the course copies to cssmpi) at `/opt/spark-4.0.0-bin-hadoop3`, with `SPARK_HOME` set and `bin/` on `PATH` as the install doc does. `.devcontainer/install-spark.sh` installs it for both the dev container and the cluster image. Rebuild the dev container to get it.

The `jars` link in `src/spark` and `lab` points at `/opt/spark-4.0.0-bin-hadoop3/jars`, the same role the course's link to `~css534/spark-4.0.0-bin-hadoop3/jars` plays. `google-collections-1.0.jar` is not in git; only the PageRank samples need it:

```bash
../../.local/cssmpi-ssh.sh scp :Spark/google-collections-1.0.jar lab/
cp lab/google-collections-1.0.jar src/spark/
```

The dev container's `LD_LIBRARY_PATH` includes `$JAVA_HOME/lib/server` and `$HADOOP_HOME/lib/native`, the Pregel+ install doc's line. Without it the Pregel+ link fails, because `libhdfs.so` needs `libjvm.so`.

## Data

`graph.txt` is the 3000-vertex graph from `~css534/programming/Spark/graph.txt` (21 MB). The sample outputs in the handout come from this file. It lives in `data/` and `src/spark/graph.txt` links to it; both are gitignored. To set it up:

```bash
cd assignments/a4-shortestpath-spark-pregel
mkdir -p data
../../.local/cssmpi-ssh.sh ssh 'cat ~css534/programming/Spark/graph.txt' > data/graph.txt
ln -sfn ../../data/graph.txt src/spark/graph.txt
```

Pregel+'s `run.sh` copies every `input/*.txt` into HDFS, so for Program 4 put `graph.txt` in `src/pregel/sssp/input/` in place of `toy.txt`. The sssp source vertex is fixed at 2 in `run.cpp`.

## Local Development Loop

### 1. Spark Local Mode

After a dev container rebuild, Spark runs in one JVM with no daemons:

```bash
cd src/spark
./sp_compile.sh
spark-submit --class ShortestPath --master local ShortestPath.jar graph.txt 0 1500
```

The lab's `run.sh` does the same with `--master local`. `pyspark` starts the shell for the lab's first part.

### 2. Local Cluster

`cluster/` starts four containers (`node1` to `node4`) that stand in for cssmpi12 to cssmpi15. They are the Program 3 nodes (MPICH2, JDK 17, Hadoop 3.4.1 with the cssmpi configuration) plus Spark 4.0.0 in standalone mode. node1 is the HDFS NameNode and the Spark master. The repository is mounted at `/workspace` in every node.

```bash
cluster/cluster.sh up                 # build the images once, then start the nodes
cluster/cluster.sh ssh                # login shell on node1
cluster/cluster.sh down               # stop the nodes
```

`up` builds the Program 2 and Program 3 images first and adds Spark on top. The first build downloads Spark (540 MB).

**Spark.** Start the master and workers as in step 8 of the install doc, submit, and stop:

```bash
cd src/spark
../../cluster/cluster.sh exec node1 bash -c '$SPARK_HOME/sbin/start-master.sh && $SPARK_HOME/sbin/start-workers.sh'
../../cluster/cluster.sh exec node1 ./sp_compile.sh
../../cluster/cluster.sh exec node1 ./sp_run.sh node1 4
../../cluster/cluster.sh exec node1 bash -c '$SPARK_HOME/sbin/stop-all.sh'
```

Spark and Hadoop share ports, so if `all.sh` was interrupted and HDFS is still up, run `stop-all.sh` on node1 first. Spark reads `./graph.txt` from each worker's local disk, which works because every node mounts the same `/workspace`, as every cssmpi host mounts the same home. `--total-executor-cores` decides how many workers get an executor: with 4 workers and 4 cores, each gets one. To run on fewer nodes, edit `$SPARK_HOME/conf/workers` on node1 before starting the workers.

**Pregel+.** Build and run on node1, from the app folder:

```bash
cd src/pregel/sssp
../../../cluster/cluster.sh exec node1 make
../../../cluster/cluster.sh exec node1 ./all.sh workers 4
```

`CSSmpdboot` and `mpdallexit` exist on the nodes only as stand-ins that do nothing: hydra needs no mpd ring and reads the node list from `HYDRA_HOST_FILE`. `reformat.sh` asks to re-format; answer `Y`. Do not pipe `yes Y |` into `all.sh`: hydra forwards stdin to rank 0 and aborts with `write error ... (Bad address)`. To script it, run the steps separately:

```bash
../../../cluster/cluster.sh exec node1 bash -c '$HADOOP_HOME/rm-hadoop-tmp-files.sh $HADOOP_HOME/etc/hadoop/workers; yes Y | $HADOOP_HOME/reformat.sh'
../../../cluster/cluster.sh exec node1 bash -c './run.sh 4 </dev/null'
../../../cluster/cluster.sh exec node1 stop-all.sh
```

`run.sh` prints the load, communication, computation, and dump times the handout's table asks for.

Limits are the same as Program 3's: everything runs as root, each node gets a four-CPU quota (Spark still sees every host CPU), and the laptop is not cssmpi. Take every timing in the report on cssmpi.

## Ports

The course allots 58420 to 58439 (and 28420 to 28439). Hadoop takes 58420 to 58434 (Program 3). Spark uses 58420 (master), 58421 (master web UI), 58422 (worker), and 58423 (worker web UI), the same as the cssmpi `spark-env.sh`. The two overlap, so only one of them can be up at a time: Pregel+'s `all.sh` stops Hadoop when it finishes, and Spark's `stop-all.sh` stops Spark. The local cluster uses the same ports.
