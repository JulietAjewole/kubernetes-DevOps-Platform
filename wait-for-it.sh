#!/bin/bash
# wait-for-it.sh: wait for a service to become available

set -e

host="$1"
shift
cmd="$@"

echo "Waiting for $host..."

until psql -h "$host" -U user -d k8sdevops -c '\q' 2>/dev/null; do
  >&2 echo "PostgreSQL is unavailable - sleeping"
  sleep 1
done

>&2 echo "PostgreSQL is up - executing command"
exec $cmd
