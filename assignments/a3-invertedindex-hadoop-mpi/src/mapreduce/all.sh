#!/bin/sh

if [ -z "$7" ]; then
       echo "Error: \$1: workers; \$2: rfc or blood; \$3-\$7: kyewords"
       exit 1
fi

echo "$1 $2 $3 $4 $5 $6 $7"

$HADOOP_HOME/rm-hadoop-tmp-files.sh $HADOOP_HOME/etc/hadoop/$1
$HADOOP_HOME/reformat.sh
./run.sh $2 $3 $4 $5 $6 $7
stop-all.sh
