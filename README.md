# Customer 360 on Azure with Databricks: Coexistence Workshop

Build a churn-prediction solution **on top of an existing Azure estate**, without moving or replacing anything.
You will connect **Azure Databricks (serverless)** to **Azure SQL** and **ADLS Gen2**, build the
[dbdemos *lakehouse-retail-c360*](https://notebooks.databricks.com/demos/lakehouse-retail-c360/index.html) pipeline,
predict churn, write retention offers with an LLM, and **send the results back to Azure SQL**.

⏱️ **About 60 minutes** · 💲 **A few USD** of Azure + Databricks usage (delete everything at the end)

---

## The story

A retailer already runs on Azure. Their data is split across three systems:

| Data | Lives in | Size |
|---|---|---|
| 🧾 Orders (ERP) | **Azure SQL Database** `dbo.orders` | ~178K rows |
| 👤 Customers (CRM export) | **ADLS Gen2** `landing/crm/users/*.json` | ~69K customers |
| 📱 App events (clickstream) | **ADLS Gen2** `landing/app/events/*.csv` | ~178K events |

Nobody can see churn coming, because no single system has the full picture. You'll fix that in four moves:

```mermaid
flowchart LR
  subgraph AZ["Your Azure subscription"]
    SQL[(Azure SQL<br/>dbo.orders)]
    ADLS[(ADLS Gen2<br/>landing/)]
    AC[Access Connector<br/>managed identity]
    OUT[(Azure SQL<br/>dbo.retention_targets)]
  end
  subgraph DBX["Azure Databricks · serverless · Unity Catalog"]
    FED["① Federation<br/>query in place"]
    AL["② Auto Loader<br/>Lakeflow pipeline"]
    ML["③ Churn model<br/>+ AI offers"]
    PUB["④ Publish back"]
  end
  SQL --> FED --> AL
  ADLS -- "via AC (no keys)" --> AL --> ML --> PUB --> OUT
```

1. **Query the ERP in place.** Lakehouse Federation reads Azure SQL directly, with nothing copied.
2. **Ingest the data lake.** Auto Loader reads new files from ADLS incrementally (bronze → silver → gold).
3. **Predict and personalize.** A churn model (MLflow + Unity Catalog), plus retention messages written by an LLM in each customer's language.
4. **Hand the answer back.** The results go to Azure SQL, where the CRM team, Power BI and their apps already work.

---

## ✅ Before you start (prerequisites)

| You need | How to check |
|---|---|
| An **Azure subscription** where you are **Owner** (or Contributor + User Access Administrator) | Azure portal → Subscriptions → *your sub* → Access control (IAM) → *View my access* |
| An **Azure Databricks workspace** (Premium) with **Unity Catalog** and **serverless compute** | In the workspace: *Catalog* appears in the left menu, and *New → Notebook* offers **Serverless** compute |
| In Databricks: **workspace admin**, plus permission to create *storage credentials, external locations, connections and catalogs* | Workspace admins on new Unity Catalog setups usually have this. If notebook 00 says `PERMISSION_DENIED`, ask a metastore admin to run the grant in [Troubleshooting](docs/TROUBLESHOOTING.md#permission_denied-in-notebook-00) |
| Your **workspace region** (for example `eastus2`, `westeurope`) | Azure portal → your Databricks workspace → **Overview → Location** |

> 💡 Everything runs in **Azure Cloud Shell** and your browser. Nothing to install on your laptop.

---

## Step 1 · Open Azure Cloud Shell and get the files (2 min)

1. In the [Azure portal](https://portal.azure.com) click the **Cloud Shell** icon `>_` (top bar) → choose **Bash**.
2. Run:
   ```bash
   git clone https://github.com/megachivo/azure-c360-coexistence-workshop.git
   cd azure-c360-coexistence-workshop/azure
   pip install --user -r requirements.txt
   ```

**✔ You should see** `Successfully installed …` (or `Requirement already satisfied`).

---

## Step 2 · Create the Azure estate (7 min)

Run `setup.sh` with **your Databricks workspace region**:

```bash
LOCATION=eastus2 ./setup.sh          # ← replace eastus2 with YOUR workspace region
```

It creates one resource group `rg-c360-workshop-<suffix>` containing:
Azure SQL server + database `retail_erp` · ADLS Gen2 storage with containers `landing` and `unity` ·
an **Access Connector** (managed identity) with *Storage Blob Data Contributor* on that storage ·
SQL firewall rules for Cloud Shell and for the **published Azure Databricks serverless IP ranges** of your region.

**✔ You should see**, at the end, a box like this. **Keep it open**: you'll paste these values in Step 5.
```
 Paste these into notebook 00_setup (widgets at the top):
   access_connector_id : /subscriptions/…/accessConnectors/ac-c360-xxxxxx
   storage_account     : stc360xxxxxx
   sql_host            : sql-c360-xxxxxx.database.windows.net
   sql_db              : retail_erp
   sql_user            : c360admin
   sql_password        : ••••••••
```
Lost it? Run `./show_values.sh` any time.

> The script uses the Azure SQL **free offer** when your subscription allows it. Otherwise it falls back to
> **Basic** tier (≈USD 5/month, prorated; you'll delete it at the end).

---

## Step 3 · Load the demo data (3 min)

```bash
python3 seed_c360.py --batch 1
```

It downloads the dbdemos c360 dataset, loads **orders into Azure SQL**, and puts the **first half** of the CRM and app
files into ADLS. You'll add the second half later to see incremental ingestion.

**✔ You should see**
```
   50 files -> stc360xxxxxx/landing/crm/users/
   10 files -> stc360xxxxxx/landing/app/events/
  Azure SQL dbo.orders: 178,061 rows, revenue 8,908,549
```

---

## Step 4 · Bring the notebooks into Databricks (1 min)

In your Databricks workspace: **Workspace → (your user folder) → Create → Git folder**
→ URL `https://github.com/megachivo/azure-c360-coexistence-workshop` → **Create Git folder**.

**✔ You should see** folders `notebooks/`, `pipeline/`, `azure/`, `docs/`.

---

## Step 5 · Connect Databricks to Azure: notebook `00_setup` (3 min)

1. Open `notebooks/00_setup` and attach **Serverless** compute (top right).
2. Paste the 6 values from Step 2 into the widgets at the top.
3. Click **Run all**.

This creates the Unity Catalog objects that govern access to *your* Azure resources: a **secret scope** (SQL password),
a **storage credential** (your Access Connector), **external locations** for both containers, a **catalog** `c360_<suffix>`
whose managed storage is in *your* ADLS, and a **foreign catalog** `c360_<suffix>_erp` for Azure SQL.

**✔ You should see** a table with 8 green rows ✅, including `ADLS read check · 50 CRM files` and
`Federation → Azure SQL · …dbo.orders = 178,061 rows`.
Open **Catalog** (left menu): you now have `c360_<suffix>` and `c360_<suffix>_erp`.

---

## Step 6 · Query the ERP in place: notebook `01_federation_erp_orders` (5 min)

**Run all.** You get daily revenue computed by Databricks SQL **directly on Azure SQL**.

🎬 **Try the live moment:** Azure portal → your SQL database `retail_erp` → **Query editor** (login `c360admin`,
password from Step 2) → run:
```sql
INSERT INTO dbo.orders (order_id, user_id, transaction_date, item_count, amount)
SELECT TOP 1 NEWID(), user_id, SYSUTCDATETIME(), 3, 999.00 FROM dbo.orders WHERE user_id IS NOT NULL;
```
Re-run the **"latest orders"** cell. Your $999 order appears immediately, because nothing was copied.

The last cell lands a governed **snapshot** `orders_raw` for the pipeline.
**✔ You should see** `orders = 178,061` (178,062 if you inserted the order).

---

## Step 7 · Build the Customer 360: notebook `02_run_c360_pipeline` (6 min)

1. **Run all.** The notebook **creates a Lakeflow pipeline** from `pipeline/transformations/*.sql` and runs it.
   Click **👉 Open the pipeline graph** to watch bronze → silver → gold.

   **✔ You should see** `churn_users_bronze ≈ 34,313`, `churn_app_events ≈ 89,021`, `churn_features ≈ 19,771`, and an
   expectations table where about **3.5K orders failed** `order_valid_id` / `order_valid_user_id`. Those bad rows were dropped automatically.

2. **Incremental ingestion.** New files arrive in the data lake. In **Cloud Shell**:
   ```bash
   python3 seed_c360.py --batch 2
   ```
   Then **re-run notebook 02**. Auto Loader picks up **only the new files**.

   **✔ You should see** `churn_users_bronze = 68,879`, `churn_app_events = 178,061`, `churn_features = 68,490`.

---

## Step 8 · Predict churn and write retention offers: notebook `03_churn_ml_and_ai` (5 min)

**Run all.** It trains a gradient-boosting churn model, logs it with **MLflow**, registers it in **Unity Catalog** as
`c360_<suffix>.retail.c360_churn_model@prod`, scores every customer, and picks the **500 most valuable customers at risk**.
For the top 20, `ai_query` asks an LLM to write a retention message **in the customer's language**.

**✔ You should see** messages like:
> *Bonjour John, nous vous remercions pour vos 10 commandes. En tant que membre VIP, bénéficiez de 25% de réduction…*
> *Hola Nancy, gracias por sus 8 pedidos. Como miembro VIP, disfruta de 25% de descuento…*

---

## Step 9 · Send the answer back to Azure: notebook `04_publish_to_azure_sql` (2 min)

**Run all.** It writes `retention_targets` into Azure SQL with Spark's built-in `sqlserver` connector.

**✔ You should see** `wrote 500 rows to Azure SQL dbo.retention_targets`. Then confirm it **from Azure** (Query editor):
```sql
SELECT TOP 10 firstname, lastname, country, offer_tier, total_amount, retention_message
FROM dbo.retention_targets ORDER BY total_amount DESC;
```
🎉 The CRM team's own database now says **who** is at risk, **what** to offer, and **what to say**.

---

## Step 10 · Clean up (2 min)

1. Databricks: run `notebooks/99_cleanup` (removes the pipeline, catalogs, connection, external locations, credential and secrets).
2. Cloud Shell: `./teardown.sh` → type the resource group name to confirm (deletes all Azure resources).

---

## How the pieces connect (and why it's secure)

| Link | Mechanism | Credentials |
|---|---|---|
| Databricks → ADLS | Unity Catalog **storage credential** backed by an **Access Connector** (managed identity) + external locations | none stored: Entra ID managed identity |
| Databricks → Azure SQL | **Lakehouse Federation** connection + `sqlserver` data source | password kept in a **Databricks secret scope** |
| Network: serverless → Azure SQL | SQL firewall allows the **published Azure Databricks serverless outbound IPs** for your region ([ip-ranges.json](https://www.databricks.com/networking/v1/ip-ranges.json), [docs](https://learn.microsoft.com/azure/databricks/security/network/serverless-network-security/serverless-firewall)) | re-run `python3 allow_databricks_serverless.py <region>` before each workshop; Databricks updates the ranges periodically |

**Taking it to production:** Entra ID / OAuth for the SQL connection · Key Vault-backed secret scopes ·
**NCC private endpoints** to Azure SQL and ADLS (no public endpoints) · **Lakeflow Connect for SQL Server** (CDC) instead of
snapshots · ADLS behind a network security perimeter · jobs/DABs to schedule the pipeline and model.

## Repository layout

```
azure/                         ← run in Azure Cloud Shell
  setup.sh                     Step 2: create the Azure estate
  seed_c360.py                 Step 3 / 7: load demo data (--batch 1 | 2)
  show_values.sh               re-print the values for notebook 00
  allow_databricks_serverless.py  SQL firewall ← published serverless IPs (called by setup.sh)
  teardown.sh                  Step 10: delete the Azure resources
  templates/                   ARM templates (SQL server, Access Connector)
notebooks/                     ← run in Databricks (serverless)
  00_setup … 04_publish_to_azure_sql, 99_cleanup, _config (helper)
pipeline/transformations/      Lakeflow SQL (bronze / silver / gold), adapted from dbdemos c360
docs/
  PRESENTER_GUIDE.md           run of show for instructors
  TROUBLESHOOTING.md           common errors and fixes
```

**Stuck?** See **[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)**.

## Credits & license
Dataset and pipeline logic adapted from [dbdemos](https://github.com/databricks-demos/dbdemos-notebooks)
`lakehouse-retail-c360`, © Databricks, Inc., under the DB license (for use with Databricks Services). The dataset is
downloaded at setup time from [databricks-demos/dbdemos-dataset](https://github.com/databricks-demos/dbdemos-dataset) and is not redistributed here.
