"""Shared Qualys Container Security tool registry.

This module is the single source of truth for tool definitions used by both the
MCP server and the backend agent. It contains:
  - Tool metadata (name, description, parameters)
  - A route builder that maps tool names to Qualys API paths and parameters

Both the FastMCP server and the Anthropic Bedrock agent import from here so the
tool surface stays consistent and changes only need to be made in one place.
"""

from typing import Callable, Any

ToolDef = dict[str, Any]
RouteBuilder = Callable[[dict[str, Any]], tuple[str, dict[str, Any]]]


def _path(path: str, fixed_params: dict[str, Any] | None = None, transform: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None = None) -> RouteBuilder:
    def build(inputs: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        params = {k: v for k, v in inputs.items() if v not in (None, "")}
        if fixed_params:
            params.update(fixed_params)
        if transform:
            params = transform(inputs, params)
        return path, params
    return build


_SEVERITY_NUM = {"CRITICAL": 5, "HIGH": 4, "MEDIUM": 3, "LOW": 2}


def _severity_filter(inputs: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    """CRITICAL/HIGH/... -> QQL `vulnerabilities.severity:<1-5>` (the API has no `severity` param)."""
    params = {k: v for k, v in params.items() if k != "severity"}
    sev = _SEVERITY_NUM.get(str(inputs.get("severity", "CRITICAL")).upper(), 5)
    return {**params, "filter": f"vulnerabilities.severity:{sev}"}


def _path_post(path: str) -> RouteBuilder:
    """Route builder for POST tools — passes all inputs as the request body."""
    def build(inputs: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        body = {k: v for k, v in inputs.items() if v not in (None, "")}
        return path, body
    build._method = "POST"
    return build


def _path_with_sha(path_template: str) -> RouteBuilder:
    def build(inputs: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        path = path_template.format(**inputs)
        params = {k: v for k, v in inputs.items() if k not in path_template and v not in (None, "")}
        return path, params
    return build


TOOLS: list[ToolDef] = [
    # Containers
    {
        "name": "list_containers",
        "description": "List containers in the Qualys account with optional filtering and sorting.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
            "sort": {"type": "string", "default": "created:desc"},
        },
        "route": _path("/containers"),
    },
    {
        "name": "get_container_details",
        "description": "Get full details of a specific container by its SHA.",
        "parameters": {"container_sha": {"type": "string"}},
        "route": _path_with_sha("/containers/{container_sha}"),
    },
    {
        "name": "get_container_vulns",
        "description": "Get vulnerability details for a specific container.",
        "parameters": {
            "container_sha": {"type": "string"},
            "filter": {"type": "string", "default": ""},
            "vuln_type": {"type": "string", "default": "ALL", "enum": ["ALL", "DETAILS", "SUMMARY"]},
        },
        "route": _path_with_sha("/containers/{container_sha}/vuln"),
    },
    {
        "name": "get_container_vuln_count",
        "description": "Get vulnerability count summary for a specific container.",
        "parameters": {"container_sha": {"type": "string"}},
        "route": _path_with_sha("/containers/{container_sha}/vuln/count"),
    },
    {
        "name": "get_container_software",
        "description": "List software installed on a specific container.",
        "parameters": {
            "container_sha": {"type": "string"},
            "filter": {"type": "string", "default": ""},
        },
        "route": _path_with_sha("/containers/{container_sha}/software"),
    },
    {
        "name": "get_container_compliance",
        "description": "Get policy compliance details for a specific container.",
        "parameters": {"container_sha": {"type": "string"}},
        "route": _path_with_sha("/containers/{container_sha}/compliance"),
    },
    {
        "name": "list_containers_bulk",
        "description": "Bulk list containers with pagination support.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "limit": {"type": "integer", "default": 50},
        },
        "route": _path("/containers/list"),
    },

    # Images
    {
        "name": "list_images",
        "description": "List container images in the Qualys account with optional filtering. To sort by TruRisk score use sort='riskScore:desc'.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
            "sort": {"type": "string", "default": "created:desc"},
        },
        "route": _path("/images"),
    },
    {
        "name": "get_image_details",
        "description": "Get full details of a specific image by its SHA.",
        "parameters": {"image_sha": {"type": "string"}},
        "route": _path_with_sha("/images/{image_sha}"),
    },
    {
        "name": "get_image_vulns",
        "description": "Get vulnerability details for a specific image.",
        "parameters": {
            "image_sha": {"type": "string"},
            "filter": {"type": "string", "default": ""},
            "vuln_type": {"type": "string", "default": "ALL", "enum": ["ALL", "DETAILS", "SUMMARY"]},
        },
        "route": _path_with_sha("/images/{image_sha}/vuln"),
    },
    {
        "name": "get_image_vuln_count",
        "description": "Get vulnerability count summary for a specific image.",
        "parameters": {"image_sha": {"type": "string"}},
        "route": _path_with_sha("/images/{image_sha}/vuln/count"),
    },
    {
        "name": "get_image_software",
        "description": "List software installed in a specific image.",
        "parameters": {
            "image_sha": {"type": "string"},
            "filter": {"type": "string", "default": ""},
        },
        "route": _path_with_sha("/images/{image_sha}/software"),
    },
    {
        "name": "get_image_compliance",
        "description": "Get policy compliance details for a specific image.",
        "parameters": {"image_sha": {"type": "string"}},
        "route": _path_with_sha("/images/{image_sha}/compliance"),
    },
    {
        "name": "get_image_secrets",
        "description": "Get detected secrets inside a SPECIFIC image by SHA.",
        "parameters": {"image_sha": {"type": "string"}},
        "route": _path_with_sha("/images/{image_sha}/secrets"),
    },
    {
        "name": "get_image_malware",
        "description": "Get detected malware inside a SPECIFIC image by SHA.",
        "parameters": {"image_sha": {"type": "string"}},
        "route": _path_with_sha("/images/{image_sha}/layers/malware"),
    },
    {
        "name": "get_image_association",
        "description": "Get container associations for a specific image.",
        "parameters": {"image_sha": {"type": "string"}},
        "route": _path_with_sha("/images/{image_sha}/association"),
    },
    {
        "name": "list_images_bulk",
        "description": "Bulk list images with pagination support.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "limit": {"type": "integer", "default": 50},
        },
        "route": _path("/images/list"),
    },
    {
        "name": "find_images_with_secrets",
        "description": "Find all images that have secrets detected (filter container.image.hasSecrets:true).",
        "parameters": {"page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."}},
        "route": _path("/images", {"filter": "container.image.hasSecrets:true", "sort": "created:desc"}),
    },
    {
        "name": "find_images_with_malware",
        "description": "Find all images that have malware detected (filter image.malware.count>0).",
        "parameters": {"page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."}},
        "route": _path("/images", {"filter": "image.malware.count>0", "sort": "created:desc"}),
    },
    {
        "name": "find_images_by_vuln_severity",
        "description": "Find images filtered by vulnerability severity.",
        "parameters": {
            "severity": {"type": "string", "enum": ["CRITICAL", "HIGH", "MEDIUM", "LOW"], "default": "CRITICAL"},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path(
            "/images",
            fixed_params={"sort": "created:desc"},
            transform=_severity_filter,
        ),
    },
    {
        "name": "find_containers_by_vuln_severity",
        "description": "Find containers filtered by vulnerability severity.",
        "parameters": {
            "severity": {"type": "string", "enum": ["CRITICAL", "HIGH", "MEDIUM", "LOW"], "default": "CRITICAL"},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path(
            "/containers",
            fixed_params={"sort": "created:desc"},
            transform=_severity_filter,
        ),
    },

    # Registries
    {
        "name": "list_registries",
        "description": "List all container registries configured in Qualys.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path("/registry"),
    },
    {
        "name": "create_registry",
        "description": "Create a new registry connector in Qualys CS. Supports V2_PRIVATE, DockerHub, AWS ECR, ACR, GCR, Harbor. Required fields: registryType, registryUri, registryName, credentialType. For BasicAuth: credential.username + credential.password. For TokenAuth: credential.username + credential.accessToken. For AWS ECR also provide aws.arn, aws.region, aws.accountType.",
        "parameters": {
            "registryType": {"type": "string", "description": "e.g. V2_PRIVATE, DockerHub, AWS_ECR, ACR, GCR, Harbor"},
            "registryUri": {"type": "string", "description": "Registry URL"},
            "registryName": {"type": "string", "description": "Display name for the registry"},
            "credentialType": {"type": "string", "description": "e.g. None, BasicAuth, TokenAuth"},
            "username": {"type": "string", "default": ""},
            "password": {"type": "string", "default": ""},
            "accessToken": {"type": "string", "default": ""},
            "dockerHubOrgName": {"type": "string", "default": ""},
        },
        "route": _path_post("/registry"),
    },
    {
        "name": "validate_registry",
        "description": "Validate registry connection parameters before creating a registry in Qualys CS.",
        "parameters": {
            "registryType": {"type": "string"},
            "registryUri": {"type": "string"},
            "registryName": {"type": "string"},
            "credentialType": {"type": "string"},
            "username": {"type": "string", "default": ""},
            "password": {"type": "string", "default": ""},
            "accessToken": {"type": "string", "default": ""},
        },
        "route": _path_post("/registry/validate"),
    },
    {
        "name": "get_registry_details",
        "description": "Get details of a specific registry.",
        "parameters": {"registry_id": {"type": "string"}},
        "route": _path_with_sha("/registry/{registry_id}"),
    },
    {
        "name": "get_registry_repositories",
        "description": "List repositories in a specific registry.",
        "parameters": {
            "registry_id": {"type": "string"},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path_with_sha("/registry/{registry_id}/repository"),
    },
    {
        "name": "get_registry_schedules",
        "description": "Get scan schedules for a specific registry.",
        "parameters": {"registry_id": {"type": "string"}},
        "route": _path_with_sha("/registry/{registry_id}/schedule"),
    },
    {
        "name": "get_registry_schedule_executions",
        "description": "Get execution history for a registry scan schedule.",
        "parameters": {"registry_id": {"type": "string"}, "schedule_id": {"type": "string"}},
        "route": _path_with_sha("/registry/{registry_id}/schedule/{schedule_id}/executions"),
    },

    # Sensors / K8s
    {
        "name": "list_sensors",
        "description": "List all sensors deployed in the environment.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path("/sensors"),
    },
    {
        "name": "get_sensor_details",
        "description": "Get details of a specific sensor.",
        "parameters": {"sensor_id": {"type": "string"}},
        "route": _path_with_sha("/sensors/{sensor_id}"),
    },
    {
        "name": "get_activation_keys",
        "description": "Get sensor activation keys.",
        "parameters": {},
        "route": _path("/activationkey"),
    },

    # Reports
    {
        "name": "list_reports",
        "description": "List generated reports in the Qualys account.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path("/reports"),
    },
    {
        "name": "get_scheduled_reports",
        "description": "List all scheduled reports.",
        "parameters": {},
        "route": _path("/reports/schedules"),
    },

    # K8s
    {
        "name": "list_k8s_clusters",
        "description": "List all Kubernetes clusters monitored by Qualys.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path("/k8sClusters"),
    },
    {
        "name": "get_k8s_cluster",
        "description": "Get details of a specific Kubernetes cluster.",
        "parameters": {"cluster_uid": {"type": "string"}},
        "route": _path_with_sha("/k8sClusters/{cluster_uid}"),
    },
    {
        "name": "list_k8s_pods",
        "description": "List Kubernetes pods across clusters.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path("/k8sResource/pod"),
    },
    {
        "name": "list_k8s_namespaces",
        "description": "List Kubernetes namespaces across clusters.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path("/k8sResource/namespace"),
    },
    {
        "name": "get_k8s_postures",
        "description": "Get Kubernetes security posture assessment results.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path("/k8s_postures/list"),
    },
    {
        "name": "get_k8s_posture_count",
        "description": "Get Kubernetes posture control count summary.",
        "parameters": {"filter": {"type": "string", "default": ""}},
        "route": _path("/k8s_postures/count"),
    },

    # Vulnerabilities / Controls / Exceptions
    {
        "name": "list_vulnerabilities",
        "description": "List vulnerabilities detected across the environment.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path("/vulnerability"),
    },
    {
        "name": "get_vulnerability_details",
        "description": "Get details of a specific vulnerability by UUID.",
        "parameters": {"vuln_uuid": {"type": "string"}},
        "route": _path_with_sha("/vulnerability/{vuln_uuid}"),
    },
    {
        "name": "list_controls",
        "description": "List security controls available in Qualys CS.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path("/controls"),
    },
    {
        "name": "get_control_details",
        "description": "Get details of a specific security control.",
        "parameters": {"control_id": {"type": "string"}},
        "route": _path_with_sha("/controls/{control_id}"),
    },
    {
        "name": "list_exceptions",
        "description": "List vulnerability exceptions configured in Qualys CS.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path("/exception"),
    },
    {
        "name": "get_exception_details",
        "description": "Get details of a specific vulnerability exception.",
        "parameters": {"exception_id": {"type": "string"}},
        "route": _path_with_sha("/exception/{exception_id}"),
    },
    {
        "name": "list_secret_detectors",
        "description": "List secret detection rules configured in Qualys CS.",
        "parameters": {
            "filter": {"type": "string", "default": ""},
            "page_number": {"type": "integer", "default": 1},
            "page_size": {"type": "integer", "default": 100, "description": "Records per call (default 100, up to 200). Prefer one large page; check `has_more`/`total` in the result before asking for more."},
        },
        "route": _path("/secretDetector"),
    },
    # Local helper (no Qualys call): the documented QQL tokens for building `filter`s.
    {
        "name": "lookup_qql_tokens",
        "description": (
            "Look up the exact Qualys QQL search tokens to use in a tool's `filter` parameter. "
            "Call this BEFORE writing a filter unless a verified example already covers it - never guess token names. "
            "resource: vulnerability (list_vulnerabilities, get_*_vulns), image (list_images), container (list_containers), "
            "software (get_*_software), sensor (list_sensors), registry (list_registries). "
            "query: keywords, e.g. 'kev', 'exploit', 'root', 'namespace', 'end of life'."
        ),
        "parameters": {
            "resource": {"type": "string", "default": "",
                         "enum": ["", "vulnerability", "image", "container", "software", "sensor", "registry"]},
            "query": {"type": "string", "default": "", "description": "Keywords describing what to filter on"},
        },
        "route": None,
        "local": True,
    },
]


def get_tool_metadata(name: str) -> ToolDef | None:
    return next((t for t in TOOLS if t["name"] == name), None)


def build_anthropic_tools() -> list[dict[str, Any]]:
    """Convert the shared registry into Anthropic Bedrock tool definitions."""
    return [
        {
            "name": t["name"],
            "description": t["description"],
            "input_schema": {
                "type": "object",
                "properties": t["parameters"],
                "required": [k for k, v in t["parameters"].items() if "default" not in v],
            },
        }
        for t in TOOLS
    ]


# Registry parameters use snake_case; the Qualys CS API expects camelCase.
API_PARAM_NAMES = {
    "vuln_type": "type",            # /images|containers/{sha}/vuln: ALL | SUMMARY | DETAILS
    "page_number": "pageNumber",
    "page_size": "pageSize",
    "pagination_query": "paginationQuery",
}


def get_tool_method(name: str) -> str:
    """HTTP method for a tool ("GET" unless the route was built with _path_post)."""
    tool = get_tool_metadata(name)
    if not tool:
        raise ValueError(f"Unknown tool: {name}")
    return getattr(tool["route"], "_method", "GET")


def run_local_tool(name: str, inputs: dict[str, Any]) -> dict[str, Any] | None:
    """Run a tool that needs no Qualys call. Returns None for normal (Qualys) tools."""
    tool = get_tool_metadata(name)
    if not tool or not tool.get("local"):
        return None
    if name == "lookup_qql_tokens":
        from shared import qql
        return qql.lookup(inputs.get("resource", ""), inputs.get("query", ""))
    raise ValueError(f"No local handler for {name}")


# Filters already rejected once: a repeat of the exact same call is let through,
# so the model can still use a valid token our catalog doesn't know yet.
_REJECTED_FILTERS: dict[tuple[str, str], float] = {}


def preflight_filter(name: str, inputs: dict[str, Any]) -> dict[str, Any] | None:
    """Check a tool's `filter` against the documented QQL tokens before calling Qualys.

    Returns an error payload for the model (and skips the Qualys call) when the
    filter uses unknown tokens; returns None when the call should go ahead.
    Disable with QQL_CHECK=off.
    """
    import os
    import time
    from shared import qql

    if os.environ.get("QQL_CHECK", "on").lower() == "off":
        return None
    flt = inputs.get("filter") or ""
    problem = qql.check_filter(name, flt)
    if not problem:
        return None
    key = (name, flt.strip())
    now = time.time()
    for k in [k for k, t in _REJECTED_FILTERS.items() if now - t > 600]:
        _REJECTED_FILTERS.pop(k, None)
    if key in _REJECTED_FILTERS:
        _REJECTED_FILTERS.pop(key, None)
        return None  # model insisted: let Qualys decide
    _REJECTED_FILTERS[key] = now
    return {
        "error": "unknown_qql_token",
        "message": (
            f"Not sent to Qualys: {', '.join(problem['unknown_tokens'])} is not a documented "
            f"{problem['resource']} search token. Use one of the suggestions (or call lookup_qql_tokens). "
            "If you are certain the token is valid, repeat the exact same call."
        ),
        "did_you_mean": problem["did_you_mean"],
    }


def build_route(name: str, inputs: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Build the Qualys API path and params (GET) or body (POST) for a tool call.

    Parameter names are translated to the Qualys API's camelCase names.
    """
    tool = get_tool_metadata(name)
    if not tool:
        raise ValueError(f"Unknown tool: {name}")
    path, params = tool["route"](inputs)
    return path, {API_PARAM_NAMES.get(k, k): v for k, v in params.items()}
