-- src_patient
CREATE TABLE src_patient (patient_id TEXT, birth_year INTEGER, region TEXT);

-- bronze_patient
SELECT patient_id, birth_year, region FROM src_patient

-- silver_patient
SELECT patient_id, birth_year, region FROM bronze_patient

-- hub_patient
SELECT DISTINCT sha256_key(patient_id) AS hk, patient_id, 'patient' AS record_source FROM silver_patient

-- sat_patient
SELECT h.hk AS hk, sha256_key(s.birth_year, s.region) AS hashdiff , s.birth_year, s.region FROM silver_patient s JOIN hub_patient h ON s.patient_id=h.patient_id

-- src_provider
CREATE TABLE src_provider (provider_id TEXT, specialty TEXT);

-- bronze_provider
SELECT provider_id, specialty FROM src_provider

-- silver_provider
SELECT provider_id, specialty FROM bronze_provider

-- hub_provider
SELECT DISTINCT sha256_key(provider_id) AS hk, provider_id, 'provider' AS record_source FROM silver_provider

-- sat_provider
SELECT h.hk AS hk, sha256_key(s.specialty) AS hashdiff , s.specialty FROM silver_provider s JOIN hub_provider h ON s.provider_id=h.provider_id

-- src_claim_line
CREATE TABLE src_claim_line (line_id TEXT, claim_id TEXT, patient_id TEXT, provider_id TEXT, service_date TEXT, billed_cents INTEGER, paid_cents INTEGER, status TEXT);

-- bronze_claim_line
SELECT line_id, claim_id, patient_id, provider_id, service_date, billed_cents, paid_cents, status FROM src_claim_line

-- silver_claim_line
SELECT line_id, claim_id, patient_id, provider_id, service_date, billed_cents, paid_cents, status FROM bronze_claim_line

-- hub_claim_line
SELECT DISTINCT sha256_key(line_id) AS hk, line_id, 'claim_line' AS record_source FROM silver_claim_line

-- sat_claim_line
SELECT h.hk AS hk, sha256_key(s.claim_id, s.patient_id, s.provider_id, s.service_date, s.billed_cents, s.paid_cents, s.status) AS hashdiff , s.claim_id, s.patient_id, s.provider_id, s.service_date, s.billed_cents, s.paid_cents, s.status FROM silver_claim_line s JOIN hub_claim_line h ON s.line_id=h.line_id

-- link_claim_line
SELECT DISTINCT sha256_key(line_id, patient_id, provider_id) AS link_hk, sha256_key(line_id) AS fact_hk, sha256_key(patient_id) AS patient_hk, sha256_key(provider_id) AS provider_hk FROM silver_claim_line

-- bv_claim_line
SELECT h.line_id AS line_id, s.claim_id AS claim_id, s.service_date AS service_date, s.billed_cents AS billed_cents, s.paid_cents AS paid_cents, s.status AS status, l.patient_hk AS patient_hk, l.provider_hk AS provider_hk FROM hub_claim_line h JOIN sat_claim_line s ON h.hk=s.hk JOIN link_claim_line l ON h.hk=l.fact_hk

-- dim_patient
SELECT h.hk AS patient_hk, h.patient_id AS patient_id, s.birth_year AS birth_year, s.region AS region FROM hub_patient h JOIN sat_patient s ON h.hk=s.hk

-- dim_provider
SELECT h.hk AS provider_hk, h.provider_id AS provider_id, s.specialty AS specialty FROM hub_provider h JOIN sat_provider s ON h.hk=s.hk

-- fact_claim_line
SELECT line_id, claim_id, service_date, billed_cents, paid_cents, status, patient_hk, provider_hk FROM bv_claim_line

-- report_claim_line
SELECT f.line_id AS line_id, f.claim_id AS claim_id, f.service_date AS service_date, f.billed_cents AS billed_cents, f.paid_cents AS paid_cents, f.status AS status, f.patient_hk AS patient_hk, f.provider_hk AS provider_hk, d0.patient_id AS patient_patient_id, d0.birth_year AS patient_birth_year, d0.region AS patient_region, d1.provider_id AS provider_provider_id, d1.specialty AS provider_specialty FROM fact_claim_line f LEFT JOIN dim_patient d0 ON f.patient_hk=d0.patient_hk LEFT JOIN dim_provider d1 ON f.provider_hk=d1.provider_hk
