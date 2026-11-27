# Discovery evidence

Scope: fictional patient claims analytics only. The repository provides three evidence files:

- `dataforgeai/examples/business_need.md`: reporting grain, requested architecture, measures and unresolved history questions.
- `dataforgeai/examples/requirements.json`: project, grain, dimensions, measures and architecture selection.
- `dataforgeai/examples/source_dictionary.json`: patient, provider and claim-line source names and types.
- `dataforgeai/examples/fixtures.json`: synthetic rows used only for local deterministic checks.

## Findings

- One current claim line is the stated grain; `line_id` is the source key.
- `claim_id` is a claim identifier and not the claim-line grain.
- Patient and provider are dimensions referenced by `claim_line.patient_id` and `claim_line.provider_id`.
- Billed and paid amounts are integer cents.
- Status is descriptive and must not be treated as a filter for approved-only reporting.
- The declared target architecture is `lakehouse_vault_star`: source, bronze, silver, Raw Vault, Business Vault and gold dimensional layers.

## Unknowns and blockers

- No approved model or registry exists in this repository.
- History, reversals, adjudication events, currency, unknown keys and late-arrival behavior require customer confirmation.
- Source `birth_year` and patient/provider snapshot semantics are not defined.
- This proposal does not establish production historization or deployment readiness.
