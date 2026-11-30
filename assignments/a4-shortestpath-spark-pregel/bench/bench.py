#!/usr/bin/env python3
"""Benchmark runner for program 4. Runs on cssmpi12 from inside ~/prog4
(Python 3.9+) in a login shell, so spark-submit is ~/spark-4.0.0-bin-hadoop3,
hadoop is ~/hadoop-3.4.1 and mpiexec is the course's MPICH2 1.2.1p1.

Usage: python3 bench/bench.py <phase> [<phase> ...]
  setup     record machine and tool versions
  build     sp_compile.sh for ShortestPath.jar, javac for each Spark variant,
            and make in ~/pregel+/sssp
  smoke     one Spark run (1 node, 2 cores) and one Pregel+ run (2 nodes)
  pregel    sssp on 1 to 6 computing nodes, PREGEL_REPS rounds
  spark     the handout's 12 cases plus the variants, SPARK_REPS rounds
  all       setup build pregel spark

Spark and Hadoop share ports 58420-58423, so only one of them is up at a time:
each Spark session and each Pregel+ run checks that the other is down, and
stops its own daemons in a finally block. A run whose log already holds a time
is skipped, so a phase can be restarted, and SPARK_REPS=5 adds a fifth round to
a finished suite. Spark's workers file and Hadoop's workers file are put back
when the runner exits, even on error.

BENCH_LOCAL=1 runs the Spark phase against a standalone master and worker
instances on this machine (no SSH, no workers file), for testing. It is capped
so it cannot take over a laptop: at most 2 workers of 2 cores (4 cores in
total), runs that ask for more cores are skipped, every Spark process runs
under nice -n 19, and the Pregel+ phase is refused.
"""
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path.cwd()
HOME = Path.home()
USER = os.environ.get("USER", "")
BENCH = ROOT / "bench"
RES = BENCH / "results"
LOGS = RES / "logs"
ADMIN_LOG = BENCH / "admin.log"  # cluster start and stop output, kept out of results
EVENTS = BENCH / "events"        # Spark event logs; parsed, then deleted
LOCAL = os.environ.get("BENCH_LOCAL") == "1"
PROF_HOME = os.environ.get("PROF_HOME", "")  # the class home, from run_cssmpi.py

# ---------------------------------------------------------------- settings

SPARK_HOME = Path(os.environ.get("SPARK_HOME", HOME / "spark-4.0.0-bin-hadoop3"))
SPARK_CONF = SPARK_HOME / "conf"
SBIN = SPARK_HOME / "sbin"
JARS = ROOT / "jars"
GRAPH = "graph.txt"
SOURCE, DEST, DISTANCE = "0", "1500", 41
HOSTS = ["localhost"] * 6 if LOCAL else [f"cssmpi{i}.uwb.edu" for i in range(12, 18)]
MASTER = "localhost" if LOCAL else "cssmpi12.uwb.edu"
PORT, UI_PORT = 58420, 58421
# Rounds of the whole Spark matrix. One round is about 55 minutes (README).
SPARK_REPS = int(os.environ.get("SPARK_REPS", "4"))
SPARK_TIMEOUT = 1500
# Node counts to run, for a partial run or a local test.
SPARK_NODES = [int(x) for x in os.environ.get("SPARK_NODES", "1,2,3,4,5,6").split(",")]
# The local test's limits (see the docstring).
LOCAL_MAX_NODES, LOCAL_MAX_CORES = 2, 4
NICE = "nice -n 19 " if LOCAL else ""
if LOCAL:
    SPARK_NODES = [n for n in SPARK_NODES if n <= LOCAL_MAX_NODES]

HADOOP = Path(os.environ.get("HADOOP_HOME", HOME / "hadoop-3.4.1"))
HCONF = HADOOP / "etc" / "hadoop"
PREGEL_DIR = Path(os.environ.get("PREGEL_DIR", HOME / "pregel+" / "sssp"))
PREGEL_NODES = [1, 2, 3, 4, 5, 6]
PREGEL_WORKERS = "workers{n}"  # Hadoop workers file per node count, copied over `workers`
PREGEL_DEST, PREGEL_DISTANCE = "1500", 44.0
PREGEL_REPS = int(os.environ.get("PREGEL_REPS", "5"))
PREGEL_TIMEOUT = 600

