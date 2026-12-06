#!/bin/bash
# usage: p.sh "SQL"  (prod, SELECT seulement, timeout 60s, transaction en lecture seule)
SQL="$1"
ssh -o ConnectTimeout=15 labuse-vps 'U=$(sudo -n sh -c "set -a; . /etc/labuse/labuse.env; set +a; echo \$LABUSE_DATABASE_URL" | sed "s/+psycopg//"); PGOPTIONS="-c statement_timeout=60s -c default_transaction_read_only=on" psql "$U" -X -A -F"|" -P pager=off -f -' <<<"$SQL"
