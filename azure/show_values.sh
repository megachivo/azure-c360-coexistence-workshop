#!/usr/bin/env bash
# Prints the values to paste into notebook 00_setup (widgets). Safe to re-run any time.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "${HERE}/.env"
cat <<EOF

=====================================================================
 Paste these into notebook 00_setup (widgets at the top):
   access_connector_id : ${ACCESS_CONNECTOR_ID}
   storage_account     : ${STORAGE}
   sql_host            : ${SQL_HOST}
   sql_db              : ${SQL_DB}
   sql_user            : ${SQL_USER}
   sql_password        : ${SQL_PASSWORD}
=====================================================================
EOF
