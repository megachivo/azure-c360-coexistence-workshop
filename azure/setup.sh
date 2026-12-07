#!/usr/bin/env bash
# =============================================================================
# STEP 1 · Build the "existing Azure estate" for the workshop (≈6-8 min)
#
# Creates, in ONE resource group (so cleanup is one command):
#   1. Azure SQL server + database "retail_erp"           -> the retailer's ERP
#   2. ADLS Gen2 storage account with containers:
#        landing/  (CRM exports + app events land here)
#        unity/    (managed storage for your Unity Catalog catalog)
#   3. Access Connector for Azure Databricks (managed identity) with
#      "Storage Blob Data Contributor" on the storage account
#   4. SQL firewall rules: this shell + Azure Databricks SERVERLESS outbound IPs
#      for your workspace region (published at databricks.com/networking/v1/ip-ranges.json)
#   5. azure/.env with every value the workshop needs
#
# Usage (Azure Cloud Shell, Bash):
#   ./setup.sh                                  # region eastus2
#   LOCATION=westeurope ./setup.sh              # use YOUR Databricks workspace region
#   FREE_LIMIT=false ./setup.sh                 # skip the Azure SQL free offer (Basic tier, ~USD 5/month)
# =============================================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${HERE}/.env"

LOCATION="${LOCATION:-eastus2}"                 # must match your Azure Databricks workspace region
FREE_LIMIT="${FREE_LIMIT:-true}"
# random suffix (python, not `tr </dev/urandom | head`: that pipe dies on SIGPIPE under pipefail)
SUFFIX="${SUFFIX:-$(python3 -c 'import secrets,string;print("".join(secrets.choice(string.ascii_lowercase+string.digits) for _ in range(6)))')}"
RG="rg-c360-workshop-${SUFFIX}"
SQL_SERVER="sql-c360-${SUFFIX}"
SQL_DB="retail_erp"
SQL_USER="c360admin"
SQL_PASSWORD="${SQL_PASSWORD:-C3$(python3 -c 'import secrets,string;print("".join(secrets.choice(string.ascii_letters+string.digits) for _ in range(18)))')7!}"
STORAGE="stc360${SUFFIX}"
CONNECTOR="ac-c360-${SUFFIX}"
OWNER="${OWNER:-$(az account show --query user.name -o tsv)}"
TAGS=(purpose=c360-coexistence-workshop "owner=${OWNER}")       # many orgs require an owner tag
TAGS_JSON="{\"purpose\":\"c360-coexistence-workshop\",\"owner\":\"${OWNER}\"}"

echo "==> Subscription: $(az account show --query name -o tsv)"
echo "==> Region: ${LOCATION}   Suffix: ${SUFFIX}"

echo "==> [1/7] Resource group ${RG}"
az group create -n "$RG" -l "$LOCATION" --tags "${TAGS[@]}" -o none

echo "==> [2/7] Azure SQL server ${SQL_SERVER}"
# ARM template because `az sql server create` cannot set tags
az deployment group create -g "$RG" -n "sqlserver-${SUFFIX}" --template-file "${HERE}/templates/sqlserver.json" \
  --parameters serverName="$SQL_SERVER" location="$LOCATION" adminUser="$SQL_USER" \
               adminPassword="$SQL_PASSWORD" tags="$TAGS_JSON" -o none
az sql server conn-policy update -g "$RG" -s "$SQL_SERVER" --connection-type Proxy -o none   # only TCP 1433 needed

echo "==> [3/7] Database ${SQL_DB}"
DB_TIER="existing"
create_basic_db() {
  az sql db create -g "$RG" -s "$SQL_SERVER" -n "$SQL_DB" --edition Basic \
    --backup-storage-redundancy Local --tags "${TAGS[@]}" -o none
  DB_TIER="Basic (~USD 5/month while it exists)"
}
if az sql db show -g "$RG" -s "$SQL_SERVER" -n "$SQL_DB" -o none 2>/dev/null; then
  echo "    database already exists, skipping"
