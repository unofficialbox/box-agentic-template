"""List Box and Salesforce CLI sessions, and start sign-in only when asked.

The list command is read-only. It prints aliases and status, and it removes
tokens, usernames, and org identifiers from CLI output before anything is
returned. Sign-in runs only through the authorize command.
"""
import argparse
import json
import re
import subprocess
import sys

SECRET_KEYS = {
    "accesstoken", "refreshtoken", "clientsecret", "password", "sfdxauthurl",
    "username", "userid", "orgid", "id", "login", "email",
}
ALIAS = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,40}")


def _redact_text(value):
    text = re.sub(r"(?i)(bearer|access[_ ]?token|refresh[_ ]?token)\s*[:=]\s*\S+", r"\1 [redacted]", value)
    return text[:240]


def _run(args):
    completed = subprocess.run(args, capture_output=True, text=True, timeout=30)
    return completed.returncode, completed.stdout, completed.stderr


def salesforce_sessions(payload):
    """Return alias and status rows from `sf org list --json`, without secrets."""
    result = payload.get("result", payload) if isinstance(payload, dict) else {}
    chosen = {}
    for kind in ("nonScratchOrgs", "sandboxes", "scratchOrgs", "devHubs", "other"):
        for org in result.get(kind) or []:
            if not isinstance(org, dict):
                continue
            status_text = str(org.get("connectedStatus") or "")
            row = {
                "platform": "salesforce",
                "kind": kind,
                "alias": org.get("alias") or "",
                "status": "connected" if status_text.startswith("Connected") else "expired",
                "instance_url": org.get("instanceUrl") or "",
                "default_username": bool(org.get("isDefaultUsername")),
                "default_devhub": bool(org.get("isDefaultDevHubUsername")),
            }
            key = (row["alias"], row["instance_url"])
            current = chosen.get(key)
            if current is None or (current["status"] != "connected" and row["status"] == "connected"):
                chosen[key] = row
    return list(chosen.values())


def box_session(code, stdout, stderr):
    """Classify one Box CLI identity check."""
    if code == 0:
        try:
            data = json.loads(stdout) if stdout.strip() else {}
        except json.JSONDecodeError:
            data = {}
        enterprise = data.get("enterprise") if isinstance(data, dict) and isinstance(data.get("enterprise"), dict) else {}
        name = data.get("name") if isinstance(data, dict) else ""
        return {
            "platform": "box",
            "status": "connected",
            "name": name or "Box user",
            "enterprise": enterprise.get("name") or "",
            "authorize": ["box", "login"],
        }
    detail = _redact_text(stderr or stdout or "Box CLI returned no session")
    expired = any(word in detail.lower() for word in ("expired", "invalid", "unauthorized", "reauthorize", "401"))
    return {
        "platform": "box",
        "status": "expired" if expired else "unavailable",
        "name": "",
        "enterprise": "",
        "detail": detail,
        "authorize": ["box", "login", "--reauthorize"] if expired else ["box", "login"],
    }


def list_connections(run=_run):
    """List Salesforce orgs and the Box CLI session. Does not open a browser."""
    salesforce = {"status": "unavailable", "sessions": [], "detail": "", "authorize": ["sf", "org", "login", "web", "--alias", "ALIAS"]}
    try:
        code, stdout, stderr = run(["sf", "org", "list", "--json"])
    except (OSError, subprocess.TimeoutExpired) as error:
        salesforce["detail"] = _redact_text(str(error))
    else:
        if code != 0:
            salesforce["detail"] = _redact_text(stderr or stdout or "Salesforce CLI could not list orgs")
        else:
            try:
                salesforce["sessions"] = salesforce_sessions(json.loads(stdout or "{}"))
                salesforce["status"] = "listed"
                salesforce["detail"] = ""
            except json.JSONDecodeError:
                salesforce["detail"] = "Salesforce CLI did not return JSON"
    box = {"platform": "box", "status": "missing", "name": "", "enterprise": "", "detail": "Box CLI is not installed", "authorize": ["box", "login"]}
    try:
        code, stdout, stderr = run(["box", "users:get", "me", "--json"])
    except (OSError, subprocess.TimeoutExpired) as error:
        box["detail"] = _redact_text(str(error))
        if "No such file" not in box["detail"] and "not found" not in box["detail"].lower():
            box["status"] = "unavailable"
    else:
        box = box_session(code, stdout, stderr)
    return {"salesforce": salesforce, "box": box, "selection_required": True}


def authorize_command(platform, alias=None, reauthorize=False):
    """Return the CLI sign-in command for the platform the user selected."""
    if platform == "salesforce":
        if not alias or not ALIAS.fullmatch(alias):
            raise ValueError("Choose a Salesforce alias using letters, numbers, hyphens, or underscores")
        return ["sf", "org", "login", "web", "--alias", alias]
    if platform == "box":
        command = ["box", "login"]
        if reauthorize:
            command.append("--reauthorize")
        return command
    raise ValueError("Platform must be box or salesforce")


def main(argv=None, run=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    sign_in = commands.add_parser("authorize")
    sign_in.add_argument("--platform", required=True, choices=["box", "salesforce"])
    sign_in.add_argument("--alias")
    sign_in.add_argument("--reauthorize", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            print(json.dumps(list_connections(run or _run), indent=2))
            return 0
        command = authorize_command(args.platform, alias=args.alias, reauthorize=args.reauthorize)
        completed = subprocess.run(command)
        return completed.returncode
    except (ValueError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