# The professor's jar runs in place if it is readable; it is never copied.
PROF_JARS = ["prog4/ShortestPath.jar", "programming/Spark/ShortestPath.jar"]


def jobs(n):
    """(program, cores) runs in one Spark session with n workers, in order.
    part is the final program; the rest are make_variants.py's variants."""
    out = [("part", n), ("part", 2 * n)]
    if n == 1:
        out += [("base", 1), ("cache", 1), ("both", 1), ("x_iters", 1), ("prof", 1)]
    if n == 5:
        out += [("prof", 5)]
    if n == 6:
        out += [("base", 12), ("cache", 12), ("both", 12), ("part2x", 6), ("part2x", 12), ("x_iters", 12),
                ("prof", 12)]
    return out


RUN_FIELDS = ["program", "nodes", "cores", "rep", "time_s", "wall_s", "distance", "match", "cache_warn",
              "spill_lines", "load1", "timestamp"]
TASK_FIELDS = ["program", "nodes", "cores", "rep", "rounds", "jobs", "stages", "tasks", "window_ms", "jobs_ms",
               "task_ms", "run_ms", "deser_ms", "gc_ms", "fetch_wait_ms", "shuffle_write_ms", "shuffle_mb",
               "spill_mb", "executors"]
ITER_FIELDS = ["program", "nodes", "cores", "rep", "round", "active", "ms"]
PREGEL_FIELDS = ["nodes", "rep", "load", "comm", "serial", "transfer", "comp", "dump", "total", "wall",
                 "supersteps", "msgs", "datanodes", "distance", "match", "load1", "timestamp"]

