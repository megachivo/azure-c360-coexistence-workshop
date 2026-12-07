"""STEP 2 · Load the demo data into your Azure estate (the dbdemos 'lakehouse-retail-c360' dataset).

  * ERP orders          -> Azure SQL  dbo.orders                     (~178K rows)
  * CRM customer export -> ADLS Gen2  landing/crm/users/*.json       (~69K customers)
  * App events          -> ADLS Gen2  landing/app/events/*.csv       (~178K events)

Data source: https://github.com/databricks-demos/dbdemos-dataset (retail/c360), the same data
dbdemos.install('lakehouse-retail-c360') uses. Downloaded at runtime into azure/.cache/.

Usage:
  python3 seed_c360.py --batch 1   # orders + FIRST HALF of the CRM/app files   (before the pipeline runs)
  python3 seed_c360.py --batch 2   # SECOND HALF of the CRM/app files only       (shows incremental ingestion)
  python3 seed_c360.py             # everything at once
"""
import argparse
import concurrent.futures as cf
import json
import time
import urllib.request
from datetime import datetime

from common import ADLS_EVENTS_PREFIX, ADLS_USERS_PREFIX, HERE, SQL_ORDERS_TABLE, landing_container, load_env, sql_connect

GITHUB_API = "https://api.github.com/repos/databricks-demos/dbdemos-dataset/contents/retail/c360/{}"
CACHE = HERE / ".cache" / "c360"


def download(source: str) -> list:
    dest = CACHE / source
    dest.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(GITHUB_API.format(source), headers={"User-Agent": "c360-workshop"})
    files = [f for f in json.load(urllib.request.urlopen(req, timeout=60))
             if f["type"] == "file" and not f["name"].startswith(("_", "."))]

    def fetch(f):
        p = dest / f["name"]
        if not p.exists() or p.stat().st_size != f["size"]:
            urllib.request.urlretrieve(f["download_url"], p)
        return p

    with cf.ThreadPoolExecutor(8) as ex:
        paths = sorted(ex.map(fetch, files))
    print(f"  {source:<7} {len(paths):>3} files  {sum(p.stat().st_size for p in paths) / 1e6:5.1f} MB")
    return paths


def half(paths, batch):
    n = len(paths) // 2
    return paths if batch == 0 else (paths[:n] if batch == 1 else paths[n:])


def upload_to_adls(env, paths, prefix):
    cc = landing_container(env)

    def up(p):
        with open(p, "rb") as fh:
            cc.upload_blob(prefix + p.name, fh, overwrite=True)

    with cf.ThreadPoolExecutor(8) as ex:
        list(ex.map(up, paths))
    print(f"  {len(paths):>3} files -> {env['STORAGE']}/landing/{prefix}")


def load_orders(env, paths):
    def to_dt(s):
        return datetime.strptime(s, "%m-%d-%Y %H:%M:%S") if s else None

    rows = []
    for p in paths:
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                o = json.loads(line)
                rows.append((o.get("id"), o.get("user_id"), to_dt(o.get("transaction_date")),
                             int(o["item_count"]) if o.get("item_count") is not None else None, o.get("amount")))
    conn = sql_connect(env)
    cur = conn.cursor()
    cur.execute(f"IF OBJECT_ID('{SQL_ORDERS_TABLE}') IS NOT NULL DROP TABLE {SQL_ORDERS_TABLE}")
    cur.execute(f"""CREATE TABLE {SQL_ORDERS_TABLE} (order_id NVARCHAR(36) NULL, user_id NVARCHAR(36) NULL,
                    transaction_date DATETIME2(0) NULL, item_count INT NULL, amount DECIMAL(10,2) NULL)""")
    conn.commit()
    t = time.time()
    conn.bulk_copy(SQL_ORDERS_TABLE, rows, batch_size=5000)   # TDS bulk copy: fast even on Basic tier
    cur.execute(f"CREATE INDEX ix_orders_user ON {SQL_ORDERS_TABLE}(user_id)")
    conn.commit()
    cur.execute(f"SELECT COUNT(*), SUM(amount) FROM {SQL_ORDERS_TABLE}")
    n, total = cur.fetchone()
    conn.close()
    print(f"  Azure SQL {SQL_ORDERS_TABLE}: {n:,} rows, revenue {total:,.0f} (loaded in {time.time() - t:.0f}s)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, choices=[0, 1, 2], default=0, help="0=all, 1=orders+first half, 2=second half")
    args = ap.parse_args()
    env = load_env()
    t0 = time.time()
    print("[1/3] Downloading the c360 dataset (github.com/databricks-demos/dbdemos-dataset)")
    data = {s: download(s) for s in ("users", "orders", "events")}
    print(f"[2/3] CRM users + app events -> ADLS Gen2 (batch {args.batch or 'all'})")
    upload_to_adls(env, half(data["users"], args.batch), ADLS_USERS_PREFIX)
    upload_to_adls(env, half(data["events"], args.batch), ADLS_EVENTS_PREFIX)
    if args.batch in (0, 1):
        print("[3/3] ERP orders -> Azure SQL")
        load_orders(env, data["orders"])
    else:
        print("[3/3] (batch 2: orders already loaded, skipping)")
    print(f"Done in {time.time() - t0:.0f}s.")


if __name__ == "__main__":
    main()
