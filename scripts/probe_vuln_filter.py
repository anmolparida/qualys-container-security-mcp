"""Ask Qualys which /vulnerability request shapes it accepts. Runs inside the web container:

  sudo docker compose -f docker-compose.yml -f deploy/ec2/docker-compose.ec2.yml exec -T web python - < scripts/probe_vuln_filter.py

Prints only HTTP status, item count and the error message - no vulnerability data, no credentials.
"""
import httpx
from qualys_client import get

V = "/vulnerability"
TESTS = [
    # 1. which page size / sort does the bare endpoint accept?
    (V, {}),
    (V, {"pageSize": 10}),
    (V, {"pageSize": 50}),
    (V, {"pageSize": 10, "sort": "qid:desc"}),
    (V, {"pageSize": 10, "sort": "severity:desc"}),
    (V, {"pageSize": 10, "sort": "lastFound:desc"}),
    (V, {"pageSize": 10, "sort": "firstFound:desc"}),
    (V, {"pageSize": 10, "containerFilter": "state:RUNNING"}),
    (V, {"pageSize": 10, "filter": "severity:5", "sort": "qid:desc"}),
    (V, {"pageSize": 10, "filter": "threatIntel.activeAttacks:true", "sort": "qid:desc"}),
    # 2. do the other endpoints accept threatIntel filters? (fallback route)
    ("/images", {"pageSize": 10, "filter": "vulnerabilities.threatIntel.activeAttacks:true"}),
    ("/images", {"pageSize": 10, "filter": "vulnerabilities.severity:5"}),
    ("/containers", {"pageSize": 10, "filter": "vulnerabilities.threatIntel.activeAttacks:true"}),
]

for path, params in TESTS:
    label = f"{path} {params}"
    try:
        d = get(path, params)
        n = d.get("count", len(d.get("data", []))) if isinstance(d, dict) else len(d)
        print(f"OK   {label}  count={n}")
    except httpx.HTTPStatusError as e:
        print(f"{e.response.status_code}  {label}  {e.response.text[:90]}")
    except Exception as e:
        print(f"ERR  {label}  {type(e).__name__}: {e}")
