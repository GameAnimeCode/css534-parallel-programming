#!/usr/bin/env bash
# Spark standalone settings for the local cluster, from step 5 of the course's
# spark-4.0.0 install doc with node1 in place of the cssmpi master.
#
# The ports match the cssmpi spark-env.sh: the first four of the allotted
# 58420-58439 range. Hadoop (Program 3's cluster/hadoop) uses the same ports,
# so stop HDFS before starting Spark, and the other way around.
SPARK_MASTER_HOST=node1
SPARK_MASTER_PORT=58420
SPARK_MASTER_WEBUI_PORT=58421
SPARK_WORKER_PORT=58422
SPARK_WORKER_WEBUI_PORT=58423
