#!/usr/bin/env bash
# Deletes the whole workshop resource group created by setup.sh.
# Run notebooks/99_cleanup FIRST (it removes the Databricks objects that point at these resources).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "${HERE}/.env"
echo "About to DELETE resource group ${RG} (SQL server + database, storage account, access connector)."
read -r -p "Type the resource group name to confirm: " ans
[[ "$ans" == "$RG" ]] || { echo "Aborted."; exit 1; }
az group delete -n "$RG" --yes --no-wait
echo "Deletion started for ${RG}."
