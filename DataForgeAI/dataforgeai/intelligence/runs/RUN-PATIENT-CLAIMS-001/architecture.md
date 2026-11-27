# Architecture proposal

Pattern: lakehouse medallion with Raw Vault hubs, satellites and links, followed by a Business Vault view and gold dimensional presentation.

## Layer responsibilities

- `source`: fictional source snapshot tables.
- `bronze`: pass-through source snapshots.
- `silver`: standardized snapshot pass-through.
- `raw_vault`: hubs, satellites and links keyed by SHA-256-derived hashes.
- `business_vault`: claim-line snapshot integration.
- `gold`: patient, provider and claim-line dimensional presentation.

## Decisions

1. Preserve stable source logical IDs: `patient`, `provider` and `claim_line`.
2. Use `claim_line.line_id` as the fact grain.
3. Use `claim_id` as a descriptive/degenerate identifier, not a dimension grain.
4. Keep `status` descriptive because the evidence explicitly requires statuses not to imply an approved-only filter.
5. Model Raw Vault snapshot structures as review-only SQL; no CDC, load timestamps or historical SCD behavior is inferred.

## Alternatives

- A normalized relational model was rejected for this evidence because the requested architecture explicitly requires Vault and dimensional presentation.
- Direct source-to-gold transformations were rejected because they would omit the declared bronze, silver and Vault layers.

## Security and deployment

- No production data or secrets are used.
- Synthetic fixtures are sufficient only for local structural checks.
- Human review is required before production materialization, promotion or deployment.
