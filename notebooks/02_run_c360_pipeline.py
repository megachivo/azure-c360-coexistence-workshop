# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Customer 360 pipeline (Lakeflow Spark Declarative Pipelines)
# MAGIC
# MAGIC The medallion pipeline from `dbdemos lakehouse-retail-c360`, reading straight from the Azure estate:
# MAGIC
# MAGIC | Layer | Table | Source |
# MAGIC |---|---|---|
# MAGIC | Bronze | `churn_users_bronze` | CRM JSON in **ADLS** `landing/crm/users/` (Auto Loader, incremental) |
# MAGIC | Bronze | `churn_app_events` | App events CSV in **ADLS** `landing/app/events/` (Auto Loader, incremental) |
# MAGIC | Bronze | `churn_orders_bronze` | ERP orders from **Azure SQL** (snapshot `orders_raw`, notebook 01) |
# MAGIC | Silver | `churn_users`, `churn_orders` | cleaned, anonymized; expectations drop bad rows |
# MAGIC | Gold | `churn_features` | one row per customer: CRM + ERP + app activity |
# MAGIC
# MAGIC This notebook **creates the pipeline** (first run) or updates it, then runs it. The SQL is in `../pipeline/transformations/`.

# COMMAND ----------

# MAGIC %run ./_config

# COMMAND ----------

dbutils.widgets.dropdown("full_refresh", "false", ["false", "true"], "Full refresh")

# COMMAND ----------

import time, os
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
PIPELINE_NAME = f"c360 coexistence - {CATALOG}"
nb_path = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
repo_root = nb_path.rsplit("/notebooks/", 1)[0]
repo_root = repo_root if repo_root.startswith("/Workspace") else "/Workspace" + repo_root
sql_dir = f"{repo_root}/pipeline/transformations"
assert spark.catalog.tableExists(f"{CATALOG}.{SCHEMA}.orders_raw"), "Run notebook 01 first (creates orders_raw)."

files = sorted(f for f in os.listdir(sql_dir) if f.endswith(".sql"))
spec = {
    "name": PIPELINE_NAME, "catalog": CATALOG, "schema": SCHEMA,
    "serverless": True, "development": True, "continuous": False, "channel": "CURRENT",
    "root_path": f"{repo_root}/pipeline",
    "libraries": [{"file": {"path": f"{sql_dir}/{f}"}} for f in files],
    "configuration": {"c360.landing": LANDING, "c360.orders_source": f"`{CATALOG}`.{SCHEMA}.orders_raw"},
}
existing = [p for p in w.pipelines.list_pipelines(filter=f"name LIKE '{PIPELINE_NAME}'") if p.name == PIPELINE_NAME]
if existing:
    pipeline_id = existing[0].pipeline_id
    w.api_client.do("PUT", f"/api/2.0/pipelines/{pipeline_id}", body={**spec, "id": pipeline_id})
    print("Updated pipeline", pipeline_id)
else:
    pipeline_id = w.api_client.do("POST", "/api/2.0/pipelines", body=spec)["pipeline_id"]
    print("Created pipeline", pipeline_id)
displayHTML(f'<a href="{w.config.host.rstrip("/")}/pipelines/{pipeline_id}" target="_blank">👉 Open the pipeline graph</a>')

# COMMAND ----------

# MAGIC %md ### Run it (≈1-2 min). Open the graph link above while it runs.

# COMMAND ----------

full_refresh = dbutils.widgets.get("full_refresh") == "true"
update_id = w.api_client.do("POST", f"/api/2.0/pipelines/{pipeline_id}/updates", body={"full_refresh": full_refresh})["update_id"]
t0 = time.time()
while True:
    st = w.api_client.do("GET", f"/api/2.0/pipelines/{pipeline_id}/updates/{update_id}")["update"]["state"]
    if st in ("COMPLETED", "FAILED", "CANCELED"):
        break
    time.sleep(10)
print(f"Update {st} in {time.time() - t0:.0f}s")
assert st == "COMPLETED", f"Pipeline update {st}. Open the pipeline graph for details."

# COMMAND ----------

# MAGIC %md ### What landed + data quality

# COMMAND ----------

tables = ["churn_users_bronze", "churn_app_events", "churn_orders_bronze", "churn_users", "churn_orders", "churn_features"]
display(spark.sql(" UNION ALL ".join(f"SELECT '{t}' AS table, COUNT(*) AS rows FROM {FQ}.{t}" for t in tables)))

# COMMAND ----------

display(spark.sql(f"""
  SELECT origin.flow_name AS flow, e.name AS expectation, SUM(e.passed_records) AS passed, SUM(e.failed_records) AS failed
  FROM event_log('{pipeline_id}'),
       LATERAL explode(from_json(details:flow_progress.data_quality.expectations,
                       'array<struct<name:string,dataset:string,passed_records:long,failed_records:long>>')) AS t(e)
  WHERE event_type = 'flow_progress' AND origin.update_id = '{update_id}'
    AND details:flow_progress.data_quality.expectations IS NOT NULL
  GROUP BY ALL ORDER BY flow"""))

# COMMAND ----------

# MAGIC %md
# MAGIC **Incremental ingestion:** in Cloud Shell run `python3 seed_c360.py --batch 2` (new CRM + app files land in ADLS),
# MAGIC then **re-run this notebook**. Auto Loader reads **only the new files**: bronze goes from ~34K to ~69K customers.
# MAGIC
# MAGIC **Next → notebook `03_churn_ml_and_ai`.**