elif [[ "$FREE_LIMIT" == "true" ]] && az sql db create -g "$RG" -s "$SQL_SERVER" -n "$SQL_DB" \
       --edition GeneralPurpose --compute-model Serverless --family Gen5 --capacity 2 \
       --use-free-limit --free-limit-exhaustion-behavior AutoPause \
       --backup-storage-redundancy Local --tags "${TAGS[@]}" -o none 2>/dev/null; then
  DB_TIER="Free offer (serverless, auto-pause)"
else
  [[ "$FREE_LIMIT" == "true" ]] && echo "    -> free offer not available in this subscription; using Basic tier"
  create_basic_db
fi
echo "    tier: ${DB_TIER}"

echo "==> [4/7] ADLS Gen2 storage ${STORAGE} (containers: landing, unity)"
az storage account create -g "$RG" -n "$STORAGE" -l "$LOCATION" --sku Standard_LRS --kind StorageV2 --hns true \
  --min-tls-version TLS1_2 --allow-blob-public-access false --tags "${TAGS[@]}" -o none
STORAGE_ID="$(az storage account show -g "$RG" -n "$STORAGE" --query id -o tsv)"
STORAGE_CONN="$(az storage account show-connection-string -g "$RG" -n "$STORAGE" --query connectionString -o tsv)"
for c in landing unity; do az storage container create -n "$c" --connection-string "$STORAGE_CONN" -o none; done

echo "==> [5/7] Access Connector ${CONNECTOR} + Storage Blob Data Contributor"
OUT="$(az deployment group create -g "$RG" -n "connector-${SUFFIX}" --template-file "${HERE}/templates/access_connector.json" \
        --parameters name="$CONNECTOR" location="$LOCATION" tags="$TAGS_JSON" --query properties.outputs -o json)"
CONNECTOR_ID="$(echo "$OUT" | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"]["value"])')"
CONNECTOR_PRINCIPAL="$(echo "$OUT" | python3 -c 'import json,sys;print(json.load(sys.stdin)["principalId"]["value"])')"
for i in 1 2 3 4 5 6; do   # the new identity can take a minute to appear in Entra ID
  if az role assignment create --assignee-object-id "$CONNECTOR_PRINCIPAL" --assignee-principal-type ServicePrincipal \
       --role "Storage Blob Data Contributor" --scope "$STORAGE_ID" -o none 2>/dev/null; then
    echo "    role assigned"; break
  fi
  echo "    waiting for the managed identity to propagate (${i}/6)…"; sleep 20
  [[ $i == 6 ]] && { echo "!! Could not assign the role. You need Owner or User Access Administrator on the subscription/RG."; exit 1; }
done

echo "==> [6/7] SQL firewall: this shell + Azure Databricks serverless (${LOCATION})"
MY_IP="$(curl -s https://api.ipify.org || true)"
if [[ -n "$MY_IP" ]]; then
  az sql server firewall-rule create -g "$RG" -s "$SQL_SERVER" -n this-shell \
    --start-ip-address "$MY_IP" --end-ip-address "$MY_IP" -o none
  echo "    allowed this shell: ${MY_IP}"
fi
RG="$RG" SQL_SERVER="$SQL_SERVER" python3 "${HERE}/allow_databricks_serverless.py" "$LOCATION"

echo "==> [7/7] Writing ${ENV_FILE}"
umask 077
cat > "$ENV_FILE" <<EOF
# Generated by setup.sh on $(date -u +%Y-%m-%dT%H:%M:%SZ). Contains secrets: do not commit.
RG=${RG}
LOCATION=${LOCATION}
SQL_SERVER=${SQL_SERVER}
SQL_HOST=${SQL_SERVER}.database.windows.net
SQL_DB=${SQL_DB}
SQL_USER=${SQL_USER}
SQL_PASSWORD='${SQL_PASSWORD}'
STORAGE=${STORAGE}
STORAGE_CONN='${STORAGE_CONN}'
ACCESS_CONNECTOR_ID=${CONNECTOR_ID}
EOF

"${HERE}/show_values.sh"
cat <<EOF
 Azure SQL tier: ${DB_TIER}
 NEXT: python3 seed_c360.py --batch 1      (loads the demo data, ~3 min)
 Cleanup when done: ./teardown.sh          (deletes ${RG})
EOF
