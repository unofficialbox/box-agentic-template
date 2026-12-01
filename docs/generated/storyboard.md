# Commercial Loan Review: demo storyboard

**Platforms: Box and Salesforce. Evidence level: synthetic fixture. A live connection to each platform is required for delivery and is not established here.**

## Overview

A source-cited loan review and a checked draft, with human credit approval retained.

**Decision owner:** Credit officer

**Record:** case-demo-001

## Open during the demo

Sample Salesforce link. Set salesforce_url on the fixture record to the live Lightning URL before a live demo.

- [Open Salesforce record](https://demo.lightning.force.com/lightning/r/Agentic_Work_Item__c/case-demo-001/view)
- [Open Box folder](https://app.box.com/folder/folder-demo-001)
- [Open term sheet](https://app.box.com/file/file-demo-terms)
- [Open policy](https://app.box.com/file/file-demo-policy)
- [Open generated draft](https://app.box.com/file/file-demo-output)

## Demo flow

1. Resolve Salesforce record and Box package (Loan officer)
2. Find and analyze the term sheet (Loan officer)
3. Propose the bank terms (Loan officer)
4. Human credit decision (Credit officer)
5. Verify the exact generated draft (Loan officer)

## Beat 1: Resolve Salesforce record and Box package

**Actor:** Loan officer

- [Open Salesforce record](https://demo.lightning.force.com/lightning/r/Agentic_Work_Item__c/case-demo-001/view)
- [Open Box folder](https://app.box.com/folder/folder-demo-001)

**Say / ask:** Show the Salesforce loan record and the Box folder that owns its documents.

**Show:** Read the Salesforce record and its mapped Box folder.

**Expected evidence:** Record case-demo-001 is Underwriting at version 1.

**Failure path:** Stop if the record is missing or ambiguous.

## Beat 2: Find and analyze the term sheet

**Actor:** Loan officer

- [Open Salesforce record](https://demo.lightning.force.com/lightning/r/Agentic_Work_Item__c/case-demo-001/view)
- [Open Box folder](https://app.box.com/folder/folder-demo-001)
- [Open term sheet](https://app.box.com/file/file-demo-terms)

**Say / ask:** Compare the bank rate and borrower-requested rate in the term sheet.

**Show:** Find term_sheet documents in the mapped Box folder and cite their versioned facts.

**Expected evidence:** Bank rate 6.85%; borrower requests 6.50%; cite file-demo-terms version 1.

**Failure path:** Reject an unrelated folder or unsupported source claim.

## Beat 3: Propose the bank terms

**Actor:** Loan officer

- [Open Salesforce record](https://demo.lightning.force.com/lightning/r/Agentic_Work_Item__c/case-demo-001/view)
- [Open Box folder](https://app.box.com/folder/folder-demo-001)

**Say / ask:** Propose the bank rate for review; keep the record unchanged.

**Show:** Create a reviewable Salesforce rate diff against the current record version.

**Expected evidence:** Proposal requires human approval and applied is false.

**Failure path:** Reject stale versions, unknown fields, and invalid amounts.

## Beat 4: Human credit decision

**Actor:** Credit officer

- [Open Salesforce record](https://demo.lightning.force.com/lightning/r/Agentic_Work_Item__c/case-demo-001/view)
- [Open Box folder](https://app.box.com/folder/folder-demo-001)

**Say / ask:** Who owns this decision, and what evidence remains before proceeding?

**Show:** Review the Box evidence and authorize the exact consequential action in Salesforce.

**Expected evidence:** The credit officer owns approval. No approval or write is fabricated.

**Failure path:** Hold the action when authorization or capability is missing.

## Beat 5: Verify the exact generated draft

**Actor:** Loan officer

- [Open Salesforce record](https://demo.lightning.force.com/lightning/r/Agentic_Work_Item__c/case-demo-001/view)
- [Open Box folder](https://app.box.com/folder/folder-demo-001)
- [Open generated draft](https://app.box.com/file/file-demo-output)

**Say / ask:** Is this draft ready for signature preparation?

**Show:** Check job-demo-001 and file-demo-output against current terms and lifecycle state.

**Expected evidence:** Not ready: the record is Underwriting. No signature is prepared or sent.

**Failure path:** Hold mismatched jobs, stale versions, unresolved tags, and unapproved records.

## Out of scope

- Live Box and Salesforce adapters
- Document generation and signature preparation
- A borrower portal or hosted model orchestration

## Checks

- The fixture walkthrough performs zero external writes.
- Every document finding names a file, version, and evidence location.
- Proposals cannot update a record or grant approval.
- The wrong generation job and unapproved records fail verification.
- Box remains the content authority and Salesforce remains the structured-record authority in code, configuration, and demo materials.
