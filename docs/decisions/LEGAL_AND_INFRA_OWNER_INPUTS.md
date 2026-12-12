# LEGAL_AND_INFRA_OWNER_INPUTS — owner/legal input register

**Status:** OPEN — no values below are approved or populated.
**Date:** 2026-12-04
**Scope:** `ARCADE-LEGAL-CLOSEOUT-AND-OWNER-INPUT-REGISTER-001`.

This is an input register, not a legal document, approval, or evidence of
legal review. A field may be changed to `OWNER PROVIDED`, `LEGAL REVIEW` or
`APPROVED` only after explicit owner/legal confirmation. Do not copy values
from `.env.example`, staging, or this register's examples; those are not
owner facts.

Status meanings:

- `NOT PROVIDED` — no owner/legal value supplied.
- `OWNER PROVIDED` — owner supplied a value, but legal approval may still be
  pending.
- `LEGAL REVIEW` — legal reviewer is assessing the supplied value/text.
- `APPROVED` — owner/legal approval recorded outside this register.
- `BLOCKED` — dependent production/staging capability cannot proceed.

All rows start as `NOT PROVIDED`; the production launch gate remains blocked
until the relevant rows are approved.

## A. Controller identity

| ID | Input | Status | Depends on / affects |
|---|---|---|---|
| A1 | Legal name of the controller (natural or legal person) | NOT PROVIDED | Terms, Privacy Notice, DSAR/contact, production launch |
| A2 | Registered address | NOT PROVIDED | Terms, Privacy Notice, controller identification |
| A3 | Official legal contact | NOT PROVIDED | Terms contact, legal notices, complaint handling |
| A4 | Privacy/data-protection contact | NOT PROVIDED | Privacy rights requests, deletion/export workflows |
| A5 | EU representative (if applicable) | NOT PROVIDED | Privacy Notice, EU/EEA representative obligation |
| A6 | Supervisory authority (if applicable) | NOT PROVIDED | Privacy rights/complaint section |

## B. Legal documents

| ID | Input | Status | Depends on / affects |
|---|---|---|---|
| B1 | Final Terms & Game Rules text | NOT PROVIDED | `/en/legal/terms/`, registration acceptance, production |
| B2 | Final Privacy Notice text | NOT PROVIDED | `/en/legal/privacy/`, registration acceptance, cookies section |
| B3 | Effective date | NOT PROVIDED | Both documents and version-label decision |
| B4 | Approved `TERMS_VERSION` label | NOT PROVIDED | `UserLegalAcceptance`, production `check`/WSGI/ASGI gate |
| B5 | Approved `PRIVACY_VERSION` label | NOT PROVIDED | `UserLegalAcceptance`, production `check`/WSGI/ASGI gate |
| B6 | Jurisdiction and dispute terms | NOT PROVIDED | Terms sections 1/10; consumer rights |
| B7 | Liability and consumer-rights wording | NOT PROVIDED | Terms section 9 |
| B8 | Legal bases per processing category | NOT PROVIDED | Privacy sections 3/4 |
| B9 | International transfer mechanisms and safeguards | NOT PROVIDED | Privacy section 7; provider selection |
| B10 | Confirmation that every document placeholder is replaced/approved | NOT PROVIDED | Production legal gate and launch |
| B11 | RU (or other locale) legal translation completeness and sign-off | NOT PROVIDED | Locale readiness; currently only EN is advertised |

## C. Providers and processors

| ID | Input | Status | Depends on / affects |
|---|---|---|---|
| C1 | Hosting and network-delivery provider | NOT PROVIDED | Production topology, Privacy recipients, backups |
| C2 | Transactional email provider and From domain | NOT PROVIDED | Registration verification, password reset, Privacy |
| C3 | Error-monitoring provider, region and DSN custody | NOT PROVIDED | Production observability, Privacy recipients |
| C4 | Backup provider, region and encryption-key custody | NOT PROVIDED | Off-site backup, restore drill, Privacy |
| C5 | Actual processor roles and contractual safeguards | NOT PROVIDED | Privacy section 6; transfer analysis |

