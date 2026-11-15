#!/usr/bin/env bash
# Install the Java and Hadoop versions the CSS 534 cssmpi cluster uses:
# JDK 17 (cssmpi's default java and javac) and Hadoop 3.4.1 at
# /opt/hadoop-3.4.1. Used by .devcontainer/Dockerfile and the Program 3
# cluster node image.
#
# Fedora 44 ships only OpenJDK 25, so JDK 17 comes from the Adoptium Temurin
# repository that Fedora packages (disabled by default). It is the only JDK
# installed, so /usr/bin/java and javac resolve to it and the install doc's
# JAVA_HOME=/usr/ works unchanged.
#
# Differences from cssmpi: Hadoop lives in /opt instead of $HOME, and its
# bundled HTML docs are dropped to keep the image smaller.
set -euo pipefail

dnf install -y adoptium-temurin-java-repository
dnf config-manager setopt adoptium-temurin-java-repository.enabled=1
dnf install -y temurin-17-jdk
dnf clean all

version="3.4.1"
prefix="/opt/hadoop-${version}"
# The CDN is fast but only carries current releases; the archive keeps every
# release but throttles and drops large downloads.
urls=(
  "https://dlcdn.apache.org/hadoop/common/hadoop-${version}/hadoop-${version}.tar.gz"
  "https://archive.apache.org/dist/hadoop/common/hadoop-${version}/hadoop-${version}.tar.gz"
)
sha512="09cda6943625bc8e4307deca7a4df76d676a51aca1b9a0171938b793521dfe1ab5970fdb9a490bab34c12a2230ffdaed2992bad16458169ac51b281be1ab6741"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cd "$work"

for url in "${urls[@]}"; do
  curl -fsSL --retry 3 --retry-all-errors -o hadoop.tar.gz "$url" && break
  rm -f hadoop.tar.gz
done
[[ -f hadoop.tar.gz ]] || { echo "could not download Hadoop ${version}" >&2; exit 1; }
echo "${sha512}  hadoop.tar.gz" | sha512sum -c -
tar xzf hadoop.tar.gz -C /opt --exclude="hadoop-${version}/share/doc"

# Same JAVA_HOME line the install doc puts in hadoop-env.sh.
sed -i 's|^# export JAVA_HOME=$|# export JAVA_HOME=\nexport JAVA_HOME=/usr/|' "${prefix}/etc/hadoop/hadoop-env.sh"
grep -q '^export JAVA_HOME=/usr/$' "${prefix}/etc/hadoop/hadoop-env.sh"

java -version
"${prefix}/bin/hadoop" version | head -1
