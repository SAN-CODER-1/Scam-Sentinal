# SOP: interpreting link strength in indicator correlation

Team-authored internal procedure for CyberSentinel deployments. Not legal advice.

## Relation classes

| Class | Meaning | Action |
| --- | --- | --- |
| exact | Same validated high-specificity identifier (UPI ID, phone, handle, email, wallet) or same URL/domain | Propose as campaign link for analyst approval |
| strong | Such an identifier plus an independent signal (same page template, visual match, strong semantic similarity) | Propose; higher confidence |
| weak | Similarity only (template, visual, semantic) with no shared identifier | Propose for review; analyst decides |
| unverified | Shared infrastructure only (IP, ASN, nameserver, registrar, certificate) | Never grouped. Shown as a context note only |

## What never counts as a link on its own

Shared CDN, shared hosting provider, shared registrar, shared nameserver or a
single reused generic word. These are common across unrelated sites.

## Ownership

No relation class asserts common ownership, guilt or identity. Approval adds
records to a campaign for investigation; it is not a finding of fact.

## Successor alerts

A successor alert needs a new domain plus at least one matched watch pattern
from an approved campaign. Confidence is higher when an identifier match is
corroborated by a template or visual match. Every alert is queued for an analyst.
