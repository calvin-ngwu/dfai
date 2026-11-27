# Engineering proposal

The generated proposal uses the repository's SQLite-compatible sample SQL generation and includes 21 datasets across source, bronze, silver, Raw Vault, Business Vault and gold layers.

## Proposed implementation

- Candidate: `dataforgeai/intelligence/runs/RUN-PATIENT-CLAIMS-001/candidate.json`
- SQL: `dataforgeai/intelligence/runs/RUN-PATIENT-CLAIMS-001/proposed/claims.sql`
- Synthetic checks: `dataforgeai/intelligence/runs/RUN-PATIENT-CLAIMS-001/validation.json`

## Engineering limitations

- SQL is a review artifact, not executable production DDL/DML.
- No load timestamps, CDC, incremental merge, SCD logic or reversal handling are asserted.
- No native repository code paths are changed.
- The fixture checks run only in the repository's isolated SQLite sample engine.
