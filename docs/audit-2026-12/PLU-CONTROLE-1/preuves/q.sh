#!/bin/bash
# usage: q.sh "SQL"  (local, lecture seule, timeout 60s)
PGOPTIONS="-c statement_timeout=60s -c default_transaction_read_only=on" psql -h localhost -U openclaw -d labuse -X -A -F'|' -P pager=off -c "$1"
