# Program 3: Inverted Indexing with Hadoop Streaming and MPI

An inverted index over a document set: for each keyword, the files that contain it and how often. It is written twice in C++, once as a Hadoop Streaming mapper and reducer and once with MPI, and both are compared against the professor's Java MapReduce and mpiJava versions. The assignment text is in `CSS-534_Program-03.pdf`. Lab 3 runs the course's word count examples on the same Hadoop install.

## Files

| Path | What it is |
|---|---|
| `src/mapreduce/` | Hadoop Streaming version: `mapper.cpp` and `reducer.cpp` (started from the `*_template.cpp` files), the professor's `Makefile`, `run.sh` (HDFS paths changed to `/user/$USER`), `all*.sh`, and `test.sh`. |
| `src/mpi/` | MPI version: `invertedindexes.cpp` (started from `invertedindexes_template.cpp`), the professor's `Makefile`, `Timer.cpp`/`Timer.h`, and `mpi_setup.txt`. |
| `src/java/` | The professor's working Java versions, the reference for the C++ port: `mapreduce/InvertedIndexes.java` (Hadoop MapReduce, built with `compile.sh`) and `mpiJava/InvertedIndexing.java` (mpiJava), with their run scripts, keyword files, and `rfc-part-00000` reference output. The two copies of that output differ only in file order. |
| `lab/Hadoop-3.4.1-Installation.docx` | Handout. Install steps for Hadoop on cssmpi. Kept locally, not tracked in git. |
| `cluster/` | Four containers that act as a local Hadoop and MPI cluster. |
| `cluster/hadoop/` | The cssmpi Hadoop configuration translated to the local nodes, plus the professor's `reformat.sh` and `rm-hadoop-tmp-files.sh`. |
| `writeup.qmd` | The report. Build it with `scripts/build-writeup.sh a3-invertedindex-hadoop-mpi`. |

## Toolchain

The dev container matches cssmpi's versions of Java, Hadoop, and MPI:

- JDK 17 (Temurin, since Fedora 44 only packages OpenJDK 25), the default `java` and `javac` on cssmpi.
- Hadoop 3.4.1 at `/opt/hadoop-3.4.1`, with the install doc's `HADOOP_HOME`, `PATH`, and `HADOOP_CLASSPATH` already set. The professor's `compile.sh` scripts work unchanged.
- MPICH2 1.2.1p1 at `/usr/apps/mpich121-x86_64`, as in Program 2.

The compiler is not the same: the dev container has GCC 16 and cssmpi has GCC 11.5. Code that builds here can still fail there, so build on cssmpi before handing anything in.

`.devcontainer/install-java-hadoop.sh` installs JDK 17 and Hadoop for both the dev container and the cluster image.

VS Code's Java support gets Hadoop's jars and `src/java/lib/mpiJava.jar` from `java.project.referencedLibraries` in `.vscode/settings.json`. The mpiJava jar is not in git. Rebuild it from the classes on cssmpi:

```bash
mkdir -p /tmp/mpijava src/java/lib
../../.local/cssmpi-ssh.sh ssh 'tar -C /usr/apps/mpiJava-x86_64/lib/classes -cf - mpi' | tar -xf - -C /tmp/mpijava
jar cf src/java/lib/mpiJava.jar -C /tmp/mpijava mpi
```

It only serves the editor. mpiJava programs still run on cssmpi, which has the native library they need.

## Local Development Loop

Work in three steps, from fastest to closest to cssmpi.

### 1. Pipes

Hadoop Streaming feeds input lines to the mapper on stdin, sorts the mapper's output by key, and feeds that to the reducer on stdin. A shell pipeline does the same thing in under a second. Keywords travel as environment variables, as `-cmdenv` passes them:

```bash
cd src/mapreduce && make
./test.sh rfc/rfc1001.txt TCP UDP LAN PPP HDLC
```

`test.sh` is the professor's. It sets `key0` to `key4`, the names `run.sh` passes with `-cmdenv`, and `mapreduce_map_input_file`, which is how Hadoop Streaming tells the mapper which file it is reading. A pipe only feeds one file at a time this way; Hadoop sets the variable per input split.

### 2. Hadoop Local Mode

The dev container's Hadoop has no configuration of its own, so it runs in local (standalone) mode: one JVM, the local filesystem, no daemons. This is the "Single (Local)" column of the performance table:

```bash
hadoop jar $HADOOP_HOME/share/hadoop/tools/lib/hadoop-streaming-3.4.1.jar \
  -files ./mapper,./reducer -mapper ./mapper -reducer ./reducer \
  -cmdenv key0=TCP -input rfc -output /tmp/out
cat /tmp/out/part-00000
```

Delete the output directory before each run; Hadoop refuses to overwrite one.

### 3. Local Cluster

`cluster/` starts four containers (`node1` to `node4`) that stand in for cssmpi12 to cssmpi15. Each one has MPICH2, JDK 17, and Hadoop 3.4.1, and node1 is the NameNode and ResourceManager. The Hadoop configuration is the cssmpi one, with node names in place of host names, the same ports (58420 to 58434), and the same two Java 17 and DNS fixes. The repository is mounted at `/workspace` in every node.

