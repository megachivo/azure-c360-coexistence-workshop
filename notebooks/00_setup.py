# Databricks notebook source
# MAGIC %md
# MAGIC # 00 · Connect Databricks to your Azure estate (Unity Catalog setup, ~3 min)
# MAGIC
# MAGIC **Fill in the 6 widgets above** with the values `setup.sh` printed (re-print them any time with `./show_values.sh`),
# MAGIC then click **Run all**. This notebook creates:
# MAGIC
# MAGIC | # | Object | What it is for |
# MAGIC |---|---|---|
# MAGIC | 1 | Secret scope `<catalog>` | stores the Azure SQL password (never in code) |
# MAGIC | 2 | Storage credential `<catalog>_cred` | your **Access Connector** (managed identity). No keys! |
# MAGIC | 3 | External locations `<catalog>_landing`, `<catalog>_unity` | governed access to the ADLS containers |
# MAGIC | 4 | Catalog `<catalog>` + schema `retail` | where all workshop tables live (managed storage in **your** ADLS) |
# MAGIC | 5 | Connection + foreign catalog `<catalog>_erp` | **Lakehouse Federation** to Azure SQL (the ERP) |
# MAGIC
# MAGIC Requirements: serverless compute, plus permission to create storage credentials, external locations, connections and
# MAGIC catalogs. Workspace admins usually have these; otherwise ask a metastore admin. See README → Prerequisites.

# COMMAND ----------

dbutils.widgets.text("access_connector_id", "", "1. access_connector_id")
dbutils.widgets.text("storage_account", "", "2. storage_account")
dbutils.widgets.text("sql_host", "", "3. sql_host")
dbutils.widgets.text("sql_db", "retail_erp", "4. sql_db")
dbutils.widgets.text("sql_user", "c360admin", "5. sql_user")
dbutils.widgets.text("sql_password", "", "6. sql_password (blank on re-runs)")
dbutils.widgets.text("catalog", "", "(optional) catalog name")

# COMMAND ----------

import json, time
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
v = {k: dbutils.widgets.get(k).strip() for k in
     ["access_connector_id", "storage_account", "sql_host", "sql_db", "sql_user", "sql_password", "catalog"]}
missing = [k for k in ["access_connector_id", "storage_account", "sql_host"] if not v[k]]
assert not missing, f"Fill in the widgets first: {missing} (run ./show_values.sh in Cloud Shell)"

storage = v["storage_account"]
suffix = storage.replace("stc360", "") or storage[-6:]
CATALOG = v["catalog"] or f"c360_{suffix}"                  # unique per attendee (shared metastores!)
CRED, LOC_LANDING, LOC_UNITY = f"{CATALOG}_cred", f"{CATALOG}_landing", f"{CATALOG}_unity"
CONN, FOREIGN, SCOPE = f"{CATALOG}_sql_conn", f"{CATALOG}_erp", CATALOG
LANDING = f"abfss://landing@{storage}.dfs.core.windows.net"
UNITY = f"abfss://unity@{storage}.dfs.core.windows.net"
results = []
print("Catalog for this workshop:", CATALOG)

# COMMAND ----------

# MAGIC %md ### 1 · Secret scope with the Azure SQL password

# COMMAND ----------

if SCOPE not in [s.name for s in w.secrets.list_scopes()]:
    w.secrets.create_scope(scope=SCOPE)
if v["sql_password"]:
    w.secrets.put_secret(scope=SCOPE, key="sql_password", string_value=v["sql_password"])
else:  # re-run: keep the password stored the first time
    assert "sql_password" in [k.key for k in w.secrets.list_secrets(SCOPE)], "Fill in the sql_password widget."
results.append(("Secret scope", f"{SCOPE} (key sql_password)", "✅"))

# COMMAND ----------

# MAGIC %md ### 2 · Storage credential = your Access Connector (managed identity)

# COMMAND ----------

