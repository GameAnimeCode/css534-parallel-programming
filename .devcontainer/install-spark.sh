#!/usr/bin/env bash
# Install Spark 4.0.0 (the Hadoop 3 build) at /opt/spark-4.0.0-bin-hadoop3,
# the release the CSS 534 course copies to cssmpi. Used by
# .devcontainer/Dockerfile and the Program 4 cluster node image. Needs JDK 17
# (install-java-hadoop.sh) to run.
#
# Differences from cssmpi: Spark lives in /opt instead of $HOME, and conf/
# keeps only the templates. The cluster image adds spark-env.sh and workers.
set -euo pipefail

version="4.0.0"
name="spark-${version}-bin-hadoop3"
# The CDN dropped 4.0.0 once newer releases came out, so only the archive has
# it. The archive throttles, hence the retries.
url="https://archive.apache.org/dist/spark/spark-${version}/${name}.tgz"
# From the course's spark-4.0.0_installation doc and the Apache .sha512 file.
sha512="b5a9e2ea22ac971bad81ab079e510f1ab92732efaf790af4b895174b28d99a65d35543f4300caa073257b6fe42062daafe3eea106d1945806166098606f8d03c"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cd "$work"

curl -fsSL --retry 5 --retry-all-errors -o spark.tgz "$url"
echo "${sha512}  spark.tgz" | sha512sum -c -
tar xzf spark.tgz -C /opt

"/opt/${name}/bin/spark-submit" --version 2>&1 | grep -m1 -o "version ${version}"
