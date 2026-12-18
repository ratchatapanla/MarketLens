# Phase 3.2 — API Fix Report

Manifest: `data/staging/extraction_manifest.json`

## Nager.Date

- Endpoint: `https://date.nager.at/api/v3/PublicHolidays/2018/BR`
- Status: **verified_existing**
- Holiday items: 14
- Saved path: `data/raw/holidays/public_holidays_2018.json`
- Error: —

## Existing IBGE JSON inspection

- File: `data/raw/ibge/ibge_population_2018.json`
- Config URL: `https://apisidra.ibge.gov.br/values/t/6579/n3/all/v/9324/p/2018`
- Status: **verified_existing**
- Verification: **verified**
- Size: 7745 bytes
- JSON root: list
- List items including header: 28
- Data records (excluding header): 27
- Fields (11): `NC, NN, MC, MN, V, D1C, D1N, D2C, D2N, D3C, D3N`
- URL/content check: True
- Variable/year/unit: População residente estimada / 2018 / Pessoas
- Geography: Unidade da Federação (Acre; Alagoas; Amapá; Amazonas; Bahia; Ceará; Distrito Federal; Espírito Santo; Goiás; Maranhão; Mato Grosso; Mato Grosso do Sul; Minas Gerais; Paraná; Paraíba; Pará; Pernambuco; Piauí; Rio Grande do Norte; Rio Grande do Sul; Rio de Janeiro; Rondônia; Roraima; Santa Catarina; Sergipe; São Paulo; Tocantins)
- Error: —

## Manifest status

- Overall extraction timestamp: `2026-12-15T07:15:41+00:00`
- Overall status: **success**
- Sources: 11
- Success: 9; failed: 0; skipped existing: 0; verified existing: 2

## Limitations

- The IBGE JSON was inspected read-only and not rewritten. A valid match for table/variable/year does not change its state-level geographic grain.
- The SIDRA response body does not echo table ID 6579; the report checks the configured endpoint path, response variable/year/geography, and prior manifest URL provenance.
- The supplied IBGE `n3` URL returns Brazilian federative units, not municipality-level values; Olist city/postal-prefix matching remains unsupported without a verified geographic crosswalk.
- Nager holiday data is not used unless the request succeeds and its JSON schema and country/year values pass validation.
- Olist source CSVs remain unchanged; this run performs no transformation, join, or DuckDB operation.
