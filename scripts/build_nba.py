"""Render a Next Best Action starter from config, without a model or network.

The reference template leaves the option off. When a confirmed storyboard selects
Next Best Action, the match formula stays in ``config/salesforce/nba.json``. This
script copies that data into metadata and a recommendation record file. It does
not deploy, insert records, or call the Connect API.
"""
import argparse
from html import escape
import json
from pathlib import Path
import re
from box_agentic.platforms import require_salesforce_api_name

ROOT = Path(__file__).resolve().parents[1]
TARGET = Path("salesforce-project/force-app/main/default")
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,40}")
# A picklist comparison such as StageName = "Discover" is invalid. Use ISPICKVAL.
PICKLIST_EQUALS = re.compile(r"StageName\s*!?=")
PAGE_COMPONENT = "runtime_communities_nba:builderNbaWidget"


def _text(value: object, label: str, limit: int = 255) -> str:
    """Return a single-line label that is safe to store and display.

    Args:
        value: Candidate text from the Next Best Action config.
        label: Field name used in the error message.
        limit: Maximum accepted length.

    Returns:
        The stripped text.

    Raises:
        ValueError: The value is blank, too long, or contains a credential
            or a line break.
    """
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\n" in value:
        raise ValueError(f"Invalid Next Best Action {label}")
    if "login_token" in value.lower():
        raise ValueError("Next Best Action text must not include login_token")
    return value.strip()


def _formula(value: object) -> str:
    """Accept a match formula and reject a picklist compared with equals.

    Args:
        value: Match formula from one recommendation.

    Returns:
        The stripped formula.

    Raises:
        ValueError: The formula is empty, or it compares StageName with ``=``.
    """
    formula = _text(value, "match formula", limit=1000)
    if PICKLIST_EQUALS.search(formula):
        raise ValueError(
            'A picklist such as StageName cannot use =. Use ISPICKVAL($Record.StageName, "Value")'
        )
    return formula


def validate_nba(data: object) -> dict:
    """Validate the Next Best Action config, including when it is disabled.

    Args:
        data: Parsed ``config/salesforce/nba.json``.

    Returns:
        The same mapping when it is valid.

    Raises:
        ValueError: A required field is missing or unsafe. A picklist formula
            that uses ``=`` is one of those failures.
    """
    if not isinstance(data, dict) or not isinstance(data.get("enabled"), bool):
        raise ValueError("Next Best Action config requires a boolean enabled flag")
    _text(data.get("label"), "label", 80)
    _text(data.get("description"), "description")
    if not isinstance(data.get("developer_name"), str) or NAME.fullmatch(data["developer_name"]) is None:
        raise ValueError("Invalid Next Best Action developer name")
    require_salesforce_api_name(data.get("context_object"))
    max_results = data.get("max_results")
    if not isinstance(max_results, int) or isinstance(max_results, bool) or not 1 <= max_results <= 25:
        raise ValueError("Next Best Action max_results must be an integer from 1 to 25")
    items = data.get("recommendations")
    if not isinstance(items, list) or not items:
        raise ValueError("Next Best Action needs at least one recommendation")
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Each recommendation must be an object")
        name = item.get("name")
        if not isinstance(name, str) or NAME.fullmatch(name) is None or name in seen:
            raise ValueError("Each recommendation needs a unique API name")
        seen.add(name)
        _text(item.get("description"), "recommendation description")
        _text(item.get("acceptance_label"), "acceptance label", 80)
        _text(item.get("rejection_label"), "rejection label", 80)
        _formula(item.get("match_formula"))
    return data


def load(root: Path = ROOT) -> dict | None:
    """Load the Next Best Action config.

    Args:
        root: Project root that contains ``config/salesforce/nba.json``.

    Returns:
        The config when Next Best Action is enabled, otherwise None.

    Raises:
        ValueError: The config is not valid.
    """
    data = validate_nba(json.loads((root / "config/salesforce/nba.json").read_text()))
    return data if data["enabled"] else None


def _flow(api: str, item: dict) -> str:
    """Build one active autolaunched flow that only receives recordId.

    The Start element has a connector. A flow without one fails deploy with
    "nothing is connected to the Start element." The assignment is a no-op so
    the starter stays connected until the accept work for this one item replaces it.

    Args:
        api: Salesforce API version from the object blueprint.
        item: One validated recommendation.

    Returns:
        Flow metadata XML.
    """
    label = escape(item["description"])
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Flow xmlns="http://soap.sforce.com/2006/04/metadata">
    <apiVersion>{escape(api)}</apiVersion>
    <assignments>
        <name>Acknowledge</name>
        <label>Acknowledge</label>
        <locationX>176</locationX>
        <locationY>134</locationY>
        <assignmentItems>
            <assignToReference>recordId</assignToReference>
            <operator>Assign</operator>
            <value>
                <elementReference>recordId</elementReference>
            </value>
        </assignmentItems>
    </assignments>
    <description>Accept {label}. This flow receives recordId only, so it cannot tell another recommendation apart.</description>
    <environments>Default</environments>
    <interviewLabel>{label} {{!$Flow.CurrentDateTime}}</interviewLabel>
    <label>{label}</label>
    <processMetadataValues>
        <name>BuilderType</name>
        <value>
            <stringValue>LightningFlowBuilder</stringValue>
        </value>
    </processMetadataValues>
    <processType>AutoLaunchedFlow</processType>
    <start>
        <locationX>50</locationX>
        <locationY>0</locationY>
        <connector>
            <targetReference>Acknowledge</targetReference>
        </connector>
    </start>
    <status>Active</status>
    <variables>
        <name>recordId</name>
        <dataType>String</dataType>
        <isCollection>false</isCollection>
        <isInput>true</isInput>
        <isOutput>false</isOutput>
    </variables>
