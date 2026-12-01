# What a storyboard must already answer

A storyboard is the business request. When it states a decision in the sections below, record that decision as `source=brief` and do not ask it again. Ask only the gaps, and ask again only when the user contradicts the storyboard.

The visual pages in `docs/generated/storyboard.html` are rendered from `config/use-case.json`. This checklist is for the storyboard the user brings, before that file exists.

## Decisions that belong in the storyboard

| Section | What to state | Intake it settles |
|---|---|---|
| Title | Project name and kebab-case slug | `project_identity` |
| Outcome | The problem, the current process, and the result the audience should see | `business_outcome` |
| In scope | Where the demo starts and the last thing the audience sees | `scope` |
| Out of scope | Every rejected feature, each as its own row | `scope`, plus later questions answered `none` |
| Connection | A live connection to Box and a live connection to Salesforce. Record `live_connection`. Offline fixtures are a development check, not a delivery choice | `implementation_depth` |
| Constraints | Language, hosting, and scale, or `demo only` | `technical_constraints` |
| Clients | Coding agent and the seller-facing surface | `agent_clients` |
| Surface | One of: Next Best Action, Agentforce, Box custom agent, or none | `agentforce_agent`, `surfaces` |
| People | Who acts, who decides, and which names are records rather than logins | `actors`, `decisions_and_approvals` |
| Steps | Ordered steps with actor, action, evidence, and the hold condition | `trigger_and_steps`, `exceptions` |
| Salesforce | Standard or custom objects, the fields a person edits, and fields the demo must not write | `salesforce_model`, `salesforce_lifecycle`, `salesforce_writes` |
| Files | File names, which folder each file lives in, and the parent folder name | `document_inventory`, `content_structure` |
| Match rule | The field that changes the result, with two examples that share a stage and return different files. When the surface is Next Best Action, store this rule as data in `config/salesforce/nba.json` and run `python scripts/build_nba.py`. Do not hardcode one sample, and do not compare a picklist such as StageName with `=`. Use `ISPICKVAL` | `rules_and_calculations`, `demo_scenarios` |
| Generation | Generate, or skip when the org cannot. Name the template, merge fields, and destination folder | `document_generation` |
| Signatures | Needed, or `none` | `signature_workflow` |
| Audience | Who watches, how long, and what the follow-up is | `demo_audience` |
| Pass and fail | The visible success, the omission rule, and what a dead connection shows | `acceptance_criteria` |
| Reset | Who runs reset, and that it is safe to run twice | `deployment_operations` |
| Dependencies | Packages and features that must be verified, marked unknown until checked | `known_dependencies` |
| Targets | Salesforce alias and Box parent folder. No tokens, emails, or org ids | `live_targets` |
| Open links | A clickable Salesforce record URL, the Box folder URL, and a URL for each file the operator opens. The Box folder URL is `box__Folder_Share_Link__c` or an embed URL. An embed URL is `https://<subdomain>.app.box.com/embed/folder/<id>` or `https://<enterprise>.ent.box.com/embed/folder/<id>`, and it may include only `showParentPath`, `sortColumn`, `sortDirection`, and `view`. Never paste a `getFolderUrl` result; it can contain a `login_token`. The generated storyboard adds links from the fixture. Set `salesforce_url` on the fixture record to the live Lightning URL before a live demo | `demo_scenarios` |

## How to read a storyboard that has both a lean flow and a full build list

- The lean flow and the out-of-scope section are the demo.
- A full-scope table is reference. Do not bring those rows back into scope.
- Optional steps are in scope only when the storyboard says to use them if the org already supports them. Otherwise skip that step and continue.
- If the storyboard names one surface and the user names another, the user wins. Record the correction and do not keep both.

## Connection choice

A finished solution requires a live connection to Box and a live connection to Salesforce. Record `live_connection`. Offline fixtures are a development check.

Before recording a Salesforce alias or a Box enterprise, run `python scripts/connections.py list`. Show every alias and status. The user selects one. If a platform has no connected session, or the selected session is expired, run the authorize command from that list. Do not paste tokens into the brief.