existing = [c["name"] for c in w.api_client.do("GET", "/api/2.1/unity-catalog/storage-credentials").get("storage_credentials", [])]
if CRED not in existing:
    w.api_client.do("POST", "/api/2.1/unity-catalog/storage-credentials", body={
        "name": CRED, "comment": "c360 workshop: Access Connector managed identity",
        "azure_managed_identity": {"access_connector_id": v["access_connector_id"]}})
results.append(("Storage credential", CRED, "✅"))

# COMMAND ----------

# MAGIC %md ### 3 · External locations on the ADLS containers
# MAGIC The role assignment from `setup.sh` can take a few minutes to become effective, so this cell retries.

# COMMAND ----------

def with_retry(fn, what, tries=10, wait=30):
    for i in range(1, tries + 1):
        try:
            return fn()
        except Exception as e:
            if i == tries:
                raise
            print(f"  {what}: not ready yet ({str(e)[:120]}…), retry {i}/{tries - 1} in {wait}s")
            time.sleep(wait)

for name, url in [(LOC_LANDING, LANDING + "/"), (LOC_UNITY, UNITY + "/")]:
    with_retry(lambda: spark.sql(f"CREATE EXTERNAL LOCATION IF NOT EXISTS `{name}` URL '{url}' "
                                 f"WITH (STORAGE CREDENTIAL `{CRED}`) COMMENT 'c360 workshop'"), name)
    results.append(("External location", f"{name} → {url}", "✅"))

n_files = len(with_retry(lambda: dbutils.fs.ls(f"{LANDING}/crm/users/"), "list ADLS"))
results.append(("ADLS read check", f"{n_files} CRM files in landing/crm/users", "✅" if n_files else "⚠️ run seed_c360.py --batch 1"))

# COMMAND ----------

# MAGIC %md ### 4 · Catalog (managed storage in your own ADLS) + schema

# COMMAND ----------

spark.sql(f"CREATE CATALOG IF NOT EXISTS `{CATALOG}` MANAGED LOCATION '{UNITY}/' COMMENT 'c360 coexistence workshop'")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{CATALOG}`.retail")
results.append(("Catalog + schema", f"{CATALOG}.retail", "✅"))

# COMMAND ----------

# MAGIC %md ### 5 · Lakehouse Federation to Azure SQL (password read from the secret)

# COMMAND ----------

spark.sql(f"""CREATE CONNECTION IF NOT EXISTS `{CONN}` TYPE sqlserver
  OPTIONS (host '{v["sql_host"]}', port '1433', user '{v["sql_user"]}', password secret('{SCOPE}', 'sql_password'))
  COMMENT 'Azure SQL Database: retail ERP'""")
spark.sql(f"CREATE FOREIGN CATALOG IF NOT EXISTS `{FOREIGN}` USING CONNECTION `{CONN}` OPTIONS (database '{v['sql_db']}')")
orders = with_retry(lambda: spark.sql(f"SELECT COUNT(*) AS n FROM `{FOREIGN}`.dbo.orders").first()["n"], "query Azure SQL", tries=4)
results.append(("Federation → Azure SQL", f"{FOREIGN}.dbo.orders = {orders:,} rows", "✅"))

# COMMAND ----------

# MAGIC %md ### 6 · Save the settings for the next notebooks

# COMMAND ----------

user = spark.sql("SELECT current_user()").first()[0]
cfg = {"catalog": CATALOG, "landing": LANDING, "foreign_catalog": FOREIGN, "secret_scope": SCOPE,
       "sql_host": v["sql_host"], "sql_db": v["sql_db"], "sql_user": v["sql_user"], "storage_account": storage}
with open(f"/Workspace/Users/{user}/.c360_workshop_config.json", "w") as f:
    json.dump(cfg, f, indent=2)
results.append(("Settings saved", f"/Workspace/Users/{user}/.c360_workshop_config.json", "✅"))
display(spark.createDataFrame(results, "step string, object string, status string"))

# COMMAND ----------

# MAGIC %md
# MAGIC ✅ **All green?** Open **Catalog Explorer**: you now see `<catalog>` (yours, empty for now) and `<catalog>_erp` (Azure SQL, live).
# MAGIC
# MAGIC **Next → notebook `01_federation_erp_orders`.**
