# Databricks notebook source
# MAGIC %md
# MAGIC # 99 · Cleanup (Databricks side)
# MAGIC Removes everything the workshop created in Databricks: pipeline, catalog (tables + model), foreign catalog,
# MAGIC connection, external locations, storage credential, secret scope and the saved settings.
# MAGIC **Then** run `./teardown.sh` in Cloud Shell to delete the Azure resources.

# COMMAND ----------

# MAGIC %run ./_config

# COMMAND ----------

from databricks.sdk import WorkspaceClient
w = WorkspaceClient()

for p in w.pipelines.list_pipelines(filter=f"name LIKE 'c360 coexistence - {CATALOG}'"):
    w.pipelines.delete(p.pipeline_id)
    print("deleted pipeline", p.pipeline_id)

for stmt in [f"DROP CATALOG IF EXISTS `{FOREIGN_CATALOG}` CASCADE",
             f"DROP CONNECTION IF EXISTS `{CATALOG}_sql_conn`",
             f"DROP CATALOG IF EXISTS `{CATALOG}` CASCADE",
             f"DROP EXTERNAL LOCATION IF EXISTS `{CATALOG}_landing` FORCE",
             f"DROP EXTERNAL LOCATION IF EXISTS `{CATALOG}_unity` FORCE",
             f"DROP STORAGE CREDENTIAL IF EXISTS `{CATALOG}_cred` FORCE"]:
    spark.sql(stmt)
    print("ok:", stmt)

if SECRET_SCOPE in [s.name for s in w.secrets.list_scopes()]:
    w.secrets.delete_scope(SECRET_SCOPE)
    print("deleted secret scope", SECRET_SCOPE)

import os
os.remove(CONFIG_PATH)
print("removed", CONFIG_PATH, "\n✅ Databricks side clean. Now run ./teardown.sh in Cloud Shell.")
