#!/bin/sh

export mapreduce_map_input_file=$1
export key0=$2
export key1=$3
export key2=$4
export key3=$5
export key4=$6
cat $1 | ./mapper | sort -k1,1 | ./reducer
