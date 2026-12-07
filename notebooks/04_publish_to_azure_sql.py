# Databricks notebook source
# MAGIC %md
# MAGIC # 04 · Hand the answer back to Azure (reverse ETL → Azure SQL)
# MAGIC
# MAGIC The CRM / marketing team already works in Azure SQL (apps, Power BI, Excel). We **write `retention_targets` into
# MAGIC their database** as `dbo.retention_targets`. They don't need to change anything: that's coexistence.

# COMMAND ----------

# MAGIC %pip install -q pymssql
# MAGIC %restart_python

# COMMAND ----------

# MAGIC %run ./_config

# COMMAND ----------

import pymssql

COLUMNS = [("user_id", "NVARCHAR(36)"), ("firstname", "NVARCHAR(100)"), ("lastname", "NVARCHAR(100)"),
           ("country", "NVARCHAR(20)"), ("canal", "NVARCHAR(20)"), ("order_count", "INT"),
           ("total_amount", "DECIMAL(12,2)"), ("days_since_last_activity", "INT"),
           ("churn_probability", "DECIMAL(6,4)"), ("offer_tier", "NVARCHAR(10)"), ("retention_message", "NVARCHAR(MAX)")]
cols = [c for c, _ in COLUMNS]
pdf = spark.table(f"{FQ}.retention_targets").select(*cols).toPandas()
pdf = pdf.astype(object).where(pdf.notna(), None)          # NaN → NULL
rows = [tuple(r) for r in pdf.itertuples(index=False)]
print(f"{len(rows)} retention targets to publish")

conn = pymssql.connect(server=SQL_HOST, user=SQL_USER, database=SQL_DB, port=1433, tds_version="7.4",
                       password=dbutils.secrets.get(SECRET_SCOPE, "sql_password"))
cur = conn.cursor()
cur.execute("IF OBJECT_ID('dbo.retention_targets') IS NOT NULL DROP TABLE dbo.retention_targets")
cur.execute(f"CREATE TABLE dbo.retention_targets ({', '.join(f'{c} {t}' for c, t in COLUMNS)}, "
            "loaded_at DATETIME2 DEFAULT SYSUTCDATETIME())")
batch = 2000 // len(cols)                                    # SQL Server: max 2100 parameters per statement
for i in range(0, len(rows), batch):
    chunk = rows[i:i + batch]
    values = ", ".join(["(" + ", ".join(["%s"] * len(cols)) + ")"] * len(chunk))
    cur.execute(f"INSERT INTO dbo.retention_targets ({', '.join(cols)}) VALUES {values}", tuple(v for r in chunk for v in r))
conn.commit()

cur.execute("SELECT COUNT(*), SUM(CASE WHEN retention_message IS NOT NULL THEN 1 ELSE 0 END) FROM dbo.retention_targets")
n, with_msg = cur.fetchone()
cur.execute("SELECT TOP 5 firstname, lastname, country, offer_tier, total_amount, retention_message "
            "FROM dbo.retention_targets WHERE retention_message IS NOT NULL ORDER BY total_amount DESC")
top = cur.fetchall()
conn.close()
print(f"✅ Azure SQL dbo.retention_targets: {n} rows ({with_msg} with an AI message)")
display(spark.createDataFrame([tuple(str(x) for x in r) for r in top],
        "firstname string, lastname string, country string, offer_tier string, total_amount string, retention_message string"))

# COMMAND ----------

# MAGIC %md
# MAGIC ### Check it from the Azure side
# MAGIC Azure portal → SQL database → **Query editor**:
# MAGIC ```sql
# MAGIC SELECT TOP 10 firstname, lastname, country, offer_tier, total_amount, retention_message
# MAGIC FROM dbo.retention_targets ORDER BY total_amount DESC;
# MAGIC ```
# MAGIC 🎉 **Workshop complete.** When you're done, run `99_cleanup`, then `./teardown.sh` in Cloud Shell.
