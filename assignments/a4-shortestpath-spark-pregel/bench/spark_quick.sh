#!/bin/bash -l
# Quick Spark speedup check for ShortestPath on cssmpi: one run of each of the
# handout's 12 cases (1 to 6 nodes, 1 or 2 cores per node), source 0 and
# destination 1500. Run it from ~/prog4 after ./sp_compile.sh:
#
#   nohup ./spark_quick.sh > spark_quick.out 2>&1 < /dev/null &
#
# For each node count it writes $SPARK_HOME/conf/workers with that many hosts,
# starts the cluster as in steps 8 to 10 of the Spark install doc, submits the
# handout's command, and stops the cluster. The original workers file is put
# back on exit. Spark's stop-all.sh is called by full path, because Hadoop's
# stop-all.sh is also on PATH.
set -u

HOSTS=(cssmpi12 cssmpi13 cssmpi14 cssmpi15 cssmpi16 cssmpi17)
MASTER=cssmpi12.uwb.edu
PORT=58420
UI_PORT=58421
OUT=$PWD/spark_quick
CONF=$SPARK_HOME/conf
SBIN=$SPARK_HOME/sbin

mkdir -p "$OUT/logs"
cp "$CONF/workers" "$OUT/workers.orig"

cleanup() {
  "$SBIN/stop-all.sh" > /dev/null 2>&1
  cp "$OUT/workers.orig" "$CONF/workers"
}
trap cleanup EXIT

# Wait until the master's web UI reports the expected number of live workers.
wait_workers() {
  local want=$1 alive=0
  for _ in $(seq 60); do
    alive=$(curl -s "http://$MASTER:$UI_PORT/json/" | grep -o '"aliveworkers" *: *[0-9]*' | grep -o '[0-9]*$')
    [ "${alive:-0}" -eq "$want" ] && return 0
    sleep 2
  done
  echo "only ${alive:-0} of $want workers registered" >&2
  return 1
}

echo "nodes,cores_per_node,total_cores,elapsed_ms,distance" > "$OUT/results.csv"
for nodes in 1 2 3 4 5 6; do
  printf '%s.uwb.edu\n' "${HOSTS[@]:0:$nodes}" > "$CONF/workers"
  "$SBIN/start-master.sh" > /dev/null
  "$SBIN/start-workers.sh" > /dev/null
  wait_workers "$nodes" || { "$SBIN/stop-all.sh" > /dev/null; continue; }
  for per in 1 2; do
    cores=$((nodes * per))
    log="$OUT/logs/n${nodes}_c${cores}.log"
    echo "$(date +%T) nodes=$nodes cores=$cores"
    spark-submit --class ShortestPath --master "spark://$MASTER:$PORT" \
      --executor-memory 1G --total-executor-cores "$cores" \
      ShortestPath.jar graph.txt 0 1500 > "$log" 2>&1
    ms=$(grep -o 'Elapsed time is: [0-9]*' "$log" | grep -o '[0-9]*$')
    dist=$(grep -o 'takes distance = [0-9]*' "$log" | grep -o '[0-9]*$')
    echo "$nodes,$per,$cores,${ms:-},${dist:-}" >> "$OUT/results.csv"
    echo "  elapsed_ms=${ms:-FAIL} distance=${dist:-FAIL}"
  done
  "$SBIN/stop-all.sh" > /dev/null
  sleep 5
done
echo "$(date +%T) done"
