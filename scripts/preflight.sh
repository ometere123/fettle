#!/usr/bin/env bash
set -euo pipefail

printf 'utc='; date -u +%Y-%m-%dT%H:%M:%SZ
printf 'os='; . /etc/os-release; printf '%s %s\n' "$PRETTY_NAME" "$(uname -m)"
printf 'kernel='; uname -r
printf 'python='; python3 --version
printf 'node='; node --version
printf 'git='; git --version
printf 'cpu='; nproc
printf 'memory='; awk '/MemTotal/ { printf "%.1f GiB\n", $2/1048576 }' /proc/meminfo
printf 'disk='; df -h /workspace | awk 'NR==2 { print "size=" $2 " available=" $4 }'
printf 'docker-client='; docker --version
printf 'docker-compose='; docker compose version --short
printf 'docker-daemon='; docker info --format 'server={{.ServerVersion}} driver={{.Driver}} cgroup={{.CgroupVersion}}'
printf 'git-identity='; git config user.name; git config user.email