</Flow>
"""


def _strategy(data: dict) -> str:
    """Build strategy metadata that loads the Recommendation object.

    Args:
        data: Validated Next Best Action config.

    Returns:
        RecommendationStrategy metadata XML.
    """
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<RecommendationStrategy xmlns="http://soap.sforce.com/2006/04/metadata">
    <contextRecordType>{escape(data["context_object"])}</contextRecordType>
    <description>{escape(data["description"])} Eligibility formulas stay on the recommendation records.</description>
    <masterLabel>{escape(data["label"])}</masterLabel>
    <recommendationLimit>
        <label>Limit</label>
        <limit>{data["max_results"]}</limit>
        <name>Limit_Results</name>
    </recommendationLimit>
    <recommendationLoad>
        <label>Load recommendations</label>
        <name>Load_Recommendations</name>
        <object>Recommendation</object>
    </recommendationLoad>
</RecommendationStrategy>
"""


def _page(data: dict) -> str:
    """Build a record page that hosts the Next Best Action component.

    Args:
        data: Validated Next Best Action config.

    Returns:
        FlexiPage metadata XML.
    """
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<FlexiPage xmlns="http://soap.sforce.com/2006/04/metadata">
    <flexiPageRegions>
        <itemInstances>
            <componentInstance>
                <componentName>{PAGE_COMPONENT}</componentName>
                <identifier>runtime_communities_nba_builderNbaWidget</identifier>
            </componentInstance>
        </itemInstances>
        <name>main</name>
        <type>Region</type>
    </flexiPageRegions>
    <masterLabel>{escape(data["label"])}</masterLabel>
    <sobjectType>{escape(data["context_object"])}</sobjectType>
    <template>
        <name>flexipage:recordHomeSingleColTemplateDesktop</name>
    </template>
    <type>RecordPage</type>
</FlexiPage>
"""


def _records(data: dict, api: str) -> str:
    """Copy each recommendation, including its match formula, into record data.

    Args:
        data: Validated Next Best Action config.
        api: Salesforce API version used in the documented Connect path.

    Returns:
        JSON text for the recommendation records. This is data, not metadata.
    """
    payload = {
        "strategy": data["developer_name"],
        "contextObject": data["context_object"],
        "maxResults": data["max_results"],
        "connectApi": {
            "method": "POST",
            "path": f"/services/data/v{api}/connect/recommendation-strategies/{data['developer_name']}/recommendations",
            "body": ["contextRecordId", "maxResults"],
            "itemName": "target.name",
            "getReturns": "METHOD_NOT_ALLOWED",
        },
        "recommendations": [
            {
                "Name": item["name"],
                "Description": item["description"],
                "ActionReference": item["name"],
                "AcceptanceLabel": item["acceptance_label"],
                "RejectionLabel": item["rejection_label"],
                "matchFormula": item["match_formula"],
            }
            for item in data["recommendations"]
        ],
    }
    return json.dumps(payload, indent=2) + "\n"


def render(root: Path = ROOT) -> dict[str, str]:
    """Render Next Best Action files, or nothing when the option is off.

    Args:
        root: Project root.

    Returns:
        A mapping of project-relative paths to file contents. Empty when
        ``enabled`` is false.

    Raises:
        ValueError: The config is not valid.
    """
    data = load(root)
    if data is None:
        return {}
    api = str(json.loads((root / "config/salesforce/object.json").read_text())["api_version"])
    name = data["developer_name"]
    files = {
        (TARGET / "recommendationStrategies" / f"{name}.recommendationStrategy-meta.xml").as_posix(): _strategy(data),
        (TARGET / "flexipages" / f"{name}.flexipage-meta.xml").as_posix(): _page(data),
        f"salesforce-project/nba/{name}.recommendations.json": _records(data, api),
    }
    for item in data["recommendations"]:
        files[(TARGET / "flows" / f"{item['name']}.flow-meta.xml").as_posix()] = _flow(api, item)
    return files


def build(root: Path = ROOT, *, check: bool = False) -> list[str]:
    """Write rendered Next Best Action files, or report drift.

    Args:
        root: Project root.
        check: When true, leave files untouched and return paths that differ.

    Returns:
        Relative paths that were missing or different. Empty when the option
        is off or the files already match.

    Raises:
        ValueError: The config is not valid, or an output path is a symlink.
    """
    root = Path(root)
    generated = render(root)
    drift: list[str] = []
    for rel, content in generated.items():
        path = root / rel
        if path.is_symlink() or any(p.is_symlink() for p in path.parents if p.is_relative_to(root)):
            raise ValueError("Next Best Action output must not be a symlink")
        if not path.exists() or path.read_text() != content:
            drift.append(rel)
            if not check:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
    return drift


def main() -> None:
    """Write or check the Next Best Action starter for this project."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if load(ROOT) is None:
        print("Next Best Action is off (config/salesforce/nba.json enabled: false)")
        raise SystemExit(0)
    drift = build(check=args.check)
    if args.check and drift:
        raise SystemExit("Stale Next Best Action source: " + ", ".join(drift))
    print("Next Best Action metadata matches" if args.check else "Built Next Best Action strategy, flows, and recommendation data")


if __name__ == "__main__":
    main()
