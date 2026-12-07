-- =============================================================================
-- BRONZE: raw data from the Azure estate, ingested incrementally.
-- Adapted from dbdemos 'lakehouse-retail-c360' (c) Databricks, Inc. (DB license).
-- Pipeline configuration (set by notebook 02):
--   c360.landing        abfss://landing@<storage>.dfs.core.windows.net   (ADLS Gen2, via a UC external location)
--   c360.orders_source  <catalog>.retail.orders_raw                     (Azure SQL snapshot, notebook 01)
-- =============================================================================

-- App events (CSV) landing in ADLS Gen2 (app/events/), read in place with Auto Loader.
-- Only NEW files are processed on each update (seed_c360.py --batch 2 to see it).
CREATE OR REFRESH STREAMING TABLE churn_app_events (
  CONSTRAINT correct_schema EXPECT (_rescued_data IS NULL)
)
COMMENT "Application events and sessions (source: ADLS Gen2 app/events)"
AS SELECT * FROM STREAM read_files('${c360.landing}/app/events', format => 'csv', header => true, inferColumnTypes => true);

-- CRM customer export (JSON) landing in ADLS Gen2 (crm/users/).
CREATE OR REFRESH STREAMING TABLE churn_users_bronze (
  CONSTRAINT correct_schema EXPECT (_rescued_data IS NULL)
)
COMMENT "Raw CRM users (source: ADLS Gen2 crm/users), ingested incrementally with Auto Loader"
AS SELECT * FROM STREAM read_files('${c360.landing}/crm/users', format => 'json', inferColumnTypes => true);

-- ERP orders from Azure SQL (Lakehouse Federation snapshot from notebook 01).
CREATE OR REFRESH MATERIALIZED VIEW churn_orders_bronze
COMMENT "Raw ERP orders (source: Azure SQL dbo.orders)"
AS SELECT * FROM ${c360.orders_source};
