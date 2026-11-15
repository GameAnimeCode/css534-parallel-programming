# One node of the local Program 3 cluster: the Program 2 MPI node image plus
# JDK 17 and Hadoop 3.4.1 configured like the cssmpi setup, with node1 as the
# master (NameNode, ResourceManager) in place of cssmpi12. compose.yaml starts
# four of these; cluster.sh builds the Program 2 base image first.
#
# The build context is the repository root (see compose.yaml and
# .containerignore) so the install script is shared with .devcontainer.
ARG BASE=localhost/css534-mpi-node
FROM ${BASE}

RUN dnf install -y which bc && dnf clean all

COPY .devcontainer/install-java-hadoop.sh /tmp/install-java-hadoop.sh
RUN /tmp/install-java-hadoop.sh && rm /tmp/install-java-hadoop.sh

# Same configuration files as cssmpi (core, hdfs, mapred, yarn site files and
# workers), translated to node1..node4, plus the professor's helper scripts
# that all.sh calls from $HADOOP_HOME.
ENV HADOOP_HOME=/opt/hadoop-3.4.1
COPY assignments/a3-invertedindex-hadoop-mpi/cluster/hadoop/*-site.xml* \
  assignments/a3-invertedindex-hadoop-mpi/cluster/hadoop/workers* \
  ${HADOOP_HOME}/etc/hadoop/
COPY assignments/a3-invertedindex-hadoop-mpi/cluster/hadoop/reformat.sh \
  assignments/a3-invertedindex-hadoop-mpi/cluster/hadoop/rm-hadoop-tmp-files.sh \
  ${HADOOP_HOME}/

# Install doc step 4 directories. The yarn-env.sh lines are the professor's
# Java 17 fix. The *_USER lines let the daemons run as root, which is your own
# user on the host under rootless podman; cssmpi runs them as your NetID.
RUN chmod 755 ${HADOOP_HOME}/*.sh && \
  mkdir -p ${HADOOP_HOME}/input ${HADOOP_HOME}/dfs/namedir ${HADOOP_HOME}/dfs/namesecondary \
  ${HADOOP_HOME}/mapred/system && \
  printf '%s\n' \
  'export YARN_RESOURCEMANAGER_OPTS="$YARN_RESOURCEMANAGER_OPTS --add-opens java.base/java.lang=ALL-UNNAMED"' \
  'export YARN_NODEMANAGER_OPTS="$YARN_NODEMANAGER_OPTS --add-opens java.base/java.lang=ALL-UNNAMED"' \
  >> ${HADOOP_HOME}/etc/hadoop/yarn-env.sh && \
  printf '%s\n' \
  'export HDFS_NAMENODE_USER=root HDFS_DATANODE_USER=root HDFS_SECONDARYNAMENODE_USER=root' \
  'export YARN_RESOURCEMANAGER_USER=root YARN_NODEMANAGER_USER=root' \
  >> ${HADOOP_HOME}/etc/hadoop/hadoop-env.sh

# The .bash_profile lines from the install doc, for login shells (cluster.sh
# ssh/exec) and for the ssh sessions the start/stop scripts open.
ENV USER=root
ENV PATH="${PATH}:${HADOOP_HOME}/bin:${HADOOP_HOME}/sbin"
RUN printf '%s\n' \
  'export HADOOP_HOME=/opt/hadoop-3.4.1' \
  'export HADOOP_VERSION=3.4.1' \
  'export PATH=$PATH:$HADOOP_HOME/bin:$HADOOP_HOME/sbin' \
  'export HADOOP_CLASSPATH="$(hadoop classpath)"' \
  'export HADOOP_CLASSPATH=$HADOOP_CLASSPATH:./' \
  'export USER=root' \
  > /etc/profile.d/hadoop.sh && \
  sed -i 's|^PATH=.*|&:/opt/hadoop-3.4.1/bin:/opt/hadoop-3.4.1/sbin|' /root/.ssh/environment && \
  echo 'USER=root' >> /root/.ssh/environment
