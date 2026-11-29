FROM registry.fedoraproject.org/fedora:44

# Create a non-root user matching the default host UID (1000)
# This provides VS Code a valid home directory (/home/vscode) to install its server
RUN groupadd --gid 1000 vscode && \
  useradd --uid 1000 --gid 1000 -m -s /bin/bash vscode

# Passwordless sudo for vscode, so small tools can be added without a rebuild.
RUN dnf install -y sudo && dnf clean all && \
  echo 'vscode ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/vscode && \
  chmod 0440 /etc/sudoers.d/vscode && \
  visudo -cf /etc/sudoers.d/vscode

# Install Dev Tools, Container CLI clients, and the C++/Java/MPI toolchains
RUN dnf config-manager addrepo --from-repofile https://cli.github.com/packages/rpm/gh-cli.repo && \
  dnf update -y && \
  dnf install -y \
  gh \
  python3 python3-pip \
  gcc-c++ make gdb \
  openssh-clients rsync bc which \
  docker podman podman-compose \
  wget gnupg curl git \
  openssl3-libs \
  zsh tmux vim powerline powerline-fonts tmux-powerline vim-powerline && \
  dnf clean all

# MPICH2 1.2.1p1 at the cssmpi prefix, so mpic++, mpirun, headers, and
# libraries match the course cluster (see install-mpich121.sh).
COPY install-mpich121.sh /tmp/install-mpich121.sh
RUN /tmp/install-mpich121.sh && rm /tmp/install-mpich121.sh
ENV PATH="/usr/apps/mpich121-x86_64/bin:${PATH}"
ENV LD_LIBRARY_PATH="/usr/apps/mpich121-x86_64/lib"
# hydra launches local ranks with fork; the cluster script passes a hostfile.
ENV HYDRA_BOOTSTRAP=fork

# JDK 17 and Hadoop 3.4.1, the versions on cssmpi (see install-java-hadoop.sh).
# Hadoop keeps its default configuration here, which is local (standalone)
# mode: jobs run in one JVM on the local filesystem with no daemons. The
# Program 3 cluster image carries the HDFS/YARN configuration instead.
COPY install-java-hadoop.sh /tmp/install-java-hadoop.sh
RUN /tmp/install-java-hadoop.sh && rm /tmp/install-java-hadoop.sh
ENV JAVA_HOME=/usr/lib/jvm/temurin-17-jdk
ENV HADOOP_HOME=/opt/hadoop-3.4.1
ENV HADOOP_VERSION=3.4.1
ENV PATH="${PATH}:${HADOOP_HOME}/bin:${HADOOP_HOME}/sbin"
# The install doc's HADOOP_CLASSPATH="$(hadoop classpath)":./ written out,
# since ENV cannot run a command.
ENV HADOOP_CLASSPATH="${HADOOP_HOME}/etc/hadoop:${HADOOP_HOME}/share/hadoop/common/lib/*:${HADOOP_HOME}/share/hadoop/common/*:${HADOOP_HOME}/share/hadoop/hdfs:${HADOOP_HOME}/share/hadoop/hdfs/lib/*:${HADOOP_HOME}/share/hadoop/hdfs/*:${HADOOP_HOME}/share/hadoop/mapreduce/*:${HADOOP_HOME}/share/hadoop/yarn:${HADOOP_HOME}/share/hadoop/yarn/lib/*:${HADOOP_HOME}/share/hadoop/yarn/*:./"

# Spark 4.0.0, the release on cssmpi (see install-spark.sh). Without a master
# it runs in local mode: spark-submit --master local keeps the driver and
# executor in one JVM. Only bin/ goes on PATH, as in the install doc, since
# Spark's sbin/start-all.sh would shadow Hadoop's.
COPY install-spark.sh /tmp/install-spark.sh
RUN /tmp/install-spark.sh && rm /tmp/install-spark.sh
ENV SPARK_HOME=/opt/spark-4.0.0-bin-hadoop3
ENV PATH="${SPARK_HOME}/bin:${PATH}"
# Pregel+ links against libhdfs, which needs libjvm.so (Pregel+ install doc).
ENV LD_LIBRARY_PATH="${LD_LIBRARY_PATH}:${JAVA_HOME}/lib/server:${HADOOP_HOME}/lib/native"

# Install and setup Quarto to render the markdown writeups to PDF.
ARG QUARTO_VERSION=1.10.19
USER root
RUN dnf install -y librsvg2-tools poppler-utils perl-File-Find && \
  curl -fsSL -o /tmp/quarto.rpm \
  "https://github.com/quarto-dev/quarto-cli/releases/download/v${QUARTO_VERSION}/quarto-${QUARTO_VERSION}-linux-$(uname -m).rpm" && \
  dnf install -y /tmp/quarto.rpm && \
  rm /tmp/quarto.rpm && \
  dnf clean all
USER vscode
RUN quarto install tinytex --no-prompt && \
  ~/.TinyTeX/bin/*/tlmgr update --self && \
  ~/.TinyTeX/bin/*/tlmgr install pgfplots lm luatexbase

# lizard counts cyclomatic complexity (CCN) for the programmability tables.
RUN pip install --user --no-cache-dir lizard==1.26.0

# Install Oh My Zsh, Powerlevel10k, and ZSH plugins manually
RUN git clone --depth=1 https://github.com/ohmyzsh/ohmyzsh.git /home/vscode/.oh-my-zsh && \
  git clone --depth=1 https://github.com/romkatv/powerlevel10k.git /home/vscode/.oh-my-zsh/custom/themes/powerlevel10k && \
  git clone --depth=1 https://github.com/zsh-users/zsh-autosuggestions /home/vscode/.oh-my-zsh/custom/plugins/zsh-autosuggestions && \
  git clone --depth=1 https://github.com/zsh-users/zsh-syntax-highlighting.git /home/vscode/.oh-my-zsh/custom/plugins/zsh-syntax-highlighting

USER root
