# Databricks notebook source
# MAGIC %md
# MAGIC # 04 · Hand the answer back to Azure (reverse ETL → Azure SQL)
# MAGIC
# MAGIC The CRM / marketing team already works in Azure SQL (apps, Power BI, Excel). We **write `retention_targets` into
# MAGIC their database** as `dbo.retention_targets` using Spark's built-in **`sqlserver`** data source. No drivers to
# MAGIC install, and the password comes from the secret scope. The team doesn't change anything: that's coexistence.

# COMMAND ----------

# MAGIC %run ./_config

# COMMAND ----------

from pyspark.sql import functions as F

sql_opts = {"host": SQL_HOST, "port": "1433", "database": SQL_DB, "user": SQL_USER,
            "password": dbutils.secrets.get(SECRET_SCOPE, "sql_password")}

targets = (spark.table(f"{FQ}.retention_targets")
           .select("user_id", "firstname", "lastname", "country", "canal",
                   F.col("order_count").cast("int"), F.col("total_amount").cast("decimal(12,2)"),
                   F.col("days_since_last_activity").cast("int"), F.col("churn_probability").cast("decimal(6,4)"),
                   "offer_tier", "retention_message", F.current_timestamp().alias("loaded_at")))

(targets.write.format("sqlserver").options(**sql_opts)
    .option("dbtable", "dbo.retention_targets")
    .option("createTableColumnTypes",
            "user_id NVARCHAR(36), firstname NVARCHAR(100), lastname NVARCHAR(100), country NVARCHAR(20), "
            "canal NVARCHAR(20), offer_tier NVARCHAR(10), retention_message NVARCHAR(MAX)")
    .mode("overwrite").save())
print(f"✅ wrote {targets.count()} rows to Azure SQL dbo.retention_targets")

# COMMAND ----------

# MAGIC %md ### Read it back from Azure SQL (proof that it landed in the ERP database)

# COMMAND ----------

display(spark.read.format("sqlserver").options(**sql_opts)
        .option("dbtable", "(SELECT TOP 5 firstname, lastname, country, offer_tier, total_amount, retention_message "
                           "FROM dbo.retention_targets WHERE retention_message IS NOT NULL ORDER BY total_amount DESC) t")
        .load())

# COMMAND ----------

# MAGIC %md
# MAGIC ### Check it from the Azure side too
# MAGIC Azure portal → your SQL database → **Query editor** (login `c360admin`):
# MAGIC ```sql
# MAGIC SELECT TOP 10 firstname, lastname, country, offer_tier, total_amount, retention_message
# MAGIC FROM dbo.retention_targets ORDER BY total_amount DESC;
# MAGIC ```
# MAGIC 🎉 **Workshop complete.** When you're done: run `99_cleanup`, then `./teardown.sh` in Cloud Shell.
