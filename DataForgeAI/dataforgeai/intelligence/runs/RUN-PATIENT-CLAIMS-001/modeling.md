# Modeling proposal

## Conceptual entities

- Patient
- Provider
- Claim
- Claim line
- Service date
- Claim status

## Logical grain and keys

- Claim line grain: one current source row per `line_id`.
- Claim line foreign keys: `patient_id` and `provider_id`.
- `claim_id` remains a degenerate identifier and is not a claim-line dimension key.
- Billed and paid measures are integer cents.
- Patient and provider dimensions are derived from their source keys.

## Relationship semantics

- `claim_line.patient_id` references `patient.patient_id`.
- `claim_line.provider_id` references `provider.provider_id`.
- Relationships describe ER semantics and are not substitutes for declared transformation lineage.

## Unresolved business semantics

- No history, reversal, adjudication, currency or late-arrival semantics are inferred.
- Nullability and unknown-key behavior require customer confirmation.
