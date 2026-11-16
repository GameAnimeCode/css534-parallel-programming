#!/usr/bin/env python3
"""Benchmark runner for program 3. Runs on cssmpi from inside ~/prog3 (Python 3.9+)
in a login shell, so mpic++ and mpirun are the course's MPICH2 1.2.1p1 and
hadoop is ~/hadoop-3.4.1.

Usage: python3 bench/bench.py <phase> [<phase> ...]
  setup     record machine info and executable sizes
  build     the course Makefiles, compile.sh and javac, plus the timed MPI variant
  smoke     one MPI run of each program and one Single (Local) Hadoop session
  mpi       C++ MPI and mpiJava at 1 to 4 ranks on cssmpi12-15, alternating
  phases    map and reduce time per rank of the C++ MPI program
  local     Hadoop Single (Local) mode, workers1
  yarn4     Hadoop on YARN, workers4 (cssmpi12-15)
  yarn1     Hadoop on YARN, workers1 (cssmpi12)
  all       every phase above except smoke, in order

Every run's output is compared with the professor's rfc-part-00000. A run whose
log already holds a time is skipped, so a phase can be restarted. ~/mpd.hosts,
mapred-site.xml and workers are put back when the runner exits, even on error.
"""
import csv
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
HOME = Path.home()
USER = os.environ.get("USER", "")
BENCH = ROOT / "bench"
RES = BENCH / "results"
LOGS = RES / "logs"
OUTS = RES / "outputs"
ADMIN_LOG = BENCH / "admin.log"  # cluster start and stop output, kept out of results
PROF_DIR = os.environ.get("PROF_DIR", "")
REFERENCE = BENCH / "rfc-part-00000"
KEYWORDS = ["TCP", "UDP", "LAN", "PPP", "HDLC"]

CPP_MR = ROOT / "cpp" / "mapreduce" / "invertedindexes"
JAVA_MR = ROOT / "java" / "mapreduce" / "invertedindexes"
CPP_MPI = ROOT / "cpp" / "mpi"
JAVA_MPI = ROOT / "java" / "mpiJava"
HADOOP = HOME / "hadoop-3.4.1"
CONF = HADOOP / "etc" / "hadoop"
STREAMING = HADOOP / "share" / "hadoop" / "tools" / "lib" / "hadoop-streaming-3.4.1.jar"
MPIJAVA = Path("/usr/apps/mpiJava-x86_64")

RING = ["cssmpi13.uwb.edu", "cssmpi14.uwb.edu", "cssmpi15.uwb.edu"]  # cssmpi12 is the master
NODES = ["cssmpi12", "cssmpi13", "cssmpi14", "cssmpi15"]
# Repeats per Hadoop session. YARN runs take minutes each, so the time budget
# sets their count; Single (Local) and MPI runs are cheap.
REPS = {"local": 10, "yarn4": 5, "yarn1": 5}
MPI_REPS, PHASE_REPS = 10, 3
TIMEOUT = 900

RUN_FIELDS = ["experiment", "program", "nodes", "rep", "time_s", "wall_s", "match", "load1", "timestamp"]
HADOOP_FIELDS = ["experiment", "program", "nodes", "rep", "mode", "start_to_run", "run_to_map100",
                 "map100_to_done", "maps", "map_ms", "reduce_ms", "map_vcore_ms", "cpu_ms", "gc_ms"]
PHASE_FIELDS = ["ranks", "rep", "rank", "map", "reduce", "files", "bytes"]

