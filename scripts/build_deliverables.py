"""Render a use-case definition into portable demo materials, without a model or network."""
import argparse
from html import escape
import json
from pathlib import Path
import re
import textwrap
from urllib.parse import parse_qsl, unquote, urlsplit
from jsonschema import Draft202012Validator
from box_agentic.platforms import validate_platforms
from box_agentic.intake import require_ready
from box_agentic.brand import lint, load_brand, visible_text

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("process.mmd", "process.svg", "storyboard.md", "storyboard.html", "solution-brief.md", "demo-runbook.md", "tool-matrix.md", "acceptance.md")


def load(root):
    if (root / "config/intake.local.json").exists():
        require_ready(root, root / "config/intake.local.json")
    validate_platforms(root)
    usecase = json.loads((root / "config/use-case.json").read_text())
    schema = json.loads((root / "config/use-case.schema.json").read_text())
    Draft202012Validator(schema).validate(usecase)
    tools = json.loads((root / "config/tools.json").read_text())["tools"]
    names = {t["name"] for t in tools}
    ids = [step["id"] for step in usecase["steps"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Process step IDs must be unique")
    if any(step["tool"] is not None and step["tool"] not in names for step in usecase["steps"]):
        raise ValueError("Process references a tool outside the registry")
    fixture = json.loads((root / "fixtures/workflow.json").read_text())
    if usecase["record_id"] not in {r["record_id"] for r in fixture["records"]}:
        raise ValueError("Use-case record is absent from fixtures")
    return usecase, tools, fixture


def label(value):
    # Mermaid quoted labels: escape syntax while retaining arbitrary business text.
    return value.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", " ").replace("[", "&#91;").replace("]", "&#93;").replace("`", "&#96;")


def stops(colors):
    return ''.join(f'<stop offset="{i / max(len(colors) - 1, 1):g}" stop-color="{c}"/>' for i, c in enumerate(colors))


def process_svg(usecase, brand):
    # Box brand: gradient titles, Box blue lines and arrows, outlined cards with a soft shadow.
    c, g, font = brand["colors"], brand["gradients"], brand["typography"]["web_stack"]
    steps = usecase["steps"]
    height = 126 + len(steps) * 124
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 {height}" role="img" aria-labelledby="title desc">',
             '<title id="title">' + escape(usecase["title"]) + ' process</title>',
             '<desc id="desc">Ordered workflow. Each step includes its stop condition. Synthetic demonstration.</desc>',
             f'<style>text{{font-family:{escape(font)}}}.t{{font-weight:500}}</style>',
             '<defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto">'
             f'<path d="M0,0 L0,6 L9,3 z" fill="{c["rule"]}"/></marker>'
             f'<linearGradient id="page" x1="0" y1="0" x2="0" y2="1">{stops(g["light_background"])}</linearGradient>'
             f'<linearGradient id="title-ink" x1="0" y1="0" x2="1" y2="0">{stops(g["slide_title"])}</linearGradient>'
             f'<linearGradient id="card" x1="0" y1="0" x2="0" y2="1">{stops(g["container_fill"])}</linearGradient>'
             '<filter id="shadow" x="-5%" y="-10%" width="110%" height="140%"><feDropShadow dx="0" dy="3" stdDeviation="5" flood-color="#000000" flood-opacity="0.1"/></filter></defs>',
             f'<rect width="960" height="{height}" fill="url(#page)"/>',
             '<text class="t" x="40" y="44" font-size="26" fill="url(#title-ink)">Box + Salesforce · synthetic demo</text>']
    for index, step in enumerate(steps):
        y = 76 + index * 124
        if index:
            parts.append(f'<path d="M480,{y-26} V{y-5}" stroke="{c["rule"]}" stroke-width="1.5" marker-end="url(#arrow)"/>')
        parts.append(f'<rect x="40" y="{y}" width="880" height="98" rx="14" fill="url(#card)" stroke="{c["container_outline"]}" filter="url(#shadow)"/>')
        lines = [f'{index+1}. {step["title"]}', 'Owner: ' + step["actor"], 'Hold: ' + step['failure']]
        for row, line in enumerate(lines):
            chunks = textwrap.wrap(line, width=100 if row else 78)
            if len(chunks) > 1:
                # Full wording stays in Mermaid and storyboard; SVG summary remains bounded.
                line = chunks[0] + '…'
            style = f'class="t" font-size="18" fill="{c["title_start"]}"' if row == 0 else f'font-size="14" fill="{c["body"]}"'
            parts.append(f'<text x="62" y="{y+28+row*25}" {style}>{escape(line)}</text>')
    parts.append('</svg>')
    return "\n".join(parts) + "\n"


OPERATOR_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}")
OPERATOR_URL = re.compile(
    r"https://(?:(?:[a-z0-9-]+\.)*app\.box\.com/(?:file|folder)/[A-Za-z0-9][A-Za-z0-9_-]{0,80}"
    r"|(?:[a-z0-9-]+\.)*app\.box\.com/embed/folder/[A-Za-z0-9][A-Za-z0-9_-]{0,80}"
    r"|(?:[a-z0-9-]+\.)*ent\.box\.com/embed/folder/[A-Za-z0-9][A-Za-z0-9_-]{0,80}"
    r"|(?:[a-z0-9-]+\.)+(?:lightning\.force\.com|my\.salesforce\.com)/lightning/r/[A-Za-z][A-Za-z0-9_]{0,80}/[A-Za-z0-9][A-Za-z0-9_-]{0,80}/view)"
)
# Display options for a Box embed folder. Anything else, including login_token, is refused.
EMBED_QUERY = {
    "showParentPath": re.compile(r"true|false"),
    "sortColumn": re.compile(r"[A-Za-z][A-Za-z0-9_]{0,40}"),
    "sortDirection": re.compile(r"asc|desc|ASC|DESC"),
    "view": re.compile(r"[A-Za-z][A-Za-z0-9_]{0,40}"),
}


def operator_href(url):
    """Accept an https Box file, Box folder, Box embed folder, or Lightning URL.

    A getFolderUrl result is refused. It can carry a login_token query parameter,
    which is a credential and must not appear in a storyboard. An embed folder
    link on app.box.com or ent.box.com may include only showParentPath,
    sortColumn, sortDirection, and view. File, folder, and Lightning links stay
    free of a query string.

    Args:
        url: Candidate operator link.

    Returns:
        The same URL when it matches the allowlist.

    Raises:
        ValueError: The URL is not an allowlisted Box or Lightning link, or it
            contains a fragment, login_token, or a query parameter that is not
            a safe embed display option.
    """
    if not isinstance(url, str) or "login_token" in unquote(url).lower() or "#" in url:
        raise ValueError("Operator links must not include a query string or login_token")
    parts = urlsplit(url)
    base = urlsplit(url)._replace(query="", fragment="").geturl()
    if OPERATOR_URL.fullmatch(base) is None:
        raise ValueError("Operator links must be https Box or Salesforce Lightning URLs")
    if parts.query == "" and "?" not in url:
        return url
    embed = "/embed/folder/" in parts.path and parts.netloc.endswith(".box.com")
    if not embed:
        raise ValueError("Operator links must not include a query string or login_token")
    try:
        pairs = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        raise ValueError("Operator links must not include a query string or login_token") from None
    seen = set()
    for key, value in pairs:
        rule = EMBED_QUERY.get(key)
        if key in seen or rule is None or rule.fullmatch(value) is None:
            raise ValueError("Embed links may include only showParentPath, sortColumn, sortDirection, and view")
        seen.add(key)
    if not pairs:
        raise ValueError("Operator links must not include a query string or login_token")
    return url


def operator_links(usecase, fixture, platforms, overlay=None):
    """Build the Salesforce record, Box folder, and file links for every storyboard."""
    overlay = overlay or {}
    if not isinstance(overlay, dict) or not isinstance(overlay.get("files", {}), dict):
        raise ValueError("operator_links must be an object with a files object")
    record = next(item for item in fixture["records"] if item["record_id"] == usecase["record_id"])
    object_name = platforms["salesforce"]["object_api_name"]
    for value in (record["record_id"], record["folder_id"], object_name):
        if not OPERATOR_ID.fullmatch(value):
            raise ValueError("Record, folder, and object ids used in operator links must be plain identifiers")
    file_urls = overlay.get("files") or {}
    salesforce = operator_href(overlay.get("salesforce_url") or record.get("salesforce_url") or f"https://demo.lightning.force.com/lightning/r/{object_name}/{record['record_id']}/view")
    folder = operator_href(overlay.get("folder_url") or record.get("folder_url") or f"https://app.box.com/folder/{record['folder_id']}")
    files = []
    for document in fixture["documents"]:
        if document["folder_id"] != record["folder_id"]:
            continue
        if not OPERATOR_ID.fullmatch(document["file_id"]):
            raise ValueError("File ids used in operator links must be plain identifiers")
        label = "Open " + document["document_type"].replace("_", " ")
        href = file_urls.get(document["file_id"]) or document.get("url") or f"https://app.box.com/file/{document['file_id']}"
        files.append({"label": label, "href": operator_href(href), "file_id": document["file_id"]})
    catalog = {
        "salesforce": {"label": "Open Salesforce record", "href": salesforce, "file_id": ""},
        "folder": {"label": "Open Box folder", "href": folder, "file_id": ""},
        "files": files,
    }
    if overlay.get("salesforce_url") or record.get("salesforce_url"):
        catalog["salesforce_note"] = "Live Salesforce record link."
    else:
        catalog["salesforce_note"] = "Sample Salesforce link. Set salesforce_url on the fixture record to the live Lightning URL before a live demo."
    return catalog


def links_for_step(step, catalog):
    """Return the record, folder, and any file this beat names."""
    text = " ".join(step[key] for key in ("title", "action", "prompt", "expected", "failure"))
    files = [item for item in catalog["files"] if item["file_id"] in text]
    return [catalog["salesforce"], catalog["folder"], *files]


def link_markup(items):
    return "".join(
        f'<a class="jump" href="{escape(item["href"], quote=True)}" target="_blank" rel="noopener noreferrer">{escape(item["label"])}</a>'
        for item in items
    )


def initials(name):
    words = [word for word in name.replace("-", " ").split() if word[:1].isalnum()]
    letters = "".join(word[0] for word in words[:2])
    return letters.upper() or "NA"


def storyboard_css(brand):
    """CSS for the storyboard page, using brand tokens and no network assets."""
    c, g, font = brand["colors"], brand["gradients"], brand["typography"]["web_stack"]
    status = brand["status"]
    title = ",".join(g["slide_title"])
    highlight = ",".join(g["text_highlight"])
    fill = ",".join(g["container_fill"])
    light = ",".join(g["light_background"])
    return (
        "*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:84px}"
        f"body{{margin:0;color:{c['body']};font:16px/1.55 {font};"
        f"background:linear-gradient({light}) fixed}}"
        f"h1,h2,h3,h4{{color:{c['title_start']};margin:0;font-weight:500;letter-spacing:-.01em}}"
        f"a{{color:{c['box_blue']}}}"
        f".g{{color:{c['title_start']};background:linear-gradient(90deg,{title});"
        "-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}"
        f".kicker{{color:{c['subtitle']};text-transform:uppercase;letter-spacing:.12em;font-size:13px;font-weight:600;margin-bottom:10px}}"
        f"header.bar{{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:16px;padding:0 28px;height:64px;"
        f"background:{c['box_blue']};color:{c['white']}}}"
        ".brand{font-weight:600;font-size:20px;white-space:nowrap}.brand small{font-weight:500;font-size:12px;letter-spacing:.06em;text-transform:uppercase;margin-left:8px}"
        f"nav{{display:flex;gap:6px;flex-wrap:wrap}}nav a{{color:{c['white']};text-decoration:none;font-size:14px;font-weight:600;padding:6px 10px;border-radius:999px}}"
        f"nav a:focus{{outline:2px solid {c['white']};outline-offset:2px}}"
        f".draft{{margin-left:auto;background:{c['white']};color:{c['box_blue']};font-weight:600;font-size:13px;padding:6px 12px;border-radius:999px;white-space:nowrap}}"
        "main{max-width:1180px;margin:0 auto;padding:40px 32px 64px}section{margin:0 0 56px}"
        f".card{{background:linear-gradient({fill});border:1px solid {c['container_outline']};border-radius:18px;box-shadow:{brand['shapes']['shadow']}}}"
        ".hero{display:grid;grid-template-columns:1.2fr .8fr;gap:28px;align-items:start}"
        "h1{font-size:clamp(36px,5vw,52px);line-height:1.05;margin:0 0 14px}"
        f".lead{{font-size:18px;max-width:720px;color:{c['body']}}}"
        ".meta{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px}"
        f".pill{{font-size:13px;font-weight:600;padding:6px 12px;border-radius:999px;background:{c['white']};border:1px solid {c['container_outline']};color:{c['title_start']}}}"
        f".opens{{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}}"
        f".jump{{font-size:14px;font-weight:600;padding:7px 12px;border-radius:999px;background:{c['white']};border:1px solid {c['box_blue']};color:{c['box_blue']};text-decoration:none}}"
        f".jump:focus{{outline:2px solid {c['box_blue']};outline-offset:2px}}"
        ".quotes{display:grid;gap:12px}.quote{padding:16px 18px 16px 22px;position:relative}"
        f".quote p{{margin:0;color:{c['title_start']};font-weight:500}}.quote .who{{margin-top:8px;font-size:13px;font-weight:600}}"
        f".quote:before{{content:'';position:absolute;left:0;top:14px;bottom:14px;width:4px;border-radius:4px;background:linear-gradient(180deg,{highlight})}}"
        ".cast{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px;margin-top:28px}"
        f".person{{padding:18px}}.av{{width:46px;height:46px;border-radius:50%;display:grid;place-items:center;color:{c['white']};font-weight:600;margin-bottom:10px}}"
        f".person h4{{font-size:16px}}.role{{font-size:12px;color:{c['subtitle']};font-weight:600;text-transform:uppercase;letter-spacing:.06em;margin:4px 0 8px}}"
        ".person p{margin:0;font-size:14px}"
        ".sechead{margin-bottom:18px}.sechead h2{font-size:clamp(28px,4vw,36px);line-height:1.15}.sechead p{margin:8px 0 0;max-width:760px}"
        ".spine{padding:22px}.track{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}"
        f".stop{{text-align:center;text-decoration:none;color:inherit}}.dot{{width:52px;height:52px;margin:0 auto 8px;border-radius:50%;display:grid;place-items:center;"
        f"font-weight:600;color:{c['title_start']};background:{c['white']};border:3px solid {c['container_outline']}}}"
        f".stop.v .dot{{border-color:{c['box_blue']}}}.stop h4{{font-size:15px;line-height:1.25}}.stop .t{{font-size:13px;font-weight:600}}"
        ".diagram{overflow-x:auto;margin-top:18px}.diagram svg{width:100%;min-width:720px;height:auto}"
        ".pad{padding:8px 18px 18px}table{width:100%;border-collapse:collapse;font-size:15px}"
        f"th{{text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:{c['body_dense']};padding:8px 10px;border-bottom:1px solid {c['container_outline']}}}"
        f"td{{padding:10px;border-bottom:1px solid {c['page_tint']};vertical-align:top}}td:first-child{{color:{c['title_start']};font-weight:600}}"
        ".vig{padding:22px;margin-bottom:16px}.vtop{display:flex;gap:14px;align-items:center;margin-bottom:14px}"
        f".vnum{{width:42px;height:42px;border-radius:12px;display:grid;place-items:center;color:{c['white']};font-weight:600;"
        f"background:linear-gradient(90deg,{highlight})}}.vtop h3{{font-size:24px;line-height:1.2}}"
        ".cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}"
        f".col{{background:{c['white']};border:1px solid {c['container_outline']};border-radius:14px;padding:14px}}"
        f".col h5{{margin:0 0 8px;font-size:12px;letter-spacing:.1em;text-transform:uppercase}}"
        f".col.tell{{border-top:4px solid {c['box_blue']}}}.col.tell h5{{color:{c['box_blue']}}}"
        f".col.show{{border-top:4px solid {c['title_end']}}}.col.show h5{{color:{c['title_end']}}}"
        f".col.val{{border-top:4px solid {status['pass']}}}.col.val h5{{color:{c['title_start']}}}"
        ".col p{margin:0;font-size:14px}"
        f".flag{{margin-top:12px;border-radius:12px;padding:12px 14px;background:{c['white']};border:1px solid {c['alert']}}}"
        f".flag b{{display:block;color:{c['alert']};font-size:12px;letter-spacing:.08em;text-transform:uppercase;margin-bottom:4px}}"
        ".split{display:grid;grid-template-columns:1fr 1fr;gap:16px}.split .card,.close .card{padding:22px}"
        ".split ul,.close ul{margin:8px 0 0;padding-left:18px}.split li,.close li{margin:0 0 6px}"
        f"footer{{max-width:1180px;margin:0 auto;padding:0 32px 40px;color:{c['body_dense']};font-size:13px}}"
        "@media (max-width:900px){.hero,.split{grid-template-columns:1fr}.draft{display:none}}"
        "@media print{header.bar{position:static}.card{box-shadow:none}}"
    )


def storyboard_html(usecase, brand, diagram, catalog):
    """Render the visual storyboard. Content comes from the use case, never from a customer name."""
    c = brand["colors"]
    series = [c["box_blue"], c["alert"], c["purple"], c["navy"], brand["status"]["pass"]]
    steps = usecase["steps"]
    cast, seen = [], set()
    for step in steps:
        if step["actor"] not in seen:
            seen.add(step["actor"])
            cast.append(step["actor"])
    people = []
    for index, actor in enumerate(cast):
        role = "Decision owner" if actor == usecase["decision_owner"] else "Participant"
        people.append(
            f'<div class="card person"><div class="av" style="background:{series[index % len(series)]}">{escape(initials(actor))}</div>'
            f"<h4>{escape(actor)}</h4><div class=\"role\">{role}</div><p>Named on a demo step. A person still owns every consequential decision.</p></div>"
        )
    quotes = []
    for item in usecase["assumptions"]:
        quotes.append(f'<div class="card quote"><p>{escape(item)}</p><div class="who">Included example</div></div>')
    stops = []
    for index, step in enumerate(steps, 1):
        stops.append(
            f'<a class="stop v" href="#step-{escape(step["id"])}"><div class="dot">{index}</div>'
            f'<h4>{escape(step["title"])}</h4><div class="t">{escape(step["actor"])}</div></a>'
        )
    rows = []
    for index, step in enumerate(steps, 1):
        tool = step["tool"] or "Human decision"
        rows.append(
            "<tr><td>" + str(index) + "</td><td>" + escape(step["actor"]) + "</td><td>" + escape(step["action"])
            + "</td><td>" + escape(tool) + "</td><td>" + escape(step["expected"]) + "</td></tr>"
        )
    vignettes = []
    for index, step in enumerate(steps, 1):
        vignettes.append(
            f'<article class="card vig" id="step-{escape(step["id"])}"><div class="vtop"><div class="vnum">{index}</div>'
            f'<div><h3>{escape(step["title"])}</h3><div class="t">{escape(step["actor"])}</div></div></div>'
            f'<div class="opens">{link_markup(links_for_step(step, catalog))}</div>'
            '<div class="cols">'
            f'<div class="col tell"><h5>Tell</h5><p>{escape(step["prompt"])}</p></div>'
            f'<div class="col show"><h5>Show</h5><p>{escape(step["action"])}</p></div>'
            f'<div class="col val"><h5>Check</h5><p>{escape(step["expected"])}</p></div>'
            "</div>"
            f'<div class="flag"><b>Hold</b><p>{escape(step["failure"])}</p></div></article>'
        )
    limits = "".join(f"<li>{escape(item)}</li>" for item in usecase["not_implemented"])
    checks = "".join(f"<li>{escape(item)}</li>" for item in usecase["acceptance"])
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{escape(usecase["title"])} — Demo storyboard</title><style>{storyboard_css(brand)}</style></head><body>'
        '<header class="bar"><div class="brand">box <small>Demo storyboard</small></div><nav>'
        '<a href="#overview">Overview</a><a href="#open">Open</a><a href="#spine">Demo flow</a><a href="#flow">Steps</a>'
        '<a href="#beats">Beats</a><a href="#checks">Checks</a></nav>'
        '<div class="draft">Synthetic fixture · no live writes</div></header><main>'
        f'<section id="overview"><div class="hero"><div><div class="kicker">Box + Salesforce · demo storyboard</div>'
        f'<h1><span class="g">{escape(usecase["title"])}</span></h1>'
        f'<p class="lead">{escape(usecase["outcome"])}</p><div class="meta">'
        f'<span class="pill">Decision owner: {escape(usecase["decision_owner"])}</span>'
        f'<span class="pill">Record: {escape(usecase["record_id"])}</span>'
        '<span class="pill">Synthetic fixture</span><span class="pill">No live writes</span>'
        '<span class="pill">Live connection required</span></div></div>'
        f'<div class="quotes">{"".join(quotes)}</div></div><div class="cast">{"".join(people)}</div></section>'
        '<section id="open"><div class="sechead"><div class="kicker">Demo operator</div>'
        '<h2>Open these <span class="g">during the demo</span></h2>'
        f'<p>{escape(catalog["salesforce_note"])} Box links open the record folder and each cited file.</p></div>'
        f'<div class="opens">{link_markup([catalog["salesforce"], catalog["folder"], *catalog["files"]])}</div></section>'
        '<section id="spine"><div class="sechead"><div class="kicker">The demo flow</div>'
        '<h2>One task, <span class="g">then the next</span></h2>'
        '<p>Stay on the Salesforce record. Box holds the files. Refresh or confirm only when the step says so.</p></div>'
        f'<div class="card spine"><div class="track">{"".join(stops)}</div>'
        '<div class="diagram" tabindex="0" role="region" aria-label="Process diagram">' + diagram + "</div></div></section>"
        '<section id="flow"><div class="sechead"><div class="kicker">Ordered steps</div>'
        '<h2>What the presenter <span class="g">shows</span></h2>'
        '<p>Each row is one beat. The evidence column is what the audience should see.</p></div>'
        '<div class="card pad"><table><tr><th>Step</th><th>Who</th><th>What happens</th><th>Tool</th><th>Evidence</th></tr>'
        + "".join(rows) + "</table></div></section>"
        '<section id="beats"><div class="sechead"><div class="kicker">Presenter beats</div>'
        '<h2>Tell, show, <span class="g">and check</span></h2>'
        '<p>Say the prompt, show the action, and stop when the check fails.</p></div>'
        + "".join(vignettes) + "</section>"
        '<section id="checks"><div class="sechead"><div class="kicker">Limits</div>'
        '<h2>What this demo <span class="g">does not claim</span></h2>'
        '<p>A live connection to Box and a live connection to Salesforce are required for delivery. This storyboard does not establish either connection.</p></div>'
        '<div class="split"><div class="card"><h3>Out of scope</h3><ul>' + limits + '</ul></div>'
        '<div class="card"><h3>Checks</h3><ul>' + checks + "</ul></div></div></section>"
        "</main><footer>Synthetic storyboard. Box holds the content and Salesforce holds the record. A person owns every consequential decision.</footer></body></html>\n"
    )


