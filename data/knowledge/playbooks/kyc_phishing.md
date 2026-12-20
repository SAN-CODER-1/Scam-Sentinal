# Playbook: bank KYC expiry and account-block phishing

Team-authored summary for the CyberSentinel knowledge base. Not an official text.

## Pattern

The victim receives an SMS, WhatsApp message or email claiming the bank account
will be blocked, KYC has expired, or a card/loan needs urgent verification. A
link leads to a lookalike bank page that collects credentials, OTPs or card data.

## Typical lures

- Urgency: "account will be blocked", "KYC expiring today", "verify immediately".
- Tamil and mixed-language versions of the same message are common.
- Links use bank-like words in the domain (secure, verify, kyc, netbanking).

## Observable indicators

- One domain serving several path variants (`/login`, `/login-verify`) across complaints.
- Identical page template reused on new domains after takedown.
- Complaints arrive in bursts over a few days.

## Investigative leads (not conclusions)

Shared domain or template is a correlation signal. It does not establish who
operates the site. Avoid opening links on a device that holds real credentials.