```bash
cluster/cluster.sh up                 # build the images once, then start the nodes
cluster/cluster.sh ssh                # login shell on node1
cluster/cluster.sh down               # stop the nodes
```

`up` builds the Program 2 MPI image first and adds Java and Hadoop on top. The first build downloads Hadoop (974 MB). Later starts reuse the image.

The course scripts run on node1 the same way they run on cssmpi12. `cluster.sh exec` and `mpirun` start in the node's copy of your current directory. From `src/`:

```bash
cd src/mapreduce
../../cluster/cluster.sh exec node1 make
../../cluster/cluster.sh exec node1 ./all-rfc.sh workers

cd ../mpi
make
../../cluster/cluster.sh mpirun -np 4 ./invertedindexes rfc TCP UDP LAN PPP HDLC
```

To start HDFS and YARN by hand instead of through `all.sh`:

```bash
cluster/cluster.sh exec node1 bash -c 'cd $HADOOP_HOME && ./rm-hadoop-tmp-files.sh etc/hadoop/workers && ./reformat.sh'
cluster/cluster.sh exec node1 hdfs dfsadmin -report     # expect "Live datanodes (4)"
cluster/cluster.sh exec node1 stop-all.sh
```

`reformat.sh` asks "Re-format filesystem ... (Y or N)" because the cleanup script leaves `dfs/name/current` behind. Answer `Y`. In a script, pipe `yes Y |` into it, or it waits forever.

Two files pick how a run goes, and both are swapped by copying, as the professor does in `~css534/hadoop-3.4.1/etc/hadoop`:

| Copy over `etc/hadoop/...` | From | Effect |
|---|---|---|
| `mapred-site.xml` | `mapred-site.xml.hadoop` | Single (local) mode: one JVM on the master, job IDs `job_local...`. This is the default. |
| `mapred-site.xml` | `mapred-site.xml.yarn` | YARN mode: tasks run in NodeManager containers, job IDs `job_<timestamp>_...`. |
| `workers` | `workers1` or `workers4` | Which hosts run a DataNode and NodeManager. |

The course scripts switch between `hadoop jar` and `yarn jar` by commenting one out, but the command makes no difference: `mapred-site.xml` alone decides, so check the job ID in the output after each run. The `.yarn` file also sets `HADOOP_MAPRED_HOME` and a MapReduce classpath under `share/hadoop`; without them the YARN ApplicationMaster fails with `NoClassDefFoundError`. On the local cluster only node1's copy matters (it submits the jobs); on cssmpi the home directory is shared.

`start-dfs.sh` and `start-yarn.sh` always read `etc/hadoop/workers`. The argument to `all.sh` only tells the cleanup script which hosts to clean. For a one-node run, copy `workers1` over `workers` first, and copy `workers4` back afterwards. cssmpi has the same two files.

Limits: the daemons run as root (your own user, under rootless podman), each node gets a four-CPU quota rather than pinned cores, and the laptop is not cssmpi. Use the cluster for correctness and for rehearsing the scripts. Take every timing in the report on cssmpi.

## Data

The RFC set (169 files, 12 MB) comes from `~css534/prog3/java/mapreduce/invertedindexes/rfc`. The handout says not to copy it into your cssmpi home, so on cssmpi `~/prog3` links to the course copy instead. Locally, one copy lives in `rfc/` at the assignment root, and each code folder (`src/mapreduce`, `src/mpi`, `src/java/mapreduce`, `src/java/mpiJava`) has an `rfc` link to it, the same layout as the course directory. The scripts expect `./rfc`. Hadoop's `run.sh` copies it into HDFS, and the MPI versions read it straight from disk on every node. The data and the links are gitignored. To set it up:

```bash
cd assignments/a3-invertedindex-hadoop-mpi
mkdir -p rfc
../../.local/cssmpi-ssh.sh ssh 'tar -C ~css534/prog3/java/mapreduce/invertedindexes/rfc -cf - .' | tar -xf - -C rfc
for d in src/mapreduce src/mpi src/java/mapreduce src/java/mpiJava; do
  ln -sfn "$(realpath --relative-to=$d rfc)" $d/rfc
done
```

Never copy the blood set off cssmpi; it is licensed for research use in this class only.

## Running on cssmpi

The Hadoop install lives in `~/hadoop-3.4.1`, with cssmpi12 as the master and cssmpi12 to 15 as workers. `~/prog3`, `~/lab3a`, and `~/lab3b` mirror the course directories:

- The scripts there write to `/user/$USER` in place of `/user/css534`.
- The datasets are links to the course copy.
- The professor's locked files are not there.

```bash
cd ~/lab3b && make && ./all.sh workers      # Lab 3b: C++ word count
cd ~/lab3a && ./compile.sh && ./all.sh workers
cd ~/prog3/cpp/mapreduce/invertedindexes && make && ./all-rfc.sh workers
```

The `mapred-site.xml.hadoop`/`.yarn` and `workers1`/`workers4` swaps above work the same way in `~/hadoop-3.4.1/etc/hadoop`.

The MPI version runs on the mpd ring as in Program 2: `CSSmpdboot -n 4 -v`, then `mpirun -np 4 ./invertedindexes rfc TCP UDP LAN PPP HDLC`, then `mpdallexit`.
