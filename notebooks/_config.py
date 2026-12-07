# Databricks notebook source
# MAGIC %md
# MAGIC Helper loaded by the other notebooks with `%run ./_config`. **Don't run it on its own.**
# MAGIC It reads the settings that `00_setup` saved, so you only type them once.

# COMMAND ----------

import json, os

_user = spark.sql("SELECT current_user()").first()[0]
CONFIG_PATH = f"/Workspace/Users/{_user}/.c360_workshop_config.json"
if not os.path.exists(CONFIG_PATH):
    raise Exception("Workshop not configured yet: run notebook 00_setup first.")
cfg = json.load(open(CONFIG_PATH))

CATALOG         = cfg["catalog"]            # your workshop catalog (managed storage in YOUR ADLS)
SCHEMA          = "retail"
FQ              = f"`{CATALOG}`.{SCHEMA}"   # fully-qualified schema, e.g. `c360_ab12cd`.retail
LANDING         = cfg["landing"]            # abfss://landing@<storage>.dfs.core.windows.net
FOREIGN_CATALOG = cfg["foreign_catalog"]    # Azure SQL (ERP) through Lakehouse Federation
SECRET_SCOPE    = cfg["secret_scope"]
SQL_HOST, SQL_DB, SQL_USER = cfg["sql_host"], cfg["sql_db"], cfg["sql_user"]
print(f"catalog={CATALOG}  landing={LANDING}  erp={FOREIGN_CATALOG}")
