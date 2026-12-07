# Presenter guide (60-min instructor-led session)

Attendees follow the README in their **own** Azure subscription and Databricks workspace while you drive on screen.
The long-running steps (setup, seed, pipeline) are timed so you can talk while they run.

## The day before
- [ ] Run the whole README yourself end to end (≈25 min wall clock). Keep your environment up as the **fallback screen**.
- [ ] Re-run `python3 allow_databricks_serverless.py <region>` (Databricks updates the published IPs periodically).
- [ ] Send attendees the **prerequisites** table from the README. The #1 blocker is not being **Owner** on the subscription,
      which the role assignment needs. The #2 blocker is missing metastore privileges (see TROUBLESHOOTING).
- [ ] Check the LLM endpoint exists in the attendees' region: **Serving → `databricks-meta-llama-3-3-70b-instruct`**.

## Run of show

| Time | Attendees do | You say / show |
|---|---|---|
| 0:00–0:05 | — | **The story** (README diagram): ERP in Azure SQL, CRM + app files in ADLS, nobody sees churn coming. "We won't move or replace anything. We'll connect to what's there." |
| 0:05–0:15 | **Steps 1–2**: Cloud Shell, clone, `setup.sh` (7 min) | While it runs: what each resource is. **Access Connector** = a managed identity, so no storage keys anywhere. **Firewall** = only the *published* Databricks serverless IP ranges for the region, no `0.0.0.0`. |
| 0:15–0:19 | **Step 3**: `seed_c360.py --batch 1` (3 min) · **Step 4**: Git folder | Show the data in the portal: `dbo.orders` in the Query editor, files in the storage browser. |
| 0:19–0:24 | **Step 5**: notebook 00 | Walk through the green table: secret scope → storage credential → external locations → catalog with managed storage in *their* ADLS → foreign catalog. Then Catalog Explorer. |
| 0:24–0:31 | **Step 6**: notebook 01 + live INSERT | 🎬 Do the INSERT on screen. "Databricks SQL, pushed down to Azure SQL. Governed by Unity Catalog, nothing copied." Show **Lineage** on `orders_raw`. |
| 0:31–0:40 | **Step 7**: notebook 02, `--batch 2`, re-run 02 | Open the **pipeline graph**. Bronze from ADLS via Auto Loader, silver with **expectations** (≈7K bad orders dropped), gold `churn_features`. Re-run: "only the new files." |
| 0:40–0:48 | **Step 8**: notebook 03 | MLflow run + model in Unity Catalog (`@prod`). Revenue at risk by channel. Read one French and one Spanish message aloud. |
| 0:48–0:53 | **Step 9**: notebook 04 + Query editor | "The CRM team's database now has who to call, what to offer and what to say. Their Power BI and apps don't change." |
| 0:53–0:58 | — | **Taking it to production** (README section): NCC private endpoints, Entra ID / OAuth connections, Lakeflow Connect SQL Server CDC, network security perimeter for ADLS, schedule with Jobs / DABs. |
| 0:58–1:00 | **Step 10**: cleanup (or keep it to explore) | Remind them `teardown.sh` stops the Azure SQL cost. |

## If attendees fall behind
- **Setup failed on policy / permissions**: let them watch your screen and do it later. The README is self-contained.
- **Pipeline takes long**: serverless pipelines start in about 1 minute. Keep talking through the SQL in `pipeline/transformations/`.
- **Someone's Federation fails**: almost always a region mismatch in Step 2 → `python3 allow_databricks_serverless.py <workspace-region>`.

## Optional add-ons (if time allows)
- **Genie space** on `churn_predictions` + `churn_features`: *"Which channel has the most revenue at risk?"*
- **AI/BI dashboard** on `churn_predictions`.
- Show the **query profile** of a federated query (pushdown to SQL Server).