PHASES_LINE = re.compile(r"PHASES rank=(\d+) map=(\S+) reduce=(\S+) files=(\d+) bytes=(\d+)\n?")
CPP_ELAPSED = re.compile(r"elapsed time\s*=\s*(\d+)")
JAVA_ELAPSED = re.compile(r"Elapsed time\s*=\s*(\d+)")
START_END = re.compile(r"Start time = \n(\d+\.\d+)\n(?:.*\n)*?End time = \n(\d+\.\d+)")
STAMP = r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3})"
JOB_ID = re.compile(r"Running job: (job_\S+)")
IP = re.compile(r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")


def progress(message):
    line = time.strftime("%H:%M:%S") + " " + message
    print(line, flush=True)
    with (RES / "progress.txt").open("a") as f:
        f.write(line + "\n")


def append_row(path, fields, row):
    new = not path.exists()
    with path.open("a", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        if new:
            writer.writerow(fields)
        writer.writerow(row)


def scrub(text):
    """Logs are committed, so the login, home and class paths and addresses go."""
    for value, name in ((str(HOME), "~"), (PROF_DIR, "PROF_DIR"), (USER, "USER")):
        if value:
            text = text.replace(value, name)
    return IP.sub("<ip>", text)


def sh(cmd, cwd=ROOT, env=None, stdin_text=None, timeout=TIMEOUT):
    """Run a shell command, returning (exit code, combined output)."""
    proc = subprocess.run(["bash", "-c", cmd], cwd=cwd, env=env, input=stdin_text if stdin_text else None,
                          stdin=None if stdin_text else subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, timeout=timeout)
    return proc.returncode, proc.stdout


def admin(cmd, stdin_text=None):
    code, out = sh(cmd, stdin_text=stdin_text)
    with ADMIN_LOG.open("a") as f:
        f.write(f"$ {cmd}\n{out}\n")
    return code, out


# Log lines with a timestamp are kept only when they match this; the rest (per-task
# INFO lines, about 600KB per Single mode job) are dropped before the log is saved.
# Parsing happens on the full text first.
KEEP = re.compile(r"mapreduce\.Job|LocalJobRunner: (Starting|Finishing) task|streaming\.StreamJob| WARN | ERROR ")


def trim(text):
    """Also drop the counter blocks Single mode prints per task; keep the job's own,
    which follow "completed successfully"."""
    out, done = [], False
    for ln in text.splitlines():
        if re.match(STAMP, ln):
            done = done or "completed successfully" in ln
            if KEEP.search(ln):
                out.append(ln)
        elif done or not ln.startswith("\t"):
            out.append(ln)
    return "\n".join(out) + "\n"


def triples(text):
    """(keyword, file, count) entries from output lines "keyword<TAB>file count file count ...".
    mpiJava's lists start with "null" (an uninitialized String), so that token is dropped."""
    out = []
    for line in text.splitlines():
        if "\t" not in line:
            continue
        key, rest = line.split("\t", 1)
        tokens = [t for t in rest.replace("null", " ").split()]
        out += [(key, f, c) for f, c in zip(tokens[0::2], tokens[1::2])]
    return sorted(out)


def matches(text):
    return triples(text) == triples(REFERENCE.read_text())


def save_output(name, text):
    """Keep the first output of each program for the report."""
    path = OUTS / name
    if not path.exists():
        path.write_text(scrub(text))


# ---------------------------------------------------------------- setup, build

def phase_setup():
    cpu = subprocess.run(["lscpu"], capture_output=True, text=True).stdout
    keep = ("Model name", "CPU(s):", "Thread(s) per core", "Core(s) per socket", "Socket(s)")
    lines = [f"date: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}"]
    lines += [ln for ln in cpu.splitlines() if ln.startswith(keep)]
    lines.append(f"kernel: {os.uname().release}")
    for label, cmd in (("compiler", "g++ --version | head -1"), ("java", "java -version 2>&1 | head -1"),
                       ("hadoop", "hadoop version | head -1"),
                       ("mpi", "mpich2version | grep -E 'Version|Device'")):
        lines += [f"{label}: {ln.strip()}" for ln in sh(cmd)[1].splitlines()]
    (RES / "machine.txt").write_text(scrub("\n".join(lines) + "\n"))
    progress("setup done")


def sizes():
    """Executable and bytecode sizes for the programmability table."""
    rows = []
    for program, folder, names in (("mapreduce_java", JAVA_MR, ["InvertedIndexes.class", "InvertedIndexes$Map.class",
                                                                  "InvertedIndexes$Reduce.class", "invertedindexes.jar"]),
                                   ("streaming_cpp", CPP_MR, ["mapper", "reducer"]),
                                   ("mpijava", JAVA_MPI, ["InvertedIndexing.class"]),
                                   ("mpi_cpp", CPP_MPI, ["invertedindexes"])):
        for name in names:
            rows.append([program, "mine", name, (folder / name).stat().st_size])
    if PROF_DIR:
        prof = Path(PROF_DIR)
        for program, rel in (("mapreduce_java", "java/mapreduce/invertedindexes/InvertedIndexes.class"),
                             ("mapreduce_java", "java/mapreduce/invertedindexes/InvertedIndexes$Map.class"),
                             ("mapreduce_java", "java/mapreduce/invertedindexes/InvertedIndexes$Reduce.class"),
                             ("mapreduce_java", "java/mapreduce/invertedindexes/invertedindexes.jar"),
                             ("streaming_cpp", "cpp/mapreduce/invertedindexes/mapper"),
                             ("streaming_cpp", "cpp/mapreduce/invertedindexes/reducer"),
                             ("mpijava", "java/mpiJava/InvertedIndexing.class"),
                             ("mpi_cpp", "cpp/mpi/invertedindexes")):
            try:
                rows.append([program, "professor", Path(rel).name, (prof / rel).stat().st_size])
            except OSError:
                pass
    with (RES / "sizes.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["program", "owner", "file", "bytes"])
        w.writerows(rows)


def phase_build():
    steps = [("make mapper reducer", CPP_MR), ("make invertedindexes", CPP_MPI), ("./compile.sh", JAVA_MR),
             (f"CLASSPATH={MPIJAVA}/lib/classes:. javac InvertedIndexing.java", JAVA_MPI)]
    variant = BENCH / "variants" / "x_phases"
    out = BENCH / "build" / "x_phases"
    out.mkdir(parents=True, exist_ok=True)
    # Same command as the course Makefile, with Timer files from cpp/mpi.
    steps.append((f"mpic++ -I{CPP_MPI} -o {out}/invertedindexes {variant}/invertedindexes.cpp {CPP_MPI}/Timer.cpp",
                  ROOT))
    for cmd, cwd in steps:
        code, text = sh(cmd, cwd=cwd)
        if code != 0:
            progress(f"build failed: {cmd}\n{scrub(text)}")
            sys.exit(1)
    sizes()
    progress("build done")


# ---------------------------------------------------------------- MPI

def mpi_env():
    """The mpiJava settings from mpi_setup.txt, for the mpiJava runs only."""
    env = dict(os.environ)
    env["CLASSPATH"] = f"{MPIJAVA}/lib/classes:."
    env["LD_LIBRARY_PATH"] = env.get("LD_LIBRARY_PATH", "") + f":{MPIJAVA}/lib"
    # rfc_invertedindexing.sh calls java_mpirun.sh by name; the link sits in the code folder.
    env["PATH"] = f"{JAVA_MPI}:{MPIJAVA}/src/scripts:" + env["PATH"]
    return env


def ring_up():
    """Boot an mpd ring on cssmpi12-15. ~/mpd.hosts is swapped and put back by ring_down()."""
    hosts = HOME / "mpd.hosts"
    backup = BENCH / "mpd.hosts.orig"
    if not backup.exists():
        shutil.copy2(hosts, backup)
    hosts.write_text("\n".join(RING) + "\n")
    sh("mpdallexit")
    # CSSmpdboot leaves mpd on its stdout, so it writes to a file, never a pipe.
    # Its output holds cluster addresses, so it stays out of results/.
    with (BENCH / "mpdboot.log").open("w") as out:
        subprocess.run(["CSSmpdboot", "-n", "4", "-v"], stdout=out, stderr=subprocess.STDOUT,
                       stdin=subprocess.DEVNULL, cwd=HOME, timeout=120)
    for attempt in range(10):
        names = sorted(h.split(".")[0] for h in sh("mpirun -np 4 /bin/hostname", timeout=60)[1].split())
        if names == NODES:
            break
        time.sleep(3)
    else:
        raise RuntimeError(f"ring hosts are {names}, wanted {NODES}")
    one = sh("mpirun -np 1 /bin/hostname", timeout=60)[1].split()
    progress(f"ring up on {' '.join(names)}; 1 rank runs on {one[0].split('.')[0]}")


def ring_down():
    sh("mpdallexit")
    backup = BENCH / "mpd.hosts.orig"
    if backup.exists():
        shutil.copy2(backup, HOME / "mpd.hosts")
        backup.unlink()


def mpi_run(experiment, program, ranks, rep):
    log = LOGS / f"{experiment}_{program}_n{ranks}_r{rep}.txt"
    pattern = JAVA_ELAPSED if program == "mpijava" else CPP_ELAPSED
    if log.exists() and pattern.search(log.read_text()):
        return
    if program == "mpijava":
        cmd, cwd, env = f"./rfc_invertedindexing.sh {ranks}", JAVA_MPI, mpi_env()
    else:
        binary = "./invertedindexes" if program == "mpi_cpp" else str(BENCH / "build" / "x_phases" / "invertedindexes")
        cmd, cwd, env = f"mpirun -np {ranks} {binary} rfc {' '.join(KEYWORDS)}", CPP_MPI, None
    stamp, load = int(time.time()), os.getloadavg()[0]
    begin = time.monotonic()
    code, text = sh(cmd, cwd=cwd, env=env, timeout=300)
    wall = time.monotonic() - begin
    text = scrub(text)
    log.write_text(scrub(f"$ {cmd}\n{text}"))
    for m in PHASES_LINE.finditer(text):
        append_row(RES / "phases.csv", PHASE_FIELDS, [ranks, rep, *m.groups()])
    clean = PHASES_LINE.sub("", text)
    found = pattern.search(clean)
    value = int(found.group(1)) / (1000 if program == "mpijava" else 1e6) if found else ""
    match = "yes" if matches(clean) else "no"
    if experiment == "mpi":
        save_output(f"{program}.txt", clean)
    append_row(RES / "runs.csv", RUN_FIELDS, [experiment, program, ranks, rep, value, f"{wall:.3f}", match,
                                              load, stamp])
    progress(f"{experiment} {program} n={ranks} r={rep} time={value} wall={wall:.2f} match={match}")


def prof_mpi_attempt():
    """The professor's C++ MPI binary is read-protected; record what happens."""
    if not PROF_DIR or (RES / "prof_mpi.txt").exists():
        return
    code, text = sh(f"mpirun -np 1 {PROF_DIR}/cpp/mpi/invertedindexes rfc {' '.join(KEYWORDS)}", cwd=CPP_MPI,
                    timeout=60)
    (RES / "prof_mpi.txt").write_text(f"exit {code}\n" + scrub(text)[:600])
    progress(f"professor's MPI binary: exit {code}")


def phase_mpi():
    prof_mpi_attempt()
    for rep in range(1, MPI_REPS + 1):
        for n in (1, 2, 3, 4):
            for program in ("mpi_cpp", "mpijava"):
                mpi_run("mpi", program, n, rep)


def phase_phases():
    for rep in range(1, PHASE_REPS + 1):
        for n in (1, 2, 3, 4):
            mpi_run("phases", "x_phases", n, rep)


# ---------------------------------------------------------------- Hadoop

def daemons():
    """Hosts among cssmpi12-15 that run any of this user's Hadoop daemons."""
    busy = []
    for host in NODES:
        code, out = sh(f"ssh -o BatchMode=yes {host} \"pgrep -u $USER -f '[D]proc_'\"", timeout=60)
        if out.strip():
            busy.append(host)
    return busy


def wait_for(cmd, pattern, want, what):
    for attempt in range(40):
        out = sh(cmd, timeout=120)[1]
        found = re.search(pattern, out)
        if found and int(found.group(1)) >= want:
            return
        time.sleep(3)
    raise RuntimeError(f"{what}: wanted {want}")


def cluster_up(mode, workers):
    busy = daemons()
    if busy:
        raise RuntimeError(f"Hadoop daemons already running on {busy}; not starting")
    shutil.copy2(CONF / f"mapred-site.xml.{'yarn' if mode == 'yarn' else 'hadoop'}", CONF / "mapred-site.xml")
    shutil.copy2(CONF / workers, CONF / "workers")
    n = len((CONF / "workers").read_text().split())
    progress(f"starting Hadoop: mode={mode} workers={workers} ({n} nodes)")
    admin(f"{HADOOP}/rm-hadoop-tmp-files.sh {CONF}/workers")
    # reformat.sh asks "Re-format filesystem? (Y or N)"; answer Y.
    admin(f"{HADOOP}/reformat.sh", stdin_text="Y\n" * 20)
    wait_for("hdfs dfsadmin -report", r"Live datanodes \((\d+)\)", n, "live datanodes")
    wait_for("yarn node -list", r"Total Nodes:(\d+)", n, "YARN nodes")
    admin("hdfs dfsadmin -safemode wait")
    # The same uploads run.sh does, once per session.
    admin(f"cd {CPP_MR} && hdfs dfs -mkdir -p /user/$USER/input && hdfs dfs -copyFromLocal ./rfc/*.txt /user/$USER/input")
    admin(f"cd {JAVA_MR} && hdfs dfs -mkdir -p /user/$USER/rfc && hdfs dfs -copyFromLocal ./rfc/* /user/$USER/rfc")
    progress("Hadoop up")


def cluster_down():
    admin("stop-all.sh")
    shutil.copy2(CONF / "mapred-site.xml.hadoop", CONF / "mapred-site.xml")
    shutil.copy2(CONF / "workers4", CONF / "workers")


def stamp_seconds(text, pattern):
    found = re.search(STAMP + r" INFO mapreduce\.Job: ?" + pattern, text)
    if not found:
        return None
    t = time.strptime(found.group(1)[:19], "%Y-%m-%d %H:%M:%S")
    return time.mktime(t) + int(found.group(1)[20:]) / 1000


def counter(text, name):
    found = re.search(re.escape(name) + r"=(\d+)", text)
    return found.group(1) if found else ""


def hadoop_run(experiment, program, nodes, rep, mode):
    log = LOGS / f"{experiment}_{program}_r{rep}.txt"
    if log.exists() and "time_ok" in log.read_text():
        return
    keys = " ".join(f"-cmdenv key{i}={k}" for i, k in enumerate(KEYWORDS))
    if program == "mapreduce_java":
        cwd, out_dir = JAVA_MR, "output"
        job = f"hadoop jar invertedindexes.jar InvertedIndexes rfc output {' '.join(KEYWORDS)}"
    else:
        cwd, out_dir = CPP_MR, "/user/$USER/outputs"
        files = "./mapper,./reducer" if program == "streaming_cpp" else f"{PROF_DIR}/cpp/mapreduce/invertedindexes/mapper,{PROF_DIR}/cpp/mapreduce/invertedindexes/reducer"
        job = (f"hadoop jar {STREAMING} -files {files} -mapper ./mapper -reducer ./reducer {keys} "
               f"-input /user/$USER/input/ -output /user/$USER/outputs")
    sh(f"hdfs dfs -rm -r -f -skipTrash {out_dir}", cwd=cwd)
    # run.sh's own timing lines around the job command.
    cmd = f'echo "Start time = "; date +%s.%N; {job}; echo "End time = "; date +%s.%N'
    stamp, load = int(time.time()), os.getloadavg()[0]
    begin = time.monotonic()
    code, text = sh(cmd, cwd=cwd)
    wall = time.monotonic() - begin
    output = sh(f"hdfs dfs -cat {out_dir}/part-00000", cwd=cwd)[1]
    text = scrub(text)
    if program == "mapreduce_java":
        found = JAVA_ELAPSED.search(text)
        value = int(found.group(1)) / 1000 if found else ""
    else:
        found = START_END.search(text)
        value = round(float(found.group(2)) - float(found.group(1)), 3) if found else ""
    job_id = JOB_ID.search(text)
    got_mode = "" if not job_id else ("local" if job_id.group(1).startswith("job_local") else "yarn")
    match = "yes" if matches(output) else "no"
    if got_mode != mode:
        match = f"{match}, mode {got_mode or 'unknown'}"
        value = ""
    save_output(f"{program}_{experiment}.txt", output)
    log.write_text(scrub(f"$ {job}\n{trim(text)}\n$ hdfs dfs -cat {out_dir}/part-00000\n{output}")
                   + ("\ntime_ok\n" if value != "" else ""))
    append_row(RES / "runs.csv", RUN_FIELDS, [experiment, program, nodes, rep, value, f"{wall:.3f}", match, load,
                                              stamp])
    first = re.search(STAMP, text)
    t0 = None
    if first:
        t0 = time.mktime(time.strptime(first.group(1)[:19], "%Y-%m-%d %H:%M:%S")) + int(first.group(1)[20:]) / 1000
    run_at = stamp_seconds(text, r"Running job")
    map_at = stamp_seconds(text, r" map 100%")
    done_at = stamp_seconds(text, r"Job \S+ completed successfully")
    diff = lambda a, b: f"{b - a:.3f}" if a is not None and b is not None else ""
    append_row(RES / "hadoop.csv", HADOOP_FIELDS, [
        experiment, program, nodes, rep, got_mode, diff(t0, run_at), diff(run_at, map_at), diff(map_at, done_at),
        counter(text, "Launched map tasks"), counter(text, "Total time spent by all map tasks (ms)"),
        counter(text, "Total time spent by all reduce tasks (ms)"),
        counter(text, "Total vcore-milliseconds taken by all map tasks"), counter(text, "CPU time spent (ms)"),
        counter(text, "GC time elapsed (ms)")])
    progress(f"{experiment} {program} r={rep} time={value} wall={wall:.1f} job={job_id.group(1) if job_id else '?'} "
             f"match={match}")


def hadoop_session(experiment, mode, workers, nodes, reps, programs):
    todo = [(p, r) for r in range(1, reps + 1) for p in programs
            if not ((LOGS / f"{experiment}_{p}_r{r}.txt").exists()
                    and "time_ok" in (LOGS / f"{experiment}_{p}_r{r}.txt").read_text())]
    if not todo:
        return
    cluster_up(mode, workers)
    try:
        for program, rep in todo:
            hadoop_run(experiment, program, nodes, rep, mode)
    finally:
        cluster_down()


def with_prof(programs):
    return programs + ["prof_streaming"] if PROF_DIR else programs


def phase_local():
    hadoop_session("local", "local", "workers1", 1, REPS["local"],
                   with_prof(["mapreduce_java", "streaming_cpp"]))


def phase_yarn4():
    hadoop_session("yarn4", "yarn", "workers4", 4, REPS["yarn4"],
                   with_prof(["mapreduce_java", "streaming_cpp"]))


def phase_yarn1():
    hadoop_session("yarn1", "yarn", "workers1", 1, REPS["yarn1"], ["mapreduce_java", "streaming_cpp"])


def phase_smoke():
    ring_up()
    try:
        for program in ("mpi_cpp", "mpijava"):
            mpi_run("smoke", program, 4, 1)
    finally:
        ring_down()
    hadoop_session("smoke", "local", "workers1", 1, 1, with_prof(["mapreduce_java", "streaming_cpp"]))


PHASES = {name[len("phase_"):]: fn for name, fn in globals().items() if name.startswith("phase_")}
ALL = ["setup", "build", "mpi", "phases", "local", "yarn4", "yarn1"]
RING_PHASES = ("mpi", "phases")


def main(argv):
    if ROOT.name != "prog3":
        sys.exit("run from ~/prog3")
    if not argv or any(p not in PHASES and p != "all" for p in argv):
        sys.exit(__doc__)
    LOGS.mkdir(parents=True, exist_ok=True)
    OUTS.mkdir(parents=True, exist_ok=True)
    lock = RES / ".lock"
    try:
        lock.mkdir()
    except FileExistsError:
        sys.exit("another bench.py is running")
    ring = False
    try:
        phases = [q for p in argv for q in (ALL if p == "all" else [p])]
        for p in phases:
            if p in RING_PHASES and not ring:
                ring = True  # set first, so a failed boot still restores mpd.hosts
                ring_up()
            if p not in RING_PHASES and ring:
                ring_down()
                ring = False
            progress(f"phase {p} start")
            PHASES[p]()
        progress("finished: " + " ".join(phases))
    except Exception as e:
        progress(f"error: {scrub(str(e))}")
        raise
    finally:
        if ring:
            ring_down()
        shutil.rmtree(lock, ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv[1:])
