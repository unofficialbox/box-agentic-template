"""Validate required Box/Salesforce authorities and their cross-system mapping."""
import json
import re

# Optional managed-package namespace, then a standard name or a custom __c name.
# Rejects path characters, spaces, and empty segments.
SALESFORCE_API_NAME = re.compile(
    r"(?:[A-Za-z][A-Za-z0-9]*__)?"
    r"[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*"
    r"(?:__c)?"
)


def require_salesforce_api_name(name):
    """Accept a standard or custom Salesforce object or field API name.

    Args:
        name: Candidate API name from a platform blueprint.

    Returns:
        The same name when it is a safe Salesforce identifier.

    Raises:
        ValueError: The name is not a standard or custom Salesforce API name.
    """
    if not isinstance(name, str) or SALESFORCE_API_NAME.fullmatch(name) is None:
        raise ValueError("Invalid Salesforce API name")
    return name


def is_custom_api_name(name):
    """Return whether a Salesforce API name is custom metadata ending in __c.

    Args:
        name: Candidate API name.

    Returns:
        True when the name is a custom object or custom field identifier.
    """
    return isinstance(name, str) and name.endswith("__c") and SALESFORCE_API_NAME.fullmatch(name) is not None


def validate_platforms(root):
    """Validate platform roles, the live-connection requirement, and Salesforce names.

    Args:
        root: Project root containing config/platforms.json and config/project.json.

    Returns:
        The parsed platform blueprint.

    Raises:
        ValueError: A required platform, connection, role, or API name is invalid.
    """
    config = json.loads((root / "config/platforms.json").read_text())
    project = json.loads((root / "config/project.json").read_text())
    if config.get("required_platforms") != ["box", "salesforce"] or project.get("required_platforms") != ["box", "salesforce"]:
        raise ValueError("Both Box and Salesforce are required")
    if project.get("required_connections") != ["box", "salesforce"]:
        raise ValueError("A live Box and Salesforce connection is required")
    if project.get("mode") != "mock":
        raise ValueError("Runtime mode stays mock until a live adapter is implemented and verified")
    if project.get("system_of_record") != "Salesforce":
        raise ValueError("Salesforce must own structured records")
    if config["box"]["role"] != "governed_content" or config["salesforce"]["role"] != "structured_record":
        raise ValueError("Box/Salesforce authority roles disagree")
    sf = config["salesforce"]
    for name in [sf["object_api_name"], sf["external_id_field"], sf["folder_id_field"], sf["status_field"],
                 sf["version_field"], *sf["field_mapping"].values()]:
        require_salesforce_api_name(name)
    if config["box"]["folder_binding"] != "salesforce." + sf["folder_id_field"]:
        raise ValueError("Box scope must resolve from the Salesforce folder field")
    tools = json.loads((root / "config/tools.json").read_text())["tools"]
    if set(config["tool_authorities"]) != {t["name"] for t in tools}:
        raise ValueError("Every tool needs a platform authority")
    for owners in config["tool_authorities"].values():
        if not owners or len(set(owners)) != len(owners) or set(owners) - {"box", "salesforce"}:
            raise ValueError("Invalid tool platform authority")
    required_owners = {"get_record": {"salesforce"}, "propose_update": {"salesforce"},
                       "search_documents": {"box"}, "analyze_document": {"box"},
                       "verify_generated_document": {"box", "salesforce"}}
    for name, owners in required_owners.items():
        if set(config["tool_authorities"].get(name, [])) != owners:
            raise ValueError("Tool ownership must preserve Box/Salesforce authority boundaries")
    for tool in tools:
        if "changes" in tool["inputSchema"]["properties"]:
            fields = tool["inputSchema"]["properties"]["changes"]["properties"]
            if set(fields) - sf["field_mapping"].keys():
                raise ValueError("Proposed fields need Salesforce field mappings")
    return config
