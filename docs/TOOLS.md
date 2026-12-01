# Tools, skills, and adapter boundaries

A **skill** tells a coding agent how to work. A **tool** exposes an executable capability. A **binding** maps a local capability to a provider's authenticated tool. Installing a skill does not install a connector or authorize an action.

`config/tools.json` is the authoritative local tool registry. The runtime validates arguments and results with JSON Schema Draft 2020-12. The MCP server serves the same schemas and annotations through the official Python SDK. Tool names below belong to this template; they are not Box API names.

| Tool | Required input | Output | Boundary |
|---|---|---|---|
| `get_record` | `record_id` | Versioned record, folder, fields | Missing or ambiguous records refuse |
| `search_documents` | `record_id`, `document_type` | Matching synthetic documents | Exact mapped folder only |
| `analyze_document` | `record_id`, `file_id` | Curated facts and versioned citation | Fixture lookup, no model inference |
| `propose_update` | `record_id`, `expected_version`, `changes` | Before/after diff, approval required, applied false | Amount, rate, term only; writes nothing |
| `verify_generated_document` | `record_id`, `file_id`, `job_id` | Verified flag and refusal reasons | Exact job/file/record versions, terms, tags, lifecycle |

All tools are read-only, idempotent, closed-world mock implementations. Required fields, types, allowed properties, and complete outputs are in the registry. Unknown tools and schema-invalid arguments return errors. Unknown documents, cross-folder documents, stale proposals, and invalid adapter outputs also refuse. Errors do not echo submitted payloads or credentials.

`search_documents` returns synthetic document text for demonstration. A live Box adapter should return scoped references and metadata and use authorized content/AI tools when content is needed. The mock's folder check is an invariant test, not production identity authorization.

## Bind a live capability

Start with a read-only operation in a disposable folder. Run `python scripts/connections.py list` and let the user select the Box session and Salesforce alias before any live call. Discover the actual connected inventory and input/output schemas; never copy a tool name from the inspiration repositories without checking your connector.

Record a binding in ignored `config/runtime.local.json` and use this worksheet in the integration change:

| Capability | Provider tool and schema/version | Identity and target scope | Required permission | Output and verification evidence |
|---|---|---|---|---|
| Record lookup | Fill from discovery | Named record system and principal | Record read | Version and mapped folder |
| Scoped document lookup | Fill from discovery | Confirmed Box tenant/folder | Scoped content read | File IDs and versions |
| Analysis / policy | Fill from discovery | Authorized files or policy Hub | Content or AI permission | Source-cited findings |
| Record write (new capability) | Implement explicitly | Exact record and field allowlist | Current identity + action authorization | Versioned read-back |
| Generation (new capability) | Implement explicitly | Confirmed template/destination | Create document | Job ID, terminal status, exact output |
| Signature preparation (new capability) | Implement explicitly | Checked output and confirmed signer | Signature preparation | Actual request ID and preparation state |

Prefer an existing purpose-built connector where it provides the required capability. The template does not ship live adapter code or hosted MCP credentials. `config/project.json` `required_connections` lists Box and Salesforce. That field is the delivery requirement. Runtime `mode=live` refuses; do not remove this guard to imply connectivity. A passing fixture walkthrough is not a completed live connection.

When Box for Salesforce is installed, the record folder comes from that package. Read `box__FRUP__c` on `box__Record_ID_Indexed__c`, and read the operator URL from `box__Folder_Meta__c.box__Folder_Share_Link__c`. Do not create a parallel folder, and do not store a `getFolderUrl` result. See [Box + Salesforce starter](BOX-SALESFORCE.md).

## Write contracts for a live extension

Enforce identity, record/folder ownership, current version, lifecycle state, field allowlists, exact payload authorization, and provider-supported idempotency at the server. A prompt or `confirmed: true` field by itself cannot establish authorization. Keep a proposal separate from apply and preparation separate from sending/signing.

If a write times out, reconcile the exact operation and record state before retrying. Never choose generated outputs by name or latest timestamp. Job acceptance is not completion. Verify the job's output ID and version, resolved tags, matching terms, and current approval state before any signature action. Do not reuse a prior request after generating a new draft.

Persist live receipts with operation IDs, timestamps, before/after versions, verification, and redacted authorization provenance in ignored output storage. Stop retries when completion cannot be determined; report an uncertain outcome rather than asserting nothing changed.

## Required platform ownership

`config/platforms.json` maps every tool to Box, Salesforce, or both. Record reads and proposals belong to Salesforce; document lookup and analysis belong to Box; generated-output readiness reconciles both. The validator requires both platforms, a Salesforce mapping for every proposed field, and a Salesforce-to-Box folder binding. See [Box + Salesforce starter](BOX-SALESFORCE.md).
