# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Query the ERP *in place* (Lakehouse Federation → Azure SQL)
# MAGIC
# MAGIC The retailer's orders live in **Azure SQL** (`dbo.orders`, ~178K rows). Notebook 00 registered that database in
# MAGIC Unity Catalog as a **foreign catalog**. Queries are pushed down to SQL Server: nothing is copied until we decide to,
# MAGIC and access is governed by Unity Catalog (grants, lineage, audit).
# MAGIC
# MAGIC ```
# MAGIC Databricks serverless ──TDS 1433──▶ Azure SQL Database · dbo.orders (ERP)
# MAGIC      (firewall allows the published Azure Databricks serverless outbound IPs, see setup.sh)
# MAGIC ```

# COMMAND ----------

# MAGIC %run ./_config

# COMMAND ----------

# MAGIC %md ### 1 · Live ERP data with Databricks SQL
# MAGIC 👉 *Catalog Explorer → `<catalog>_erp` → `dbo` → `orders`. It looks like any other table.*

# COMMAND ----------

display(spark.sql(f"""
  SELECT CAST(transaction_date AS DATE) AS day, COUNT(*) AS orders,
         COUNT(DISTINCT user_id) AS customers, ROUND(SUM(amount), 0) AS revenue
  FROM `{FOREIGN_CATALOG}`.dbo.orders
  GROUP BY 1 ORDER BY 1"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ### 2 · The "it's live" moment 🎬
# MAGIC 1. In **Azure portal → your SQL database → Query editor** (login `c360admin`), a new order arrives:
# MAGIC    ```sql
# MAGIC    INSERT INTO dbo.orders (order_id, user_id, transaction_date, item_count, amount)
# MAGIC    SELECT TOP 1 NEWID(), user_id, SYSUTCDATETIME(), 3, 999.00 FROM dbo.orders WHERE user_id IS NOT NULL;
# MAGIC    ```
# MAGIC 2. Re-run the cell below. The $999 order is there immediately, because nothing was copied.

# COMMAND ----------

display(spark.sql(f"""
  SELECT order_id, user_id, transaction_date, item_count, amount, current_timestamp() AS queried_at
  FROM `{FOREIGN_CATALOG}`.dbo.orders ORDER BY transaction_date DESC LIMIT 5"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ### 3 · Land a governed snapshot in Delta
# MAGIC Federation is good for exploration and lookups. For heavy analytics we take one snapshot, so the pipeline
# MAGIC (notebook 02) doesn't put analytics load on the ERP.

# COMMAND ----------

spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.orders_raw
              COMMENT 'Snapshot of Azure SQL dbo.orders (ERP) via Lakehouse Federation'
              AS SELECT * FROM `{FOREIGN_CATALOG}`.dbo.orders""")
display(spark.sql(f"SELECT COUNT(*) AS orders, ROUND(SUM(amount), 0) AS revenue FROM {FQ}.orders_raw"))

# COMMAND ----------

# MAGIC %md
# MAGIC 👉 *Open `<catalog>.retail.orders_raw` → **Lineage**: upstream is the Azure SQL table.*
# MAGIC
# MAGIC **Next → notebook `02_run_c360_pipeline`.**