def live_overlay(root):
    """Read ignored operator link targets. Absent means the storyboard keeps sample links."""
    path = root / "config/runtime.local.json"
    if not path.is_file():
        raise ValueError("Live operator links require config/runtime.local.json")
    overlay = json.loads(path.read_text()).get("operator_links") or {}
    if not isinstance(overlay, dict):
        raise ValueError("operator_links must be an object")
    return overlay


def render(root=ROOT, *, live_links=False):
    u, tools, fixture = load(root)
    platforms = json.loads((root / "config/platforms.json").read_text())
    catalog = operator_links(u, fixture, platforms, live_overlay(root) if live_links else None)
    brand = load_brand(root)
    c, g = brand["colors"], brand["gradients"]
    steps = u["steps"]
    init = ("%%{init: {'theme': 'base', 'themeVariables': {'fontFamily': 'Inter Display, Inter, system-ui, sans-serif', "
            f"'primaryColor': '{c['white']}', 'primaryBorderColor': '{c['container_outline']}', 'primaryTextColor': '{c['title_start']}', "
            f"'lineColor': '{c['rule']}', 'textColor': '{c['body']}'}}}}}}%%")
    mmd = [init, 'flowchart TD', '  box["Box: governed content"]', '  salesforce["Salesforce: structured records"]', '  salesforce <-->|"record to folder mapping"| box']
    for step in steps:
        mmd.append(f'  {step["id"]}["{label(step["title"])}<br/>{label(step["actor"])}"]')
    for left, right in zip(steps, steps[1:]):
        mmd.append(f'  {left["id"]} --> {right["id"]}')
    mmd.append('  hold["Hold action and report missing evidence or authorization"]')
    for step in steps:
        mmd.append(f'  {step["id"]} -. "check fails" .-> hold')
    mmd.extend([f'  classDef platform fill:{c["box_blue"]},stroke:{c["box_blue"]},color:{c["white"]}',
                f'  classDef hold fill:{c["white"]},stroke:{c["alert"]},color:{c["title_start"]}',
                '  class box,salesforce platform', '  class hold hold'])
    story = [f'# {u["title"]}: demo storyboard', '',
             '**Platforms: Box and Salesforce. Evidence level: synthetic fixture. A live connection to each platform is required for delivery and is not established here.**', '',
             '## Overview', '', u['outcome'], '', f'**Decision owner:** {u["decision_owner"]}', '', f'**Record:** {u["record_id"]}', '',
             '## Open during the demo', '', catalog['salesforce_note'], '']
    for item in (catalog["salesforce"], catalog["folder"], *catalog["files"]):
        story.append(f'- [{item["label"]}]({item["href"]})')
    story.extend(['', '## Demo flow', ''])
    for index, step in enumerate(steps, 1):
        story.append(f'{index}. {step["title"]} ({step["actor"]})')
    story.append('')
    for index, step in enumerate(steps, 1):
        story.extend([f'## Beat {index}: {step["title"]}', '', f'**Actor:** {step["actor"]}', ''])
        for item in links_for_step(step, catalog):
            story.append(f'- [{item["label"]}]({item["href"]})')
        story.extend(['', '**Say / ask:** ' + step['prompt'], '', '**Show:** ' + step['action'], '',
                      '**Expected evidence:** ' + step['expected'], '', '**Failure path:** ' + step['failure'], ''])
    story.extend(['## Out of scope', '', *['- ' + item for item in u['not_implemented']], '',
                  '## Checks', '', *['- ' + item for item in u['acceptance']], ''])
    html = storyboard_html(u, brand, process_svg(u, brand), catalog)
    # The user's request is quoted verbatim; brand writing checks apply to everything else.
    brief = [f'# {u["title"]}: solution brief', '', '## Business request', '', *['> ' + line if line else '>' for line in u['business_prompt'].splitlines()], '', '## Intended outcome', '', u['outcome'], '',
             '## Authorities', '', f'- Governed content: {u["content_authority"]}', f'- Structured record: {u["system_of_record"]}', f'- Consequential decision: {u["decision_owner"]}',
             '- Delivery: a live connection to Box and a live connection to Salesforce are required. This brief does not establish either connection.', '',
             '## Assumptions', '', *['- ' + a for a in u['assumptions']], '', '## Not implemented', '', *['- ' + a for a in u['not_implemented']], '']
    authorities = validate_platforms(root)['tool_authorities']
    matrix = ['# Tool matrix', '', 'All included implementations are mock-only and read-only. Inspect config/tools.json for exact schemas.', '', '| Tool | Purpose | Platform authority | Implementation | External writes |', '|---|---|---|---|---|']
    for tool in tools:
        matrix.append('| ' + ' | '.join([tool['name'], tool['description'].replace('|', r'\|').replace('\n', ' '), ' + '.join({'box': 'Box', 'salesforce': 'Salesforce'}[owner] for owner in authorities[tool['name']]), tool['implementation'], 'None']) + ' |')
    runbook = ['# Presenter runbook', '', '1. Create a virtual environment and install `.[mcp,dev]` as documented in README.',
               '2. Run `python scripts/validate.py` and `python scripts/build_deliverables.py --check`. A passing run is the fixture walkthrough, not a completed live connection.',
               '3. Open `docs/generated/storyboard.html` locally. Use the Open links for the Salesforce record, the Box folder, and each cited file. The page itself loads no fonts or scripts.',
               '4. Run `python scripts/demo.py` or connect the mock MCP server from docs/CLIENTS.md.',
               '5. Follow each storyboard prompt and verify its expected evidence.',
               '6. Explain each held action and name the human decision owner. Do not describe fixtures as live.',
               '7. Repeat the walkthrough: it has no external side effects and needs no tenant reset.',
               '8. Build any slides or extra pages with the box-brand skill and docs/brand/BOX-BRAND.md.', '',
               '## Deployment preparation', '', 'Read docs/DEPLOYMENT.md. Use included platform assets standalone, or the optional Dispatch BCL interface. Infrastructure deployment does not activate live workflow adapters.', '',
               '## Live rehearsal', '', 'Use docs/OPERATIONS.md after implementing live adapters. Keep live receipts outside the portable bundle.', '']
    acceptance = ['# Acceptance checklist', '',
                  'These are required checks, not claims that a live test passed. A live connection to Box and a live connection to Salesforce are required for delivery. Passing this checklist does not complete that connection.', '',
                  *['- [ ] ' + a for a in u['acceptance']], '',
                  '- [ ] Code, fixture fields, tool contracts, and storyboard describe the same domain.',
                  '- [ ] Mermaid source and rendered SVG depict the same ordered process and hold conditions.',
                  '- [ ] Storyboard opens without a server or network connection.',
                  '- [ ] Client-specific discovery and live acceptance gaps are explicitly reported.', '']
    outputs = dict(zip(NAMES, ["\n".join(mmd)+"\n", process_svg(u, brand), "\n".join(story), html, "\n".join(brief), "\n".join(runbook), "\n".join(matrix)+"\n", "\n".join(acceptance)]))
    findings = [f'{name} {finding}' for name, content in outputs.items() for finding in lint(visible_text(name, content), brand)]
    if findings:
        raise ValueError('Generated materials break Box writing rules (docs/brand/BOX-BRAND.md): ' + '; '.join(findings))
    return outputs


def build(root=ROOT, *, check=False):
    rendered = render(root)
    target = root / "docs/generated"
    if target.is_symlink():
        raise ValueError("Generated output must not be a symlink")
    drift = []
    for name, content in rendered.items():
        path = target / name
        if path.is_symlink():
            raise ValueError("Generated output must not be a symlink")
        if not path.exists() or path.read_text() != content:
            drift.append(name)
            if not check:
                target.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
    return drift


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--live-links", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.live_links:
        html = render(live_links=True)["storyboard.html"]
        destination = args.output or (ROOT / "output/storyboard.html")
        if destination.is_symlink():
            raise SystemExit("Operator storyboard output must not be a symlink")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(html)
        print(destination)
        raise SystemExit(0)
    drift = build(check=args.check)
    if args.check and drift:
        raise SystemExit("Stale demo materials: " + ", ".join(drift))
    print("Demo materials match" if args.check else "Built process diagram, storyboard, brief, runbook, tool matrix, and acceptance checklist")
