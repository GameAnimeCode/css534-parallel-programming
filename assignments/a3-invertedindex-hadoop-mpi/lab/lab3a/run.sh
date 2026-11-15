#!/bin/sh                                                                                                                                                                  

rm part-00000
hdfs dfs -mkdir /user/$USER/input
hdfs dfs -copyFromLocal ./input/* /user/$USER/input

echo "start time ============================="
date +"%s.%N"

#hadoop jar wordcount.jar WordCount input output
yarn jar wordcount.jar WordCount input output

echo "end time ==============================="
date +"%s.%N"

hdfs dfs -copyToLocal /user/$USER/output/part-r-00000 ./output/part-r-00000
cat ./output/part-r-00000
