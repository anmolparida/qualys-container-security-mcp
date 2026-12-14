"""Ask Qualys which /vulnerability filter shapes it accepts. Runs inside the web container:

  sudo docker compose -f docker-compose.yml -f deploy/ec2/docker-compose.ec2.yml exec -T web python - < scripts/probe_vuln_filter.py

Prints only HTTP status, item count and the error message - no vulnerability data, no credentials.
"""
import httpx
from qualys_client import get

TESTS = [
    ("no filter", {}),
    ("severity:5", {"filter": "severity:5"}),
    ("threatIntel.cisaKnownExploitedVulns:true", {"filter": "threatIntel.cisaKnownExploitedVulns:true"}),
    ("threatIntel.activeAttacks:true", {"filter": "threatIntel.activeAttacks:true"}),
    ("vulnerabilities.threatIntel.activeAttacks:true", {"filter": "vulnerabilities.threatIntel.activeAttacks:true"}),
    ("vulnerability.threatIntel.activeAttacks:true", {"filter": "vulnerability.threatIntel.activeAttacks:true"}),
    ("threatIntel.activeAttacks:true and severity:5", {"filter": "threatIntel.activeAttacks:true and severity:5"}),
    ("no filter, sort=severity:desc", {"sort": "severity:desc"}),
    ("[images] vulnerabilities.threatIntel.activeAttacks:true", "/images"),
]

for name, params in TESTS:
    path = "/vulnerability"
    if isinstance(params, str):
        path, params = params, {"filter": name.split("] ", 1)[1]}
    try:
        d = get(path, {"pageSize": 1, **params})
        n = d.get("count", len(d.get("data", []))) if isinstance(d, dict) else len(d)
        print(f"OK   {name}  (count={n})")
    except httpx.HTTPStatusError as e:
        print(f"{e.response.status_code}  {name}  {e.response.text[:160]}")
    except Exception as e:
        print(f"ERR  {name}  {type(e).__name__}: {e}")
