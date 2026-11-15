#!/bin/sh

rm part-00000
hdfs dfs -mkdir /user/$USER/input
hdfs dfs -copyFromLocal ./test.txt /user/$USER/input

echo "start time ============================="
date +"%s.%N"

yarn jar $HADOOP_HOME/share/hadoop/tools/lib/hadoop-streaming-3.4.1.jar -files ./mapper,./reducer -mapper ./mapper -reducer ./reducer -input /user/$USER/input/test.txt -output /user/$USER/outputs
#hadoop jar $HADOOP_HOME/share/hadoop/tools/lib/hadoop-streaming-3.4.1.jar -files ./mapper,./reducer -mapper ./mapper -reducer ./reducer -input /user/$USER/input/test.txt -output /user/$USER/outputs

echo "end time ==============================="
date +"%s.%N"

hdfs dfs -copyToLocal /user/$USER/outputs/part-00000 part-00000
cat part-00000