## D. Game rights

| ID | Input | Status | Depends on / affects |
|---|---|---|---|
| D1 | Rights holder for Who's Undercover — Pass & Play | NOT PROVIDED | Publication rights, Terms IP section |
| D2 | Rights holder for Who's Undercover Live — Live Room | NOT PROVIDED | Publication rights, Terms IP section |
| D3 | Rights holder for Archer | NOT PROVIDED | Publication rights, Terms IP section |
| D4 | Rights holder for Neon Snake | NOT PROVIDED | Publication rights, Terms IP section |
| D5 | Cartridge/assets licence for each target game | NOT PROVIDED | Publication, redistribution, hosting |
| D6 | Redistribution and hosting permission | NOT PROVIDED | Public game runtime and launch catalogue |
| D7 | Licence restrictions, attribution and notices | NOT PROVIDED | Game pages, Terms IP section, takedown handling |

## E. Retention and deletion

| ID | Input | Status | Depends on / affects |
|---|---|---|---|
| E1 | R-095: whether a non-identifying proof of Terms/Privacy acceptance must survive account anonymisation | NOT PROVIDED | `anonymize_user()`/`UserLegalAcceptance` behavior, Privacy retention |
| E2 | If yes: permitted fields (e.g. version labels/timestamp, keyed subject reference) | NOT PROVIDED | Retention design and Privacy disclosure |
| E3 | If yes: retention period and deletion trigger | NOT PROVIDED | Retention/deletion policy and tests |
| E4 | Confirmation that current acceptance-record deletion behavior is acceptable if E1 is no | NOT PROVIDED | R-095 closure |

No change to `anonymize_user()` or `UserLegalAcceptance` is authorized by this
register.

## F. Infrastructure

| ID | Input | Status | Depends on / affects |
|---|---|---|---|
| F1 | Production domain and game subdomain | NOT PROVIDED | `ALLOWED_HOSTS`, cookies, canonical URLs, TLS |
| F2 | Hosting/server and capacity | NOT PROVIDED | Production deploy, performance/SLO evidence |
| F3 | TLS certificates and DNS ownership | NOT PROVIDED | HTTPS, HSTS, nginx, launch |
| F4 | Trusted proxy CIDRs and XFF topology | NOT PROVIDED | Client IP, throttling, security logs |
| F5 | SMTP/email transport and deliverability setup (SPF/DKIM/DMARC) | NOT PROVIDED | Verification/reset, bounce handling |
| F6 | Monitoring/alert destination and on-call ownership | NOT PROVIDED | R-074/R-075 alerting, production operations |
| F7 | Off-site backup destination and passphrase custody | NOT PROVIDED | Backup target, restore drill, RPO/RTO evidence |
| F8 | Staging topology, allowlist and acceptance window | NOT PROVIDED | Staging browser/API gate, final QA |

## Gate summary

| Gate | Status | Evidence needed |
|---|---|---|
| Legal texts and controller identity | NOT PROVIDED | A1–A6, B1–B11 approved |
| Version labels | NOT PROVIDED | B4/B5 approved; current deployed defaults remain `draft` |
| Providers/processors | NOT PROVIDED | C1–C5 selected and reviewed |
| Game rights | NOT PROVIDED | D1–D7 confirmed per target game |
| Retention/deletion (R-095) | NOT PROVIDED | E1–E4 owner/legal decision |
| Production/staging infrastructure | NOT PROVIDED | F1–F8 supplied and verified |

Until these are supplied, the production fail-closed gate and the legal
placeholders remain intentional blockers. No legal approval or Production
Ready claim is made by this register.

Linked risks: R-094 (draft/placeholder legal approval), R-095 (acceptance
retention after anonymisation). Linked decisions: OD-LEGAL-001, OD-INFRA-001.
