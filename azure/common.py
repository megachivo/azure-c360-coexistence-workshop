"""Shared helpers for the Azure-side scripts: .env loader, Azure SQL and ADLS clients."""
import os
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
LANDING_CONTAINER = "landing"
ADLS_USERS_PREFIX = "crm/users/"     # CRM customer export (JSON)
ADLS_EVENTS_PREFIX = "app/events/"   # app clickstream events (CSV)
SQL_ORDERS_TABLE = "dbo.orders"      # ERP orders


def load_env() -> dict:
    env_file = HERE / ".env"
    if not env_file.exists():
        raise SystemExit(f"Missing {env_file}. Run ./setup.sh first.")
    vals = {}
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            vals[k.strip()] = v.strip().strip("'").strip('"')
    vals.update({k: os.environ[k] for k in vals if os.environ.get(k)})
    return vals


def sql_connect(env: dict):
    import pymssql  # pip install pymssql

    return pymssql.connect(server=env["SQL_HOST"], user=env["SQL_USER"], password=env["SQL_PASSWORD"],
                           database=env["SQL_DB"], port=1433, tds_version="7.4", login_timeout=30)


def landing_container(env: dict):
    from azure.storage.blob import BlobServiceClient  # pip install azure-storage-blob

    return BlobServiceClient.from_connection_string(env["STORAGE_CONN"]).get_container_client(LANDING_CONTAINER)
