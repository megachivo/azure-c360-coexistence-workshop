"""Allow Azure Databricks SERVERLESS compute through the Azure SQL firewall.

Serverless compute reaches non-storage Azure resources (like Azure SQL) from the outbound IP
ranges Databricks publishes at https://www.databricks.com/networking/v1/ip-ranges.json
(docs: "Configure a firewall for serverless compute access"). This script creates one Azure SQL
firewall rule per published CIDR for your workspace region.

Databricks updates these ranges periodically (up to every 30 days), so re-run it before each workshop.

Usage: RG=... SQL_SERVER=... python3 allow_databricks_serverless.py <region>     (e.g. eastus2)
       or simply: python3 allow_databricks_serverless.py <region>                 (reads azure/.env)
"""
import ipaddress
import json
import os
import pathlib
import subprocess
import sys
import urllib.request

URL = "https://www.databricks.com/networking/v1/ip-ranges.json"


def env_value(key):
    if os.environ.get(key):
        return os.environ[key]
    f = pathlib.Path(__file__).resolve().parent / ".env"
    for line in f.read_text().splitlines() if f.exists() else []:
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip("'\"")
    raise SystemExit(f"{key} not set (run setup.sh first)")


def main():
    region = (sys.argv[1] if len(sys.argv) > 1 else env_value("LOCATION")).lower().replace(" ", "")
    rg, server = env_value("RG"), env_value("SQL_SERVER")
    data = json.load(urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "c360-workshop"}), timeout=30))
    cidrs = sorted({c for p in data["prefixes"]
                    if p.get("platform") == "azure" and p.get("type") == "outbound"
                    and p.get("service") == "Databricks" and p.get("region", "").lower() == region
                    for c in p.get("ipv4Prefixes", [])})
    if not cidrs:
        raise SystemExit(f"No published serverless outbound IPs for region '{region}'. Check the region name.")
    print(f"    {len(cidrs)} published serverless outbound CIDRs for {region} (ip-ranges.json ts={data.get('timestampSeconds')})")
    for i, cidr in enumerate(cidrs, 1):
        net = ipaddress.ip_network(cidr)
        subprocess.run(["az", "sql", "server", "firewall-rule", "create", "-g", rg, "-s", server,
                        "-n", f"dbx-serverless-{i:02d}", "--start-ip-address", str(net[0]),
                        "--end-ip-address", str(net[-1]), "-o", "none"], check=True)
    print(f"    allowed {len(cidrs)} ranges on {server} (rules dbx-serverless-01..{len(cidrs):02d})")


if __name__ == "__main__":
    main()
