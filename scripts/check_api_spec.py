#!/usr/bin/env python3
"""Check every Qualys tool in shared/tool_registry.py against the CS API spec.

For each tool it verifies that the endpoint (method + path) exists and that every
query parameter we send is one the API accepts. Run it after editing tools:

    pip install pyyaml
    python3 scripts/check_api_spec.py                       # uses private/csapi-swagger-v1.3.yaml
    python3 scripts/check_api_spec.py path/to/spec.yaml
    python3 scripts/check_api_spec.py --coverage            # also list API endpoints no tool covers

The spec is internal to Qualys, so it lives in the git-ignored private/ folder.
Exit code 1 if any tool doesn't match (handy for CI / pre-commit).
"""
from __future__ import annotations

import os
import re
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

try:
    import yaml
except ImportError:
    sys.exit("pip install pyyaml")

from shared.tool_registry import TOOLS, build_route, get_tool_method  # noqa: E402

DEFAULT_SPEC = os.path.join(ROOT, "private", "csapi-swagger-v1.3.yaml")
METHODS = ("get", "post", "put", "delete", "patch")


def norm(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path.rstrip("/"))


def load_spec(path: str) -> dict:
    spec = yaml.safe_load(open(path, encoding="utf-8"))
    comps = spec.get("components", {}).get("parameters", {})
    index = {}
    for p, item in spec["paths"].items():
        shared = item.get("parameters", [])
        for m, op in item.items():
            if m not in METHODS:
                continue
            params = {}
            for prm in shared + op.get("parameters", []):
                if "$ref" in prm:
                    prm = comps.get(prm["$ref"].split("/")[-1], {})
                params[prm.get("name")] = prm.get("in")
            index[(norm(p), m.upper())] = {"path": p, "params": params,
                                           "tag": (op.get("tags") or ["?"])[0],
                                           "summary": op.get("summary", "")}
    return index


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    spec_path = args[0] if args else DEFAULT_SPEC
    if not os.path.exists(spec_path):
        print(f"Spec not found: {spec_path}\nPut the CS API swagger YAML there (it's git-ignored).")
        return 2
    index = load_spec(spec_path)

    problems, covered, ok = [], set(), 0
    for t in TOOLS:
        if t.get("local"):
            continue
        defaults = {k: v["default"] for k, v in t["parameters"].items() if "default" in v}
        required = {k: "{" + k + "}" for k, v in t["parameters"].items() if "default" not in v}
        path, params = build_route(t["name"], {**defaults, **required})
        method = get_tool_method(t["name"])
        key = (norm(path), method)
        covered.add(key)
        hit = index.get(key)
        if not hit:
            problems.append(f"{t['name']}: {method} {path} is not in the API spec")
            continue
        if method == "GET":
            unknown = sorted(p for p in params if p not in hit["params"])
            if unknown:
                allowed = sorted(k for k, v in hit["params"].items() if v == "query")
                problems.append(f"{t['name']}: sends {unknown} to {hit['path']}; API accepts {allowed}")
                continue
        ok += 1

    total = ok + len(problems)
    print(f"{ok}/{total} Qualys tools match the API spec ({os.path.basename(spec_path)})")
    for p in problems:
        print("  ✗ " + p)

    if "--coverage" in sys.argv:
        gaps = defaultdict(list)
        for (p, m), info in index.items():
            if m == "GET" and (p, m) not in covered:
                gaps[info["tag"]].append(f"{info['path']}  - {info['summary']}")
        print(f"\nRead-only endpoints with no tool yet: {sum(len(v) for v in gaps.values())}")
        for tag in sorted(gaps):
            print(f"  [{tag}]")
            for line in sorted(gaps[tag]):
                print("    " + line)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
