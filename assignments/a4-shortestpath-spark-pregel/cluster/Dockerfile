# One node of the local Program 4 cluster: the Program 3 node image (MPICH2,
# JDK 17, and Hadoop 3.4.1 configured like cssmpi12..15) plus Spark 4.0.0 in
# standalone mode and the environment Pregel+ needs. compose.yaml starts four
# of these; cluster.sh builds the Program 2 and Program 3 images first.
#
# The build context is the repository root (see .containerignore) so the
# install script is shared with .devcontainer.
ARG BASE=localhost/css534-a3-node
FROM ${BASE}

COPY .devcontainer/install-spark.sh /tmp/install-spark.sh
RUN /tmp/install-spark.sh && rm /tmp/install-spark.sh

# Spark install doc steps 5 and 6: spark-env.sh (master host and ports) and
# workers, translated to node1..node4.
ENV SPARK_HOME=/opt/spark-4.0.0-bin-hadoop3
COPY assignments/a4-shortestpath-spark-pregel/cluster/spark/spark-env.sh \
  assignments/a4-shortestpath-spark-pregel/cluster/spark/workers \
  ${SPARK_HOME}/conf/

# Stand-ins for the mpd ring commands that the Pregel+ run.sh calls. hydra
# needs no ring; HYDRA_HOST_FILE gives a bare `mpiexec -n N` the node list.
COPY assignments/a4-shortestpath-spark-pregel/cluster/bin/CSSmpdboot \
  assignments/a4-shortestpath-spark-pregel/cluster/bin/mpdallexit \
  /usr/local/bin/
RUN chmod 755 /usr/local/bin/CSSmpdboot /usr/local/bin/mpdallexit

# The .bash_profile lines from the Spark and Pregel+ install docs, for login
# shells (cluster.sh ssh/exec). mpiexec passes this environment on to every
# rank, which needs libjvm.so, libhdfs.so, and the Hadoop jars and
# configuration for libhdfs. The Hadoop lines come from the base image.
ENV JAVA_HOME=/usr/lib/jvm/temurin-17-jdk
ENV HYDRA_HOST_FILE=/etc/mpi/hostfile
ENV PATH="${SPARK_HOME}/bin:${PATH}"
RUN printf '%s\n' \
  'export SPARK_HOME=/opt/spark-4.0.0-bin-hadoop3' \
  'export PATH=$SPARK_HOME/bin:$PATH' \
  'export JAVA_HOME=/usr/lib/jvm/temurin-17-jdk' \
  'export LD_LIBRARY_PATH=$LD_LIBRARY_PATH:$JAVA_HOME/lib/server:$HADOOP_HOME/lib/native' \
  'export CLASSPATH=$CLASSPATH:$($HADOOP_HOME/bin/hadoop classpath)' \
  'export HYDRA_HOST_FILE=/etc/mpi/hostfile' \
  > /etc/profile.d/zz-spark-pregel.sh