ELAPSED = re.compile(r"Elapsed time is: (\d+)")
DIST = re.compile(r"takes distance = (-?\d+)")
APP_ID = re.compile(r"app ID (app-\d+-\d+)")
ITER = re.compile(r"^ITER (\d+) active=(\d+) ms=(\d+)", re.M)
IP = re.compile(r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")
KEEP_SPARK = re.compile(r"Elapsed time|takes distance|Start Timer|Stop Timer|^ITER|Connected to Spark cluster|"
                        r"Granted executor|Not enough space| WARN | ERROR |Exception|^\$ ")
PTIMER = {name: re.compile(rf"^{re.escape(label)} : ([\d.]+) seconds", re.M) for name, label in (
    ("load", "Load Time"), ("comm", "Communication Time"), ("serial", "- Serialization Time"),
    ("transfer", "- Transfer Time"), ("comp", "Total Computational Time"), ("dump", "Dump Time"))}
P_START_END = re.compile(r"Start time = \s*\n(\d+\.\d+)\n(?:.*\n)*?End time = \s*\n(\d+\.\d+)")
P_DEST = re.compile(rf"^{PREGEL_DEST}\t(\S+)(?: (\S+))?", re.M)
P_MSGS = re.compile(r"Total #msgs=(\d+)")
KEEP_PREGEL = re.compile(r"^\$ |Time : |^Superstep |^#msgs|^Total #msgs|^Start time|^End time|^\d{10}\.\d+$|"
                         rf"^{PREGEL_DEST}\t|rror|xception|Abort|abort|killed")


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
    for value, name in ((str(HOME), "~"), (PROF_HOME, "PROF_HOME"), (USER, "USER")):
        if value:
            text = text.replace(value, name)
    return IP.sub("<ip>", text)


def sh(cmd, cwd=ROOT, stdin_text=None, timeout=900, env=None):
    """Run a shell command, returning (exit code, combined output). Never use
    this for anything that boots mpd: mpd keeps the pipe open."""
    proc = subprocess.run(["bash", "-c", cmd], cwd=cwd, input=stdin_text,
                          stdin=None if stdin_text else subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, timeout=timeout, env=env)
    return proc.returncode, proc.stdout


def to_file(cmd, out_path, cwd=ROOT, timeout=900, env=None):
    """Run a command with stdout and stderr in a file and stdin from /dev/null."""
    with open(out_path, "w") as out:
        try:
            return subprocess.run(["bash", "-c", cmd], cwd=cwd, stdin=subprocess.DEVNULL, stdout=out,
                                  stderr=subprocess.STDOUT, timeout=timeout, env=env).returncode
        except subprocess.TimeoutExpired:
            return 124


def admin(cmd, stdin_text=None, timeout=900):
    try:
        code, out = sh(cmd, stdin_text=stdin_text, timeout=timeout)
    except subprocess.TimeoutExpired:
        code, out = 124, f"timed out after {timeout}s"
    with ADMIN_LOG.open("a") as f:
        f.write(f"$ {cmd}\n{out}\n")
    return code, out


def load1():
    return f"{os.getloadavg()[0]:.2f}"


def daemons(pattern):
    """Hosts among the six that run a process of this user matching pattern."""
    if LOCAL:
        rx = re.compile(pattern.replace("[", "").replace("]", ""))
        for proc in Path("/proc").glob("[0-9]*/cmdline"):
            try:
                if rx.search(proc.read_bytes().replace(b"\0", b" ").decode(errors="replace")):
                    return ["localhost"]
            except OSError:
                pass
        return []
    busy = []
    for host in sorted(set(HOSTS)):
        probe = f"pgrep -u $USER -f '{pattern}' > /dev/null && echo FOUND"
        if "FOUND" in sh(f"ssh -o BatchMode=yes {host} \"{probe}\"", timeout=60)[1]:
            busy.append(host.split(".")[0])
    return busy


HADOOP_PROC = "[D]proc_"                     # every Hadoop daemon has -Dproc_<name>
SPARK_PROC = "[o]rg.apache.spark.deploy"    # Master and Worker


# ---------------------------------------------------------------- setup, build

def phase_setup():
    cpu = subprocess.run(["lscpu"], capture_output=True, text=True).stdout
    keep = ("Model name", "CPU(s):", "Thread(s) per core", "Core(s) per socket", "Socket(s)")
    lines = [f"date: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}", f"host: {os.uname().nodename}"]
    lines += [ln for ln in cpu.splitlines() if ln.startswith(keep)]
    lines.append(f"kernel: {os.uname().release}")
    for label, cmd in (("java", "java -version 2>&1 | head -1"),
                       ("spark", "spark-submit --version 2>&1 | grep -m1 -o 'version [0-9.]*'"),
                       ("hadoop", "hadoop version 2>/dev/null | head -1"), ("compiler", "g++ --version | head -1"),
                       ("mpi", "mpich2version 2>/dev/null | grep -E 'Version|Device'"),
                       ("graph", f"wc -l < {GRAPH}; md5sum < {GRAPH}")):
        lines += [f"{label}: {ln.strip()}" for ln in sh(cmd)[1].splitlines() if ln.strip()]
    (RES / "machine.txt").write_text(scrub("\n".join(lines) + "\n"))
    progress("setup done")


def javac_cp():
    names = ["spark-core_2.13-4.0.0.jar", "spark-common-utils_2.13-4.0.0.jar", "spark-sql_2.13-4.0.0.jar",
             "scala-library-2.13.16.jar"]
    return ":".join(str(JARS / n) for n in names) + ":."


def phase_build():
    # The handout's build for the final program, under its own names.
    steps = [("./sp_compile.sh", ROOT)]
    for v in sorted((BENCH / "variants").iterdir()):
        steps.append((f"javac -Xlint -cp {javac_cp()} ShortestPath.java Data.java && "
                      "jar -cf ShortestPath.jar ShortestPath.class Data.class", v))
    if not LOCAL:
        steps.append(("make", PREGEL_DIR))
    for cmd, cwd in steps:
        code, text = sh(cmd, cwd=cwd)
        if code != 0:
            progress(f"build failed in {scrub(str(cwd))}: {cmd}\n{scrub(text)}")
            sys.exit(1)
    progress("build done")


# ---------------------------------------------------------------- Spark cluster

def master_alive():
    try:
        with urllib.request.urlopen(f"http://{MASTER}:{UI_PORT}/json/", timeout=5) as r:
            return int(json.load(r).get("aliveworkers", 0))
    except (OSError, ValueError):
        return -1


def spark_up(n):
    busy = daemons(HADOOP_PROC)
    if busy:
        raise RuntimeError(f"Hadoop daemons running on {busy}; Spark shares its ports, not starting")
    busy = daemons(SPARK_PROC)
    if busy:
        raise RuntimeError(f"Spark daemons already running on {busy}; not starting")
    for attempt in range(2):
        if LOCAL:
            env = f"SPARK_MASTER_HOST={MASTER} SPARK_MASTER_PORT={PORT} SPARK_MASTER_WEBUI_PORT={UI_PORT}"
            admin(f"{env} {NICE}{SBIN}/start-master.sh")
            admin(f"SPARK_WORKER_INSTANCES={n} SPARK_WORKER_CORES=2 SPARK_WORKER_MEMORY=2g "
                  f"{NICE}{SBIN}/start-worker.sh spark://{MASTER}:{PORT}")
        else:
            (SPARK_CONF / "workers").write_text("".join(h + "\n" for h in HOSTS[:n]))
            admin(f"{SBIN}/start-master.sh")
            admin(f"{SBIN}/start-workers.sh")
        for _ in range(60):
            if master_alive() == n:
                progress(f"Spark up with {n} workers")
                return
            time.sleep(2)
        progress(f"only {master_alive()} of {n} workers registered; restarting")
        spark_down()
    raise RuntimeError(f"Spark did not come up with {n} workers")


def spark_down():
    # By full path: Hadoop's stop-all.sh is also on PATH.
    if LOCAL:
        # The test container has no ps, which spark-daemon.sh stop needs.
        for proc in Path("/proc").glob("[0-9]*/cmdline"):
            try:
                if b"org.apache.spark.deploy." in proc.read_bytes():
                    os.kill(int(proc.parent.name), 15)
            except (OSError, ValueError):
                pass
    else:
        admin(f"{SBIN}/stop-all.sh")
    time.sleep(5)


def save_spark_workers():
    backup = BENCH / "spark-workers.orig"
    if not LOCAL and not backup.exists():
        shutil.copy2(SPARK_CONF / "workers", backup)


def restore_spark_workers():
    backup = BENCH / "spark-workers.orig"
    if backup.exists():
        shutil.copy2(backup, SPARK_CONF / "workers")
        backup.unlink()


# ---------------------------------------------------------------- Spark runs

PROF = {"jar": None, "checked": False}


def prof_jar():
    """The first readable professor's jar, or None. What happened is kept in
    results/prof_spark.txt."""
    if PROF["checked"]:
        return PROF["jar"]
    PROF["checked"] = True
    note = RES / "prof_spark.txt"
    lines = []
    for rel in PROF_JARS:
        path = Path(PROF_HOME) / rel if PROF_HOME else None
        if path is None:
            lines.append("PROF_HOME not set")
            break
        lines.append(scrub(sh(f"ls -l {path} 2>&1")[1].strip()))
        if os.access(path, os.R_OK):
            PROF["jar"] = path
            lines.append(f"readable: {scrub(str(path))}")
            break
    if PROF["jar"] is None:
        lines.append("not readable, professor's runs skipped")
    note.write_text("\n".join(lines) + "\n")
    progress(f"professor's jar: {'found' if PROF['jar'] else 'not readable'}")
    return PROF["jar"]


def jar_for(program):
    if program == "part":
        return ROOT / "ShortestPath.jar"
    if program == "prof":
        return prof_jar()
    return BENCH / "variants" / program / "ShortestPath.jar"


def log_path(program, n, cores, rep):
    return LOGS / f"spark_{program}_n{n}_c{cores}_r{rep}.txt"


def spark_done(program, n, cores, rep):
    log = log_path(program, n, cores, rep)
    return log.exists() and ELAPSED.search(log.read_text()) is not None


def event_file(app_id):
    """Spark 4 writes a rolling event log folder; older versions one file."""
    for path in sorted(EVENTS.glob(f"*{app_id}*")):
        if path.is_dir():
            return sorted(path.glob("events_*")), path
        return [path], path
    return [], None


def parse_events(files, t0, t1):
    """Totals over the jobs and tasks inside the program's timer window."""
    jobs, stages, tasks, execs = {}, set(), [], set()
    for f in files:
        for ln in f.open():
            e = json.loads(ln)
            kind = e.get("Event")
            if kind == "SparkListenerJobStart":
                jobs[e["Job ID"]] = [e["Submission Time"], None]
            elif kind == "SparkListenerJobEnd" and e["Job ID"] in jobs:
                jobs[e["Job ID"]][1] = e["Completion Time"]
            elif kind == "SparkListenerTaskEnd":
                tasks.append(e)
            elif kind == "SparkListenerExecutorAdded":
                execs.add(e["Executor ID"])
    inside = lambda a, b: a is not None and b is not None and a >= t0 and b <= t1 + 1
    jobs_ms = sum(b - a for a, b in jobs.values() if inside(a, b))
    njobs = sum(1 for a, b in jobs.values() if inside(a, b))
    tot = dict(task=0, run=0, deser=0, gc=0, fetch=0, write_ns=0, bytes=0, spill=0, n=0)
    for e in tasks:
        info, m = e["Task Info"], e.get("Task Metrics") or {}
        if not inside(info["Launch Time"], info["Finish Time"]):
            continue
        stages.add(e["Stage ID"])
        tot["n"] += 1
        tot["task"] += info["Finish Time"] - info["Launch Time"]
        tot["run"] += m.get("Executor Run Time", 0)
        tot["deser"] += m.get("Executor Deserialize Time", 0)
        tot["gc"] += m.get("JVM GC Time", 0)
        tot["fetch"] += (m.get("Shuffle Read Metrics") or {}).get("Fetch Wait Time", 0)
        w = m.get("Shuffle Write Metrics") or {}
        tot["write_ns"] += w.get("Shuffle Write Time", 0)
        tot["bytes"] += w.get("Shuffle Bytes Written", 0)
        tot["spill"] += m.get("Disk Bytes Spilled", 0)
    return [njobs, len(stages), tot["n"], t1 - t0, jobs_ms, tot["task"], tot["run"], tot["deser"], tot["gc"],
            tot["fetch"], round(tot["write_ns"] / 1e6), f"{tot['bytes'] / 1e6:.1f}", f"{tot['spill'] / 1e6:.1f}",
            len(execs - {"driver"})]


def executor_logs(app_id):
    """Counts from the executors' stderr under $SPARK_HOME/work (the home
    directory is shared by every node), then the app's work folder is removed:
    it holds a copy of the submitted jar and grows with every run."""
    warn = spill = 0
    work = SPARK_HOME / "work" / app_id if app_id else None
    if work and work.is_dir():
        for err in work.glob("*/stderr"):
            text = err.read_text(errors="replace")
            warn += text.count("Not enough space to cache")
            spill += len(re.findall(r"(?i)spilling", text))
        shutil.rmtree(work, ignore_errors=True)
    return warn, spill


def spark_run(program, n, cores, rep):
    log = log_path(program, n, cores, rep)
    if spark_done(program, n, cores, rep):
        return
    if LOCAL and cores > LOCAL_MAX_CORES:
        return
    jar = jar_for(program)
    if jar is None:
        return
    events = ""
    if program == "x_iters":
        EVENTS.mkdir(exist_ok=True)
        events = (f"--conf spark.eventLog.enabled=true --conf spark.eventLog.dir=file://{EVENTS} "
                  "--conf spark.eventLog.compress=false ")
    cmd = (f"{NICE}spark-submit --class ShortestPath --master spark://{MASTER}:{PORT} --executor-memory 1G "
           f"--total-executor-cores {cores} {events}{jar} {GRAPH} {SOURCE} {DEST}")
    raw = BENCH / "spark_last.log"
    stamp, load = int(time.time()), load1()
    begin = time.monotonic()
    code = to_file(cmd, raw, timeout=SPARK_TIMEOUT)
    wall = time.monotonic() - begin
    text = raw.read_text(errors="replace")
    found, dist, app = ELAPSED.search(text), DIST.search(text), APP_ID.search(text)
    value = int(found.group(1)) / 1000 if found else ""
    distance = int(dist.group(1)) if dist else ""
    match = "yes" if distance == DISTANCE else "no"
    warn, spill = executor_logs(app.group(1) if app else None)
    kept = [ln for ln in text.splitlines() if KEEP_SPARK.search(ln)]
    log.write_text(scrub(f"$ {cmd}\n" + "\n".join(kept) + f"\nexit {code}\n"))
    if program == "x_iters":
        for m in ITER.finditer(text):
            append_row(RES / "iters.csv", ITER_FIELDS, [program, n, cores, rep, *m.groups()])
        files, where = event_file(app.group(1)) if app else ([], None)
        t0 = re.search(r"Start Timer: (\d+)", text)
        t1 = re.search(r"Stop Timer: (\d+)", text)
        if files and t0 and t1:
            rounds = len(ITER.findall(text))
            append_row(RES / "spark_tasks.csv", TASK_FIELDS,
                       [program, n, cores, rep, rounds] + parse_events(files, int(t0.group(1)), int(t1.group(1))))
        if where is not None:
            shutil.rmtree(where, ignore_errors=True) if where.is_dir() else where.unlink()
    append_row(RES / "runs.csv", RUN_FIELDS, [program, n, cores, rep, value, f"{wall:.1f}", distance, match, warn,
                                              spill, load, stamp])
    progress(f"spark {program} n={n} c={cores} r={rep} time={value} wall={wall:.0f} dist={distance} "
             f"cache_warn={warn}")
    if program == "prof" and value == "":
        PROF["jar"] = None  # it started but printed no time: do not retry
        with (RES / "prof_spark.txt").open("a") as f:
            f.write(f"run failed (exit {code}), see {log.name}; later runs skipped\n")


def spark_session(n, rep):
    todo = [(p, c) for p, c in jobs(n)
            if not spark_done(p, n, c, rep) and not (LOCAL and c > LOCAL_MAX_CORES)]
    if "prof" in [p for p, _ in todo] and prof_jar() is None:
        todo = [(p, c) for p, c in todo if p != "prof"]
    if not todo:
        return
    # Rotate the order each round so no program always runs first after startup.
    shift = (rep - 1) % len(todo)
    todo = todo[shift:] + todo[:shift]
    spark_up(n)
    try:
        for program, cores in todo:
            spark_run(program, n, cores, rep)
    finally:
        spark_down()


def phase_spark():
    save_spark_workers()
    try:
        for rep in range(1, SPARK_REPS + 1):
            for n in SPARK_NODES:
                spark_session(n, rep)
    finally:
        restore_spark_workers()


# ---------------------------------------------------------------- Pregel+

def save_hadoop_workers():
    backup = BENCH / "hadoop-workers.orig"
    if not backup.exists():
        shutil.copy2(HCONF / "workers", backup)


def restore_hadoop_workers():
    backup = BENCH / "hadoop-workers.orig"
    if backup.exists():
        shutil.copy2(backup, HCONF / "workers")
        backup.unlink()


def pregel_log(n, rep):
    return LOGS / f"pregel_n{n}_r{rep}.txt"


def pregel_done(n, rep):
    log = pregel_log(n, rep)
    return log.exists() and PTIMER["dump"].search(log.read_text()) is not None


def datanodes(want):
    count = 0
    for _ in range(40):
        count = len(re.findall(r"^Name: ", sh("hdfs dfsadmin -report 2>/dev/null", timeout=120)[1], re.M))
        if count >= want:
            break
        time.sleep(3)
    return count


def pregel_run(n, rep):
    """The steps of all.sh for one run, with stdin handled: run.sh boots the mpd
    ring, so it writes to a file and reads /dev/null, never a pipe."""
    if pregel_done(n, rep):
        return
    busy = daemons(SPARK_PROC)
    if busy:
        raise RuntimeError(f"Spark daemons running on {busy}; Hadoop shares its ports, not starting")
    busy = daemons(HADOOP_PROC)
    if busy:
        raise RuntimeError(f"Hadoop daemons already running on {busy}; not starting")
    workers = HCONF / PREGEL_WORKERS.format(n=n)
    shutil.copy2(workers, HCONF / "workers")
    raw = BENCH / "pregel_last.log"
    try:
        begin = time.monotonic()
        admin(f"{HADOOP}/rm-hadoop-tmp-files.sh {workers}")
        # reformat.sh asks "Re-format filesystem? (Y or N)"; answer Y.
        admin(f"{HADOOP}/reformat.sh", stdin_text="Y\n" * 20)
        nodes = datanodes(len(workers.read_text().split()))
        admin("hdfs dfsadmin -safemode wait", timeout=300)
        setup_s = time.monotonic() - begin
        stamp, load = int(time.time()), load1()
        code = to_file(f"timeout {PREGEL_TIMEOUT} ./run.sh {n}", raw, cwd=PREGEL_DIR, timeout=PREGEL_TIMEOUT + 60)
    finally:
        sh("mpdallexit", timeout=60)
        admin(f"{HADOOP}/sbin/stop-all.sh")
    text = raw.read_text(errors="replace")
    v = parse_pregel(text)
    kept = [ln for ln in text.splitlines() if KEEP_PREGEL.search(ln)]
    pregel_log(n, rep).write_text(scrub(
        f"$ ./run.sh {n}    (HDFS: {nodes} datanodes, {PREGEL_WORKERS.format(n=n)})\n" + "\n".join(kept)
        + f"\nexit {code}\n"))
    append_row(RES / "pregel.csv", PREGEL_FIELDS,
               [n, rep, *[v[k] for k in ("load", "comm", "serial", "transfer", "comp", "dump", "total", "wall",
                                         "supersteps", "msgs")], nodes, v["distance"], v["match"], load, stamp])
    progress(f"pregel n={n} r={rep} total={v['total']} wall={v['wall']} dist={v['distance']} "
             f"setup={setup_s:.0f}s exit={code}")


def parse_pregel(text):
    """The timers rank 0 prints, the run.sh time stamps and the destination line."""
    v = {k: float(m.group(1)) if (m := rx.search(text)) else "" for k, rx in PTIMER.items()}
    complete = all(v[k] != "" for k in ("load", "comm", "comp", "dump"))
    # The handout's Total is Load + Communication + Computation + Dump: its rows
    # add up that way (2 nodes: 0.563562 + 0.021180 + 0.511442 + 0.163883 =
    # 1.260067), even though Pregel+ times communication inside computation.
    v["total"] = round(v["load"] + v["comm"] + v["comp"] + v["dump"], 6) if complete else ""
    se, dest, msgs = P_START_END.search(text), P_DEST.search(text), P_MSGS.search(text)
    v["wall"] = round(float(se.group(2)) - float(se.group(1)), 3) if se else ""
    v["supersteps"] = len(re.findall(r"^Superstep \d+ done", text, re.M))
    v["msgs"] = msgs.group(1) if msgs else ""
    v["distance"] = float(dest.group(1)) if dest and dest.group(1) != "unreachable" else ""
    v["match"] = "yes" if v["distance"] == PREGEL_DISTANCE else "no"
    return v


def phase_pregel():
    if LOCAL:
        sys.exit("the Pregel+ phase runs on CSSMPI only")
    save_hadoop_workers()
    try:
        for rep in range(1, PREGEL_REPS + 1):
            shift = (rep - 1) % len(PREGEL_NODES)
            for n in PREGEL_NODES[shift:] + PREGEL_NODES[:shift]:
                pregel_run(n, rep)
    finally:
        restore_hadoop_workers()


# ---------------------------------------------------------------- smoke

def phase_smoke():
    """rep 0 is the smoke round; summarize.py ignores it."""
    save_spark_workers()
    try:
        spark_up(1)
        try:
            spark_run("part", 1, 2, 0)
        finally:
            spark_down()
    finally:
        restore_spark_workers()
    if not LOCAL:
        save_hadoop_workers()
        try:
            pregel_run(2, 0)
        finally:
            restore_hadoop_workers()


PHASES = {name[len("phase_"):]: fn for name, fn in globals().items() if name.startswith("phase_")}
ALL = ["setup", "build", "pregel", "spark"]


def main(argv):
    if ROOT.name != "prog4" and not LOCAL:
        sys.exit("run from ~/prog4")
    if not LOCAL and not os.uname().nodename.startswith("cssmpi12"):
        sys.exit("run on cssmpi12, the Spark master and HDFS NameNode")
    if not argv or any(p not in PHASES and p != "all" for p in argv):
        sys.exit(__doc__)
    LOGS.mkdir(parents=True, exist_ok=True)
    lock = RES / ".lock"
    try:
        lock.mkdir()
    except FileExistsError:
        sys.exit("another bench.py is running")
    try:
        phases = [q for p in argv for q in (ALL if p == "all" else [p])]
        for p in phases:
            progress(f"phase {p} start")
            PHASES[p]()
        progress("finished: " + " ".join(phases))
    except Exception as e:
        progress(f"error: {scrub(str(e))}")
        raise
    finally:
        shutil.rmtree(lock, ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv[1:])
