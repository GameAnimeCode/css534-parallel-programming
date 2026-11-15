#!/bin/bash

hdfs namenode -format

start-dfs.sh
start-yarn.sh
hdfs dfs -mkdir "/user"
hdfs dfs -mkdir "/user/$USER"
hdfs dfs -chown $USER:$USER "/user/$USER"
hdfs dfsadmin -setSpaceQuota 10g "/user/$USER"
hdfs dfs -ls "/user/"


