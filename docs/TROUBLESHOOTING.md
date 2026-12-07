# Troubleshooting

## Step 2 · `setup.sh`

**`Could not assign the role. You need Owner or User Access Administrator…`**
The Access Connector needs *Storage Blob Data Contributor* on the storage account, and only Owners / User Access
Administrators can grant roles. Ask a subscription Owner to run (values in `azure/.env`):
```bash
az role assignment create --assignee-object-id <connector principalId> --assignee-principal-type ServicePrincipal \
  --role "Storage Blob Data Contributor" --scope <storage account id>
```

**`RequestDisallowedByPolicy`**
Your organization's Azure Policy blocked something. The kit already tags every resource (`owner`, `purpose`) and never
creates `0.0.0.0` firewall rules. Read the policy name in the error and ask your Azure admin, or use another subscription.

**`No published serverless outbound IPs for region '…'`**
`LOCATION` must be an Azure region name like `eastus2`, `westeurope` or `brazilsouth` (no spaces, lowercase).

**The free offer message, then Basic tier**
That's expected when the subscription has already used the Azure SQL free offer, or doesn't support it.

## Step 3 · `seed_c360.py`

**`Login timeout` / `Client with IP address … is not allowed`**
The Cloud Shell IP changed (sessions restart). Allow the new one:
```bash
source .env && az sql server firewall-rule create -g $RG -s $SQL_SERVER -n this-shell \
  --start-ip-address $(curl -s https://api.ipify.org) --end-ip-address $(curl -s https://api.ipify.org)
```

**`ImportError: cannot import name 'BlobServiceClient'`**
The packages aren't installed: `pip install --user -r requirements.txt`.

## Step 5 · notebook `00_setup`

<a id="permission_denied-in-notebook-00"></a>
**`PERMISSION_DENIED` creating the storage credential / external location / connection / catalog**
Your user needs these metastore privileges. A metastore admin can run:
```sql
GRANT CREATE STORAGE CREDENTIAL, CREATE EXTERNAL LOCATION, CREATE CONNECTION, CREATE CATALOG
ON METASTORE TO `you@company.com`;
```

**External location cell keeps retrying with `403` / `AuthorizationPermissionMismatch`**
The role assignment from Step 2 can take a few minutes to take effect. The cell retries for up to 5 minutes. If it still
fails, check in the Azure portal: storage account → *Access control (IAM)* → *Role assignments* → the Access Connector
`ac-c360-…` must have **Storage Blob Data Contributor**.

**`Federation → Azure SQL` fails with a timeout or `Client with IP address … is not allowed`**
The SQL firewall doesn't allow your workspace's serverless IPs. The usual cause is that `LOCATION` in Step 2 wasn't your
**Databricks workspace** region. Fix it in Cloud Shell:
```bash
python3 allow_databricks_serverless.py <your-workspace-region>
```
Wait 1 minute and re-run notebook 00. (Leave `sql_password` blank on re-runs: it was saved the first time.)

**`ADLS read check · 0 CRM files`**
You skipped Step 3. Run `python3 seed_c360.py --batch 1`.

**Name already exists**
Names come from your storage account suffix, so they're unique. If you re-created the Azure side, run `99_cleanup`
first, or set the optional `catalog` widget to a new name.

## Step 7 · notebook `02_run_c360_pipeline`

**`Run notebook 01 first (creates orders_raw)`**: run notebook 01.

**`Pipeline update FAILED`**: click *Open the pipeline graph*. The failing table is red, and its event log shows the error.
Re-run with the widget **Full refresh = true** if you changed the SQL.

**Counts didn't grow after `--batch 2`**: make sure `seed_c360.py --batch 2` finished, then re-run the whole notebook
(not only the last cells).

## Step 8 · notebook `03_churn_ml_and_ai`

**`ai_query` endpoint not found**
The notebook uses `databricks-meta-llama-3-3-70b-instruct`. Check **Serving** (left menu) for the models available in your
region, and replace the name in the retention cell (any chat model works, for example `databricks-llama-4-maverick`).

**`ai_query` rate limit / quota**: wait a minute and re-run that cell.

## Step 9 · notebook `04_publish_to_azure_sql`

**Connection / firewall error**: same fix as *Federation → Azure SQL* above.

## Anything else
- **Notebook says "run notebook 00_setup first"**: the settings file `/Workspace/Users/<you>/.c360_workshop_config.json`
  is missing. Re-run 00 (leave the password blank if the secret already exists).
- **Serverless isn't offered as compute**: serverless must be enabled for the workspace (account console → *Feature enablement*).
