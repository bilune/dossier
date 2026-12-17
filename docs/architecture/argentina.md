# dossier Argentina: country module architecture

This is the reference architecture for dossier's Argentine country module. ADRs in `docs/adr/` and OpenSpec specs in `openspec/specs/` are authoritative where they differ from it. The prototype substitutions are recorded in ADR 0017 (`docs/adr/0017-prototype-infrastructure-substitutions.md`).

Source IDs (`AR-...`) and tiers come from [sources-ar.md](sources-ar.md). The platform this module plugs into is described in [c4.md](c4.md); the public API in [api-model.md](api-model.md); terms in the [glossary](../glossary.md). Facts about Argentine sources that are not fully confirmed are marked **(verify)**.

---

## One-page summary

**Thesis.** Argentina is a country pack on the shared Rails + Python platform. It uses the same `POST /submissions` with `country_code: "ar"`, the same lifecycle (`pending → processing → needs_review | pending_rfi | approved | rejected`), the same check model (`pass / fail / warn / unverified`), and the same policies, webhooks and reports. The Argentine parts are (a) a set of Argentine source connectors, (b) Argentine document schemas, (c) Argentine rules (CUIT, legal forms, 10% beneficial-owner threshold, poderes), and (d) an Argentine eval set.

**Argentine reality that shapes the design.**

- Tax data is the backbone, and Argentina's bulk data is good. ARCA (ex-AFIP) web services give CUIT status, activities, addresses, regimes and a deceased flag (`AR-ARCA-CI`, up to 250 CUITs per call) and map DNI → CUIT/CUIL (`AR-ARCA-A13`), behind WSAA with an X.509 certificate tied to the operator's own CUIT. `AR-ARCA-APOC` (apócrifos) can be mirrored in full. `AR-RNS-BULK` (national entity index) and `AR-IGJ-BULK` (CABA, officers **with DNI**) are free CC-BY bulk downloads we mirror locally.
- Registries with filings are fragmented (IGJ for CABA, 23 provincial bodies, mostly manual). A CABA-heavy launch is credible; provinces are Tier 3.
- No queryable source has shareholders or UBOs. ARCA's beneficial-owner register (`AR-ARCA-RPBF`, RG 5529/2024, 10%) is closed to third parties, and IGJ keeps UBO filings out of the public file (RG IGJ 12/2026). Documents and the sworn declaration carry ownership, and sources corroborate it.
- Argentina has no remote proof that the applicant controls the CUIT (no e-signature serial check a third party can query). Proposed substitute: a layered control proof (officer match in IGJ/acta + identity check of the rep + bank-account titularity matching the CUIT).
- ARCA has outages, especially near tax deadlines. The pipeline must finish a case with "source unavailable, re-check scheduled" instead of blocking.
- No official PEP list exists (`AR-UIF-PEP`: Res. UIF 35/2023 amended by 192/2024 defines categories and requires a sworn statement). PEP = vendor list + sworn declaration, seeded by `AR-OA-DDJJ`.
- RENAPER (`AR-RENAPER-SID`) requires a convenio and a legitimate-interest review, and it bans passing the service to third parties. That collides with a B2B API, so identity has to be designed around it (§7).
- The likely first buyers are regulated: payment service providers and non-bank lenders under Res. UIF 200/2024; banks under Res. UIF 14/2023 (art. 23 lists the KYB data points, which sets our required fields).

**MVP scope.** Legal entities SA, SRL and SAS, CABA first. Checks: CUIT validity + ARCA status/activities, apócrifos, document validation and extraction (estatuto/contrato social, acta de designación de autoridades, registro de accionistas, constancia de inscripción, DNI, poder, RPBF self-extract), applicant authority and control proof, beneficial owners at 10% from documents + declaration, screening (`AR-REPET` + `AR-UN-OFAC` + vendor PEP/adverse media), `AR-BCRA-CDEU` (debts + cheques rechazados) on the company and every person. Persona humana con CUIT (monotributistas) as a "lite" path in a later phase (same ARCA service covers them). Cooperativas, asociaciones civiles, fundaciones, foreign branches: accepted but routed to `needs_review`.

**Main decisions.**

1. All connectors sit behind one interface, each with cache + freshness policy, circuit breaker (ARCA's `dummy` health method feeds it), rate limit, and a raw snapshot stored as evidence (hash, URL, timestamp).
2. Bulk first: mirror `AR-RNS-BULK`, `AR-IGJ-BULK`, `AR-ARCA-APOC` and sanctions lists locally; call live services only for what must be live (ARCA status, BCRA). The IGJ mirror also gives a CABA reverse person search (officer DNI → companies).
3. A durable per-submission workflow keeps explicit state in Postgres. A source outage produces `unverified` checks and a scheduled re-check, so a case never gets stuck.
4. The decision engine applies deterministic rules to typed, grounded facts. LLMs extract and explain; they do not approve. Auto-approve only when every critical check is `pass` from an authoritative or grounded source and policy allows it.
5. dossier builds the company layer (ARCA, bulk mirrors, BCRA, documents, entity resolution, ownership, decisions). For identity, dossier does not resell RENAPER: it accepts the customer's own IDV/RENAPER result, or calls a licensed vendor under the customer's account; an own convenio only after legal review. Bureau data (Nosis/Veraz) is an optional paid module.

**Biggest risks.** ARCA access terms at KYB volume (no published quotas); RENAPER no-resale clause; no remote proof of CUIT control; provincial registry gaps; labeled data scarcity; PII leaving the country for LLM calls.

---

## 1. Scope of the Argentine MVP

### 1.1 Entity types

| Entity type | CUIT prefix | MVP? | Why |
|---|---|---|---|
| **SA** (sociedad anónima) | 30/33/34 | Yes | Most common for mid/large companies; estatuto + actas carry directors. IGJ keeps no shareholder registry for SAs, so ownership must come from the libro de registro de acciones extract or a declaration. |
| **SRL** | 30/33/34 | Yes | Most common SME form; partners (socios) and cuotas are in the contrato social and its amendments, which are published in the Boletín Oficial. |
| **SAS** (Ley 27.349) | 30/33/34 | Yes | Popular with startups and fintech merchants since 2017; simpler instrument (often a standard model). Registered wherever the seat is; in Córdoba they are 79% of new companies ([sources-ar.md](sources-ar.md) §2.3), which matters once provinces are in scope. IGJ treatment of SAS changed several times since 2020 **(verify current regime)**. |
| **Persona humana con CUIT** (monotributista / responsable inscripto) | 20/23/24/27 | Later phase | Large share of merchant onboarding. `AR-ARCA-CI` covers them (Monotributo block, deceased flag). Simpler KYB (ARCA status + DNI + activity) but identity is the whole check, so it waits for the identity design in §7. |
| Cooperativas, mutuales (INAES), asociaciones civiles, fundaciones | 30/33 | Accept, route to review | Different registries (INAES, IGJ civil section), different governance documents. Low volume for fintech onboarding. |
| Sucursales de sociedades extranjeras (art. 118/123 LGS) | 30 | Accept, route to review | Ownership leads outside Argentina; cross-border graph is a later phase. |

CUIT check-digit validation (mod 11) and prefix-to-type consistency run at submission creation, synchronously, and reject obvious errors with a 422 before any paid lookup.

### 1.2 Checks

The platform check names (`ownership`, `applicant_authorization`, `applicant_identity`, `watchlists`, document check codes, tax status) are shared across countries ([api-model.md](api-model.md)). Argentina adds country check codes.

| Check | Argentine implementation | Primary source | Outcome rules (default policy) |
|---|---|---|---|
| `business_existence` / tax status | CUIT exists, `estadoClave` active, not deceased (personas humanas), legal form, fiscal + legal address, activities, regime (IVA/Ganancias/Monotributo) | `AR-ARCA-CI` (live) + `AR-RNS-BULK` (mirror, fallback for name/type/address) | `pass` active; `fail` inactive/cancelled/deceased; `warn` address mismatch or RNS address status "INEXISTENTE - DESCONOCIDO"; `unverified` ARCA down and no fresh cache |
| `arca_match` | Constancia de inscripción PDF fields vs ARCA live data | Document + `AR-ARCA-CI` | `fail` on CUIT/name mismatch; `warn` if constancia older than policy window (e.g. 30 days) |
| `registry_existence` | Incorporation evidence: IGJ record (CABA), RNS record (national, tax-derived), registration stamp on the estatuto; later BO edict | `AR-IGJ-BULK`, `AR-RNS-BULK`, document; `AR-BORA` (Tier 2) | `pass` IGJ record or RNS record + matching inscription data on the estatuto; `warn` only document evidence (provincial, `AR-PROV-REG` not online) |
| Document checks | Type, required fields, legibility, CUIT/name match, expiry/recency, inscription data (número de inscripción, libro, tomo) | Documents | Shared document-check semantics |
| `applicant_authorization` | Applicant is a director/gerente in force (acta de designación within mandate period) or holds a poder with sufficient powers, not expired, granted by someone with authority; for CABA, officer cross-checked against IGJ authorities by DNI | Estatuto + acta + poder + `AR-IGJ-BULK` | `pass` grounded (and IGJ-corroborated in CABA); `warn` mandate expired but no newer acta, or acta officer not in IGJ dump yet (semester lag); `fail` no authority |
| `control_proof` | Layered evidence that the applicant really acts for the company (see §2.7) | IGJ/acta officer match + identity check + bank-account titularity | `pass` ≥ 2 independent signals; `warn` 1 signal; `unverified` none available |
| `applicant_identity` | DNI document validity + PDF417 barcode cross-check; DNI → CUIL via `AR-ARCA-A13`; RENAPER data/face match only through the customer's own result or a licensed vendor (§7) | DNI, `AR-ARCA-A13`, `AR-RENAPER-SID` (indirect) | `pass` with RENAPER match; `warn` document-only; `unverified` if policy requires RENAPER and none supplied |
| `ownership` | Beneficial owners at **10%** (direct or indirect) or control by other means; if none, senior managing official | Documents (estatuto, actas, registro de accionistas, RPBF self-extract) + DDJJ beneficiario final. `AR-ARCA-RPBF` is not queryable | `warn` if declared ≠ derived, or chain contains foreign entity; `fail` if no natural person identified |
| `watchlists` | Entity + all directors, partners, BOs, applicant vs UN, OFAC, EU/UK, RePET national designations; PEP; adverse media | `AR-UN-OFAC`, `AR-REPET` (local mirrors) + vendor | Any hit above threshold → `warn` with similarity score (e.g. "OFAC SDN, 72% name similarity") |
| `pep` (or part of `watchlists`) | PEP vendor hit + customer-collected DDJJ PEP (`AR-UIF-PEP`, Res. UIF 192/2024) + `AR-OA-DDJJ` seed (Tier 2) | Vendor + document | Self-declared PEP → `warn` (enhanced due diligence is the customer's call) |
| `credit_signal` (optional) | Situation 1-6 per lender, 24-month history, **cheques rechazados with cause**, `situacionJuridica` (concordatos), for the company and every officer/BO CUIT | `AR-BCRA-CDEU` (free, no auth) | Informational; `warn` at situation ≥ 3, unpaid rejected checks or a concordato. Not a KYB pass/fail by default. |
| `apocryphal_invoicer` | CUIT of the company or any officer listed as apócrifo | `AR-ARCA-APOC` (full list mirrored nightly + daily deltas) | `fail` if listed (policy can downgrade to `warn`). ARCA's "contribuyentes no confiables" base (`AR-ARCA-NOCONF`) cannot be queried per CUIT, so it remains a gap with no check. |

### 1.3 What the customer sends

**Required fields follow the buyer's regulation.** Res. UIF 14/2023 art. 23 (banks) lists razón social, fecha y número de inscripción registral, CUIT, estatuto actualizado, legal reps/attorneys, nómina del órgano de administración, titularidad del capital social and beneficiarios finales; art. 25 allows remote, automated verification. Res. UIF 200/2024 (PSPs and non-bank credit providers, the most likely first customers) applies a similar regime. The `pol_ar_*` policies are built from these lists, one per segment.

Same submission shape as other markets (`country_code: "ar"`), with Argentine identifiers in the country-specific fields:

```json
{
  "country_code": "ar",
  "external_id": "merchant-8812",
  "policy_id": "pol_ar_default",
  "business": {
    "tax_id": "30-71234567-1",
    "legal_name": "Ejemplo Pagos S.R.L.",
    "entity_type": "srl",
    "jurisdiction": "caba"
  },
  "applicant": { "dni": "28123456", "cuit_cuil": "20-28123456-1", "name": "..." },
  "documents": ["doc_...estatuto", "doc_...acta_designacion", "doc_...constancia_cuit", "doc_...dni_frente", "doc_...poder"]
}
```

`jurisdiction` matters because the registry differs (IGJ for CABA, DPPJ for Buenos Aires province, provincial registries elsewhere). If not sent, it is inferred from the ARCA fiscal address and the estatuto.

**Argentine document types (`document_type` values):** `estatuto` / `contrato_social` (and `instrumento_constitutivo_sas`), `modificacion_estatuto`, `acta_designacion_autoridades` (acta de asamblea + acta de directorio de distribución de cargos), `constancia_inscripcion_arca`, `dni` (front/back), `poder` (escritura de poder), `registro_acciones` / `nomina_socios`, `ddjj_beneficiario_final`, `rpbf_extract` (the company's own extract from `AR-ARCA-RPBF`, which only the company can obtain and share), `ddjj_pep`, `certificado_vigencia` (where the province issues one), `constancia_cbu` (bank account certificate), `proof_of_address`.

### 1.4 What dossier returns

Submission status + `business` object (populated `owners[]` with `ownership_percentage`, `legal_representatives[]` with `powers[]` whose `type` vocabulary follows the market's corporate law) + checks + report. Argentine `powers[].type` vocabulary: `administracion`, `disposicion`, `bancario` (abrir/operar cuentas), `judicial`, `general_amplio`, `especial` (scope string), with `valid_until` and `granted_by`. Per-field `source` and evidence pointers in the report.

---

## 2. Component architecture

### 2.1 Component diagram

```mermaid
flowchart LR
  subgraph Client
    C[Customer backend] -->|REST API, webhooks| API
    W[Upload widget] --> API
  end

  subgraph Rails["Rails monolith"]
    API[Public API v1<br/>submissions, documents, checks, reports]
    POL[Policy service<br/>per account / per submission]
    WF[Submission workflow<br/>state machine + jobs]
    DEC[Decision engine<br/>rules over facts]
    REV[Review console<br/>Hotwire, click-to-source]
    REP[Report generator<br/>AR templates]
    AUD[(Evidence store<br/>append-only)]
  end

  subgraph Py["Python AI layer"]
    CLS[Doc classifier + page router]
    EXT[AR extractors<br/>estatuto, acta, poder, DNI, constancia]
    VER[Grounding verifier<br/>span check + validators]
    OWN[Ownership graph builder<br/>10% rule, chains]
    ER[Entity resolution<br/>CUIT, names, legal forms]
    SCR[Screening matcher<br/>Spanish name fuzzy]
    GW[LLM gateway<br/>OpenAI / Anthropic / Groq / Azure]
  end

  subgraph AR["AR connectors - Tier 1"]
    ARCA["ARCA WS via WSAA cert<br/>AR-ARCA-CI (250 CUITs/call)<br/>AR-ARCA-A13 (DNI to CUIT)"]
    APOC["AR-ARCA-APOC<br/>full list + daily deltas"]
    BULK["AR-RNS-BULK + AR-IGJ-BULK<br/>bulk mirror (CKAN)"]
    BCRA["AR-BCRA-CDEU<br/>debts + cheques rechazados"]
    LISTS["AR-UN-OFAC bulk +<br/>AR-REPET national additions"]
    VEND["Vendors: PEP/adverse media;<br/>identity via customer or licensed vendor"]
  end

  subgraph AR2["AR connectors - Tier 2/3 (after MVP)"]
    BO["AR-BORA crawler<br/>2nd section notices"]
    IGJX["AR-IGJ-VISTAS / AR-IGJ-TAD"]
    PROV["AR-PROV-REG<br/>by demand"]
    BUR["AR-VND-NOSIS / VERAZ"]
  end

  CACHE[(Source cache<br/>freshness per field)]
  LOCAL[(Local AR index<br/>RNS, IGJ officers by DNI,<br/>apócrifos, lists, BO notices)]

  API --> WF
  WF --> POL
  WF --> CLS --> EXT --> VER --> ER
  ER --> OWN
  ER --> LOCAL
  WF --> ARCA & BCRA & VEND
  WF --> SCR
  SCR --> LOCAL
  APOC & BULK & LISTS --> LOCAL
  BO --> LOCAL
  IGJX & PROV & BUR --> CACHE
  ARCA & BCRA & VEND --> CACHE
  EXT --> GW
  VER --> DEC
  OWN --> DEC
  SCR --> DEC
  ARCA --> DEC
  DEC --> WF
  WF --> REV
  WF --> REP
  ARCA & BO & EXT & DEC --> AUD
```

Rails owns the API, tenancy, workflow state and review UI; Python owns document AI and connectors ([c4.md](c4.md) §3).

### 2.2 Connector layer (one interface, many sources)

Every source implements the connector contract in [c4.md](c4.md) §6.4, whatever the country. Outcomes are `ok`, `not_found`, `unavailable`, `rate_limited`, `invalid_input`, `parse_error`.

Cross-cutting behaviour, implemented once in the framework:

- **Snapshots as evidence.** Every raw response (XML, JSON, HTML, PDF) is stored with SHA-256, URL/operation, timestamp and connector version. Parsed facts reference the snapshot. These snapshots make a regulator-ready report possible.
- **Cache with per-field freshness.** ARCA status: 24 h. Activities/address: 7 days. Boletín Oficial notices: immutable once published. BCRA debts: monthly (source updates monthly); BCRA rejected checks: 24 h (reported daily). Lists: on every list diff.
- **Circuit breaker per source** (open after N consecutive `unavailable` within a window; half-open probes from `probe()`). When open, the workflow does not wait: the check becomes `unverified` with reason `source_unavailable` and a re-check job is scheduled.
- **Rate limits and fairness.** Token bucket per source and per tenant, so one customer's backfill of 20,000 merchants cannot starve live onboarding. Backfills go to a low-priority queue.
- **Retries** with exponential backoff and jitter on transient errors only; task idempotency key = `(submission, check, capability, inputs_hash, run_generation)` as in the C4 dispatcher. Freshness caching is separate, keyed by connector, identifier and result scope: public results are shared, tenant-scoped results (vendor lookups under a tenant's contract) are never served to another tenant.
- **Contract tests with golden records.** Each scraper has fixtures of known entities; a nightly job runs them against production and alerts on parse drift (HTML change) before customers see it.

**ARCA specifics.**

- Auth via **WSAA** with an X.509 certificate issued by ARCA's CA under the operator's own CUIT, with each service associated in "Administrador de Relaciones de Clave Fiscal". WSAA returns a ticket de acceso (token + sign) valid ~12 hours. The connector caches the ticket and refreshes it ahead of expiry; requesting tickets too often is itself an error path, so one ticket per service per environment, shared across workers (lock in the key-value store).
- Services (Tier 1): **`AR-ARCA-CI`** (`ws_sr_constancia_inscripcion`, which replaced padrón A5): status, addresses, activities, regimes, Monotributo, deceased flag; `getPersonaList_v2` takes **up to 250 CUITs per call**, which makes backfills and periodic re-checks (monitoring) cheap. **`AR-ARCA-A13`**: by CUIT, and **by DNI → associated CUIT/CUIL** (`getIdPersonaListByDocumento`), the bridge that turns a DNI from an acta, the IGJ dump or a DNI image into a CUIT for BCRA and screening. **`AR-ARCA-APOC`** (`wsapoc`): `GetAll` + `GetAllByPublicacion` deltas, mirrored nightly. Fallback: `AR-ARCA-A10` (Tier 2). `AR-ARCA-A4` (relations: presidente, director, socio, representante) would give a tax-side officer/partner graph, but eligibility is unclear: Tier 3, ask ARCA.
- Health: ARCA's `dummy` method reports appserver/authserver/dbserver status; the breaker's half-open probe uses it.
- Access terms: the catalog warns some services need "autorizaciones y acuerdos especiales"; self-service enablement is common practice for ERP/invoicing software, but **no quotas or SLAs are published**, so confirm with ARCA before relying on it at KYB volume (§6).
- Certificate management: private key in a KMS/HSM-backed secret store, never on disk in containers; separate certs for homologación and producción; expiry alarms at 60/30/7 days; rotation runbook. Certificate expiry often causes a silent outage.
- Outages: ARCA has known instability around monthly filing deadlines. The workflow treats ARCA as "important but not blocking" (see §3).

**Bulk mirrors (Tier 1): `AR-RNS-BULK` and `AR-IGJ-BULK`.**

- `AR-RNS-BULK` (Registro Nacional de Sociedades, MinJus, sourced from ARCA's federal legal-person register, CC-BY 4.0, CKAN API, annual + semester + bimester files): CUIT, razón social, contract date, entity type, inscription number, fiscal and legal address with status, activities. National, but **no officers and no owners**. Used as the national entity index, for name ↔ CUIT resolution and as a fallback when ARCA is down.
- `AR-IGJ-BULK` (CABA only, per semester): entities, addresses, balances, assemblies and **authorities with name + DNI**. Used to corroborate officers in `applicant_authorization` and to power a **CABA reverse person search** (DNI → all companies where the person is an officer, joined to `AR-ARCA-A13` for the CUIT). Contains personal data: Ley 25.326 purpose limits apply (§6). A missing balance is not a red flag for SRLs outside art. 299 LGS.
- Freshness: semester/bimester lag. Between dumps, `AR-IGJ-VISTAS` scraping (Tier 2) and, for high-risk cases, an `AR-IGJ-TAD` informe (Tier 2, async, human-processed, 8 módulos) fill the gap.

**Boletín Oficial crawler with change detection (`AR-BORA`, Tier 2, after MVP).**

- National BO, Segunda Sección (sociedades: constitutions, amendments, director appointments, capital changes, dissolutions). Daily crawl of the day's issue (no documented public API found; issues are published as web pages and PDFs).
- Pipeline: fetch issue → split notices → classify notice type (constitución, designación, cesión de cuotas, aumento de capital, disolución) → extract entities with a small model (company name, CUIT if present, persons named with DNI/CUIT, roles, percentages) → index in the local AR index → link to entities by CUIT or normalized name.
- Change detection is natural here: the BO is an append-only event stream. New notices for an onboarded company become monitoring events later.
- It is also the practical national feed for concursos/quiebras edicts (judicial notices share the section).
- Why Tier 2 and not MVP: for CABA companies the IGJ and RNS mirrors already cover existence and officers; the BO adds history (transfers of cuotas, appointments between IGJ dumps) and a national reverse search, which is valuable but off the critical path for the first customers.
- Provincial bulletins (`AR-BO-PROV`, Tier 3) follow the same pipeline, prioritized by customer volume.

**Provincial registries (`AR-PROV-REG`, Tier 3).**

- 23 bodies (DPPJ Buenos Aires, IPJ Córdoba, IGPJ Santa Fe, DPJ Mendoza...), mostly manual or TAD-like portals; Córdoba has a public-data service spec with unknown eligibility. MVP treats them as **document-only** (the estatuto carries the inscription stamp: número, libro, tomo, folio, date) plus the RNS record. With an RNS record and matching inscription data the check passes, as in §1.2; with document evidence only it returns `warn: registry_not_online` instead of failing. Integrations are added province by province, in demand order.

### 2.3 Document pipeline (Argentine schemas)

The shared pipeline (upload with instant validation → classification → extraction → validation) gets Argentine schemas and validators from the pack.

1. **Classify + page-route.** A cheap, fast model labels document type and, for long escrituras, which pages hold the relevant clauses (objeto, capital, administración, representación, plazo de mandato). Only those pages go to the expensive extractor.
2. **OCR / layout.** Vision LLM on clean PDFs; OCR + layout model fallback for scans with stamps and signatures (escribano certifications, legalización del Colegio de Escribanos).
3. **Extract to typed schemas.** Examples:
   - `estatuto`: razón social, tipo societario, domicilio legal, jurisdicción, fecha y datos de inscripción, objeto, capital (amount, currency, number of shares/cuotas, valor nominal), suscripción por socio (for SRL/SAS at incorporation), administración (directorio/gerencia composition rules, plazo de mandato), representación legal (who signs: presidente, gerente, uso de la firma social indistinta/conjunta).
   - `acta_designacion_autoridades`: fecha de asamblea, cargos (presidente, vicepresidente, directores titulares/suplentes, gerentes, síndico), persona (name, DNI, CUIT/CUIL), inicio y vencimiento de mandato, aceptación de cargo, domicilio especial.
   - `poder`: escribano, registro notarial, fecha, otorgante (entity) and who signed for it, apoderado(s), facultades (normalized to the `powers[].type` vocabulary + raw clause), actuación conjunta/indistinta, vencimiento/revocación notes.
   - `constancia_inscripcion_arca`: CUIT, denominación, forma jurídica, domicilio fiscal, actividades, impuestos, fecha de emisión.
   - `dni`: número, apellido(s), nombre(s), fecha de nacimiento, sexo, ejemplar, fecha de vencimiento, número de trámite; PDF417 barcode decode on the front as a deterministic cross-check of the OCR.
4. **Ground and verify.** Each extracted value carries a pointer (document id, page, bounding box or text span). A verifier checks the value appears in or is derivable from the span; deterministic validators run: CUIT/CUIL mod-11, DNI barcode vs OCR, dates in order (mandate start < end), capital sums, percentages sum to 100, name match to ARCA denominación (via the shared name matcher, extended with Argentine legal suffixes: S.A., S.R.L., S.A.S., S.A.U., S.C.A., Soc. Coop. Ltda.).
5. **Tampering signals.** PDF incremental-save detection, metadata, font inconsistencies; the constancia de inscripción re-fetched from ARCA makes forgery of that document pointless (live data wins).

### 2.4 Entity resolution

- **CUIT is the primary key** for legal entities and, via CUIT/CUIL, for persons (CUIL embeds the DNI: digits 3-10). Deterministic match on CUIT/CUIL/DNI first; names only as fallback. Every person found in a document or in `AR-IGJ-BULK` gets a DNI → CUIT/CUIL resolution through `AR-ARCA-A13` (or possible CUILs computed from the DNI and confirmed), so the same person is the same node across companies and submissions.
- **Razón social normalization:** uppercase, strip accents, normalize legal form tokens ("SOCIEDAD DE RESPONSABILIDAD LIMITADA" → SRL, "S. A." → SA, "SAU"), remove punctuation, collapse "Y" vs "&", keep a separate "name core" for fuzzy match. Companies change names: keep `previous_names` from BO amendment notices.
- **Matching BO notices to entities:** many constitution edicts predate the CUIT (the company gets its CUIT after inscription), so BO notices often carry no CUIT. Match on normalized name + jurisdiction + date window + named partners/directors (DNIs often appear in SRL edicts). Output a match confidence; below threshold, show as tentative evidence to the reviewer, never as a fact.
- **Person names:** Spanish double surnames, compound first names, "de", "del", "de la", apellido de casada usage, accents and ñ, Italian/Spanish/Jewish/Arab/Korean surnames common in Argentina. Tokenized, order-insensitive comparison, with DNI as the tie-breaker whenever present.

### 2.5 Ownership (beneficial owner) graph

- **No queryable source has shareholders or UBOs.** `AR-RNS-BULK` and `AR-IGJ-BULK` carry no owners; `AR-ARCA-RPBF` is open only to agencies (MPF, judiciary, UIF, BCRA, CNV...), with the company able to share its own data with obligated subjects on request; IGJ keeps UBO declarations "reservadas", outside the public file (RG IGJ 12/2026, effective 4 Dec 2026). So ownership facts come only from documents and declarations.
- Build a graph: entity → owner (person or entity) with percentage, source and date. Sources ranked: company-supplied RPBF extract + registro de accionistas extract + latest capital-change acta > estatuto at incorporation + amendments (and BO notices of cesiones de cuotas once `AR-BORA` exists) > customer declaration (DDJJ beneficiario final). Corporate shareholders are resolved recursively by CUIT (`AR-ARCA-CI` + `AR-RNS-BULK`), and their own documents are requested via RFI.
- Indirect ownership: multiply along paths, sum across paths, cycle detection. Flag any natural person at **≥ 10%** (Res. UIF 112/2021; RG 5529/2024 for the ARCA register created by Ley 27.739). Customers in some sectors may want a different threshold, so it is a policy parameter.
- Control by other means: from estatuto clauses (voting agreements, appointment rights) when extractable; otherwise rely on the declaration.
- If no person crosses the threshold: senior managing official = presidente of the directorio or gerente(s).
- **Derived vs declared reconciliation** is the core check: if the declaration says "no BO above 10%" and documents show a 50/50 SRL, the `ownership` check is `warn` (§1.2); the default policy maps it to `pending_rfi` asking for the updated nómina de socios.
- Foreign corporate owner in the chain → `warn` and stop there in MVP (cross-border resolution, e.g. a Delaware or Uruguayan holding, is a later phase).

### 2.6 Screening

- **Lists ingested locally, diffed on change:** `AR-UN-OFAC` (UN consolidated XML straight from the issuer, OFAC SDN, EU, UK) and `AR-REPET` (Ministerio de Justicia). RePET contains the UN list plus national designations since Decreto 496/2024 (e.g. Tren de Aragua, IRGC); it has no export, so we ingest UN directly and scrape RePET only for the national additions, storing snapshots as evidence (the UIF itself recommends printing results as proof). Freeze/match procedure for obligated subjects: Res. UIF 207/2025. Local ingestion gives deterministic, auditable, cheap screening and makes re-screening on list updates trivial.
- **PEP and adverse media via vendor.** `AR-UIF-PEP` defines categories and requires the client's sworn statement, but **no list is published**. `AR-OA-DDJJ` (national executive officials' asset declarations, open data) is a seed for national PEPs (Tier 2); provincial, municipal and judicial PEPs need vendor data. A global PEP vendor sits behind the `screening.pep` capability; its Argentine coverage is tested on known provincial PEPs before it is relied on.
- Apócrifos: company and officer CUITs are checked against the local `AR-ARCA-APOC` mirror in the same pass.
- **Matching:** normalized tokens + Jaro-Winkler / token-set similarity + phonetic key tuned for Spanish (b/v, s/z/c, ll/y, silent h), with secondary attributes (DOB, nationality, DNI) to auto-dismiss obvious false positives. Every hit returns the score and the matched list entry; thresholds per list are policy parameters and are tuned on labeled hits.
- LLM role: judge adverse-media relevance and summarize why a hit is or is not the same person. A human always sees this output, and it never auto-clears a sanctions hit.

### 2.7 Control proof

Argentina has firma digital (Ley 25.506) and Clave Fiscal, but **no third-party service proves that an applicant controls a company's CUIT** ([sources-ar.md](sources-ar.md) §4, §9). Proposal, pending legal and product validation:

- **Signal 1, officer match:** the applicant's DNI matches a director/gerente in force in the extracted acta, and, for CABA, in `AR-IGJ-BULK` authorities.
- **Signal 2, identity of that person:** RENAPER data/face match of the applicant, obtained through the customer's own result or a licensed vendor (§7), so that "the person in the acta" and "the person onboarding" are the same human.
- **Signal 3, money trail:** a bank account whose titular CUIT equals the company CUIT (CBU/CVU titularity lookup or a micro-deposit confirmed by the applicant). Most first customers are PSPs and lenders that already run this check, so they can pass the result in. The access route to CBU/CVU titularity for a non-bank operator has not been researched.
- **Optional signal 4, ARCA delegation:** the company, with its own Clave Fiscal, associates the operator's CUIT as a representative for a read-only service in "Administrador de Relaciones". Only someone holding the company's Clave Fiscal can do it, which makes it the closest remote-control proof available. Whether ARCA allows a usable relation of this kind for KYB is unverified; it would add friction, so it fits high-risk cases only.

`control_proof` = `pass` with two independent signals, `warn` with one. Auto-approve requires `pass` (§2.8); `warn` sends the case to review.

### 2.8 Decision engine

- Inputs are typed facts with provenance (source, confidence, evidence pointer) and check outcomes. Rules are declarative and versioned per country pack; policies decide which checks run and their outcome mapping.
- **Auto-approve is allowed only if all are true:** CUIT active in ARCA (live or cache ≤ 24 h); not in `AR-ARCA-APOC`; entity type in MVP set; all required documents present and valid; applicant authority `pass` with grounded evidence; `control_proof` `pass`; BO identification complete with derived = declared; no screening hit above the review threshold; every critical field above its calibrated confidence threshold; policy has auto-approve enabled for `ar`.
- **Auto-reject only on hard facts:** CUIT cancelled/inexistent, confirmed sanctions match (human-confirmed), `AR-ARCA-APOC` listing if the policy says so, document proven tampered.
- **Everything else → `needs_review` (with reasons) or `pending_rfi` (with a specific, machine-generated request: "acta de designación vigente: the uploaded acta's mandate expired on 2025-04-30").**
- Confidence thresholds are calibrated per field from the eval set (reliability curves) rather than picked by hand. At launch auto-approve is **off by default**; it is enabled per customer after a data test shows the target precision on their own historical cases.
- LLM's role in the decision: writing the reviewer summary and the RFI wording from verified facts only.

### 2.9 Evidence, audit trail and reports

- Append-only evidence store (object storage with write-once retention + an index table): source snapshots, document versions, model calls (model id, prompt version, input hash, output), rule-pack version, decision, reviewer actions. Any historical case can be replayed.
- Argentine report template rendering only verified facts, each with source and timestamp, in Spanish. A regulated customer (PSP or non-bank lender under Res. UIF 200/2024, bank under Res. UIF 14/2023 as amended by 199/2024, ALyC under CNV) can drop it into their dossier; the template's sections follow art. 23 of Res. 14/2023.
- Retention: AML files are generally kept 10 years in Argentina for obligated subjects **(verify against current UIF resolution for each customer sector)**; dossier stores per customer contract and supports export + deletion at contract end.

---

## 3. End-to-end data flow for one submission

```mermaid
sequenceDiagram
  autonumber
  participant C as Customer
  participant API as Rails API
  participant WF as Workflow
  participant DOC as Python doc AI
  participant ARCA as ARCA (AR-ARCA-CI, A13)
  participant SRC as Local mirrors + APIs (RNS/IGJ, APOC, BCRA-CDEU, UN/OFAC/RePET, PEP vendor)
  participant DEC as Decision engine
  participant R as Reviewer

  C->>API: POST /submissions (country_code=ar, CUIT, applicant)
  API->>API: CUIT mod-11 + prefix vs entity_type (sync, 422 on error)
  API->>ARCA: pre-fill lookup AR-ARCA-CI (cache-first, 2s timeout)
  alt ARCA ok
    ARCA-->>API: denominación, forma jurídica, estado, domicilio
  else ARCA down / breaker open
    API->>SRC: fallback pre-fill from AR-RNS-BULK mirror (flagged as mirror data)
  end
  API-->>C: 201 sub_... (pending)
  C->>API: POST /documents (estatuto, acta, registro acciones, constancia, DNI, poder, DDJJ BO/PEP)
  API->>DOC: instant validation (type, legibility, CUIT/name)
  DOC-->>API: document.validated or errors
  API-->>C: webhook document.validated
  C->>API: POST /submissions/:id/run
  API->>WF: start (status=processing)
  par documents
    WF->>DOC: classify, page-route, extract, ground, verify
    DOC-->>WF: typed facts + evidence pointers
  and sources
    WF->>ARCA: constancia (company) + A13 DNI to CUIL (each person)
    WF->>SRC: IGJ officers by DNI, APOC, BCRA debts + cheques (all CUITs), lists, PEP vendor
    C-->>WF: optional customer-supplied identity and CBU titularity results
  end
  WF->>WF: entity resolution + ownership graph (10%, docs + DDJJ) + control proof
  WF->>DEC: facts + check results + policy
  alt all critical pass and auto-approve enabled
    DEC-->>WF: approved
  else missing or inconsistent customer info
    DEC-->>WF: pending_rfi + specific requests
    WF-->>C: webhook submission.status_updated (pending_rfi)
    C->>API: upload new doc / update fields
    API->>WF: re-run only affected checks
  else source unavailable or ambiguous
    DEC-->>WF: needs_review (checks unverified, re-check scheduled)
    WF->>ARCA: scheduled re-check (backoff up to N hours)
    ARCA-->>WF: result
    WF->>DEC: re-evaluate (may upgrade to approved per policy)
  end
  WF-->>C: webhook submission.status_updated
  R->>API: review in console, PUT /submissions/:id/status
  API->>API: append decision + evidence to audit log
```

### Async handling when a source is down

- **Mirrors keep most checks alive.** RNS/IGJ, apócrifos and sanctions are local, so an outage only hits ARCA live status and BCRA. When ARCA is down, name/type/address can come from the `AR-RNS-BULK` mirror, flagged as mirror data (not enough for auto-approve).
- **Policy decides whether a missing source blocks.** Default for `ar`: ARCA status is required for auto-approve, so if ARCA is down the case lands in `needs_review` with `business_existence: unverified (source_unavailable)` and a scheduled re-check. If ARCA comes back within the re-check window and everything else passes, the engine can move it to `approved` and fire `submission.status_updated` again.
- **Customer-facing behaviour:** synchronous endpoints that need ARCA return 503 + `Retry-After`; async runs never fail because of ARCA.
- **Re-check budget**: exponential backoff up to e.g. 24 h; after that, the check stays `unverified` and the case requires a human.
- **Health dashboards per country and per source**, and a status page entry per source dependency.

### The `pending_rfi` loop

- RFIs are generated from failed or missing facts, one item per gap, with a machine-readable code and a Spanish human-readable message the customer can show to its merchant (e.g., `rfi.acta_designacion_expired`, `rfi.poder_insufficient_powers`, `rfi.bo_declaration_mismatch`, `rfi.constancia_too_old`, `rfi.rpbf_extract_missing`, `rfi.control_proof_needed`).
- When the customer responds (new document or updated fields), the workflow re-runs only the checks whose inputs changed (dependency graph between checks and facts), so a new acta does not re-run screening of unchanged people.
- Metric: RFI rate and RFI rounds per approved case, by RFI code. Much of the customer value comes from this loop: fewer incomplete applications reaching an analyst.

---

## 4. Data model additions and API changes

### 4.1 Tables

| Table | Purpose | Key columns |
|---|---|---|
| `source_snapshots` | Raw evidence from any connector, any country | `id`, `connector`, `operation`, `identifier`, `country`, `fetched_at`, `sha256`, `storage_key`, `connector_version`, `status` |
| `facts` | Parsed facts pointing to a snapshot or document span ([c4.md](c4.md) §5.1) | `id`, `subject`, `field`, `value_json`, `source_kind` (registry, tax, document, declaration, vendor), `source_ref`, `confidence`, `observed_at` |
| `ar_bo_notices` | `AR-BORA` notices index (Tier 2, created when the crawler ships) | `id`, `bulletin` (nacional, pba, cba...), `published_on`, `notice_type`, `company_name_raw`, `company_name_norm`, `cuit` (nullable), `persons_json`, `snapshot_id` |
| `ar_registry_entities` | Mirror of `AR-RNS-BULK` + `AR-IGJ-BULK` entities | `cuit`, `name_norm`, `legal_form`, `jurisdiction`, `inscription_json`, `address_status`, `source` (rns/igj), `dataset_version` |
| `ar_registry_officers` | Mirror of `AR-IGJ-BULK` authorities (CABA), indexed by DNI for reverse person search | `igj_correlativo`, `entity_cuit`, `name_raw`, `name_norm`, `doc_type`, `doc_number`, `role`, `cuit_cuil` (resolved via `AR-ARCA-A13`), `dataset_version` |
| `ar_apoc_entries` | Mirror of `AR-ARCA-APOC` | `cuit`, `published_on`, `status`, `snapshot_id`, `synced_at` |
| `watchlist_entries` | Locally ingested lists (shared across countries) | `list` (repet, un, ofac...), `entry_id`, `names[]`, `dob`, `ids_json`, `version`, `active` |
| `ownership_edges` | Graph edges per submission (and later per entity) | `submission_id`, `owner_ref`, `owned_ref`, `percentage`, `control_type`, `fact_id` |
| `source_health` | Breaker state and probe results | `connector`, `state`, `last_ok_at`, `error_rate` |
| `recheck_jobs` | Scheduled re-checks after outages | `submission_id`, `check_code`, `attempt`, `next_run_at` |
| `rule_packs` | Versioned decision rules per country/policy | `country`, `version`, `definition_json`, `activated_at` |

Argentina-specific fields live in country-scoped JSON on shared objects, not in new columns on core tables.

### 4.2 API changes (all additive)

- `country_code: "ar"` accepted where `ar` is enabled for the account.
- `entity_type` values: `sa`, `srl`, `sas`, `persona_humana`, `cooperativa`, `asociacion_civil`, `fundacion`, `sucursal_extranjera`.
- `document_type` values listed in §1.3; check codes `arca_match`, `credit_signal`, `apocryphal_invoicer` appear only on `ar` submissions. Clients must ignore unknown check codes (compatibility rule in [api-model.md](api-model.md)).
- Person identifiers: `dni`, `cuit_cuil` (CUIL filled by dossier from `AR-ARCA-A13` when only the DNI is known).
- Optional customer-supplied evidence inputs: `identity_verification` (vendor, result, reference id, timestamp, for customers running their own RENAPER/IDV) and `bank_account` (CBU/CVU + titularity result) feeding `applicant_identity` and `control_proof`.
- `powers[].type` Argentine vocabulary (§1.4).
- Check results carry an optional `reason_code` (e.g. `source_unavailable`, `registry_not_online`) and `evidence[]` (snapshot/document refs).
- Optional webhook `submission.checks_updated` for re-checks after outages. Opt-in, so existing webhook consumers see nothing new.
- Optional Argentine lookup endpoints: `GET /ar/companies/{cuit}` (ARCA + RNS/IGJ mirror + BCRA + apócrifos summary) and `GET /ar/people?dni=` (CABA reverse search over `AR-IGJ-BULK` officers, nationwide only once `AR-BORA` exists). Useful for pre-fill. Later phase.
- Report templates: `GET /reports/templates?country=ar` returns the Spanish AR template.

---

## 5. Evaluation

### 5.1 Building a labeled Argentine dataset

- **Customer data tests are the dataset.** Early customers share past approved/rejected cases (with their analysts' decisions) under a DPA that allows use for evaluation; 300-500 historical cases is the starting target.
- **Stratify**: entity type (SA/SRL/SAS), jurisdiction (CABA vs provinces), document quality (native PDF, scan, phone photo), age of company, with/without poder, with corporate owners.
- **Annotation**: field-level labels on documents by trained annotators (Argentine paralegals), double annotation on 20%, adjudication, inter-annotator agreement tracked per field. If humans agree 92% on "facultades del apoderado", a model claim of 98% is suspicious.
- **Synthetic supplements** for rare cases (expired mandates, insufficient powers, BO mismatches), clearly flagged and never used to report headline accuracy. A fully synthetic set with known ground truth is planned for development and CI.
- **Public-data cases**: SRL constitutions in the Boletín Oficial give free, real text for extraction of partners, capital and gerentes, useful for bootstrapping before customer data arrives.
- Store golden sets versioned, PII-protected, in-region if required (§6), with access logged.

### 5.2 Metrics

| Level | Metric | Starting target (to be set with data) |
|---|---|---|
| Field | Exact / normalized match per field, weighted by criticality (CUIT, names, DNI, percentages, mandate dates, powers) | Critical fields ≥ 98%, with abstention allowed |
| List | Precision/recall/F1 for directors, partners, apoderados, BOs | BO recall is the one that matters most (missing a 10% owner is worse than an extra row) |
| Document | "All critical fields correct" rate | Tracked per doc type |
| Grounding | % of report facts with valid evidence pointer; fabrication rate | 100% pointers; fabrication ≈ 0, penalized more than omission |
| Decision | Agreement with analyst decisions (Cohen's kappa), confusion matrix approved/review/rejected | Report per customer |
| Auto-approve | **Precision of auto-approve** (share of auto-approved cases an analyst would also approve), on audited samples | ≥ 99% before enabling for a customer |
| Coverage | Straight-through rate (auto-decided share) | Grows as precision holds; never traded against precision |
| Operations | RFI rate and rounds, time to decision p50/p95, reviewer minutes per case, source availability, cost per case | Weekly |
| Screening | Hit rate, false positive rate after review, missed-hit audits | Tuned per list |

### 5.3 Regression evals

- Every change to a prompt, model, extractor schema, OCR engine, rule pack or connector parser runs the AR eval suite in CI. Blocking on any critical-field regression beyond noise (bootstrap confidence intervals), non-blocking report for the rest.
- **Model upgrades go through shadow mode**: new model runs on live traffic in parallel, results compared, no customer impact, promoted per document type.
- Online labels: reviewer corrections in the console are captured as structured labels and flow back into the golden set (with sampling to avoid bias toward hard cases only).
- Monthly audit sample of auto-approved cases reviewed blind by an analyst.

---

## 6. Compliance and security

- **Ley 25.326 (personal data protection) and AAIP rules.** dossier processes DNI, CUIL, names, addresses and possibly biometric results (identity flow, §7) of directors, partners and applicants. Roles: the customer is the data controller (responsable) for its onboarding; dossier is a processor (encargado) under contract, except for public-source data it collects itself, where its own basis must be documented. Requirements: database registration with the AAIP where applicable **(verify current obligation; RENAPER reportedly requires the consuming entity to be registered)**, security measures, purpose limitation, data subject rights flows. `AR-IGJ-BULK` is open data but contains officers' DNIs: use it only for KYB verification of the company at hand, not to build person profiles for other purposes. Reform bills (e.g. 3397-D-2026) are pending, not passed.
- **Cross-border transfer.** Argentina restricts transfers to countries without adequate protection; the US is not on the adequacy list. Mechanism: AAIP model clauses (contratos modelo) in the DPA with customers and with LLM/cloud subprocessors, or consent. **Engineering consequence**: assume a bank customer will ask for in-region (or at least not-US) processing at some point.
- **Data residency options**, in increasing cost: (1) US processing with model clauses (fastest, fine for most fintechs); (2) Argentine PII encrypted with per-tenant keys and tokenized identifiers, with LLM calls through Azure OpenAI in a region the customer accepts (availability of each model there must be checked); (3) a full LatAm data plane (São Paulo) for documents and PII, with the Rails control plane in the US. Start with (1) + the tokenization of (2), and design the evidence store and document storage to be region-pinnable per tenant from day one, so (3) becomes a deployment change rather than a rewrite (ADR 0010).
- **PII in LLM calls.** Zero-data-retention agreements with the LLM providers; send only the pages needed (page routing helps privacy as well as cost); mask identifiers not needed for the task (a DNI number is not needed to extract "objeto social"); log prompts with PII redacted; keep the raw prompt/response in the encrypted evidence store only.
- **Retention.** AML rules oblige customers to keep records for years (10 years is the common Argentine standard; verify per sector). Default: keep per contract, export at end, then delete, with a legal-hold flag. The conflict between "delete" requests and AML retention is resolved by the controller's legal basis, which the API supports (deletion request → controller decision).
- **Compliance program impact.** New subprocessors (identity vendor, bureau, PEP vendor) go through vendor management; the ARCA certificate is added to key management controls; scrapers and their proxies are added to the asset inventory; Argentine golden sets get an access policy; change management covers rule packs and prompts (they are production code); incident response includes "source outage" and "parser drift" runbooks.
- **Legal basis per source.**

| Source | Access | Basis to consume | Risk |
|---|---|---|---|
| `AR-ARCA-CI`, `AR-ARCA-A13`, `AR-ARCA-APOC` (Tier 1) | SOAP via WSAA, cert under the operator's own CUIT | Constancia-level data is public (full tax file is secret under Ley 11.683 art. 101); some services need "autorizaciones y acuerdos especiales". Needs a legal opinion on consulting on behalf of customers at scale. | Medium; needs a local entity/CUIT, no published quotas |
| `AR-ARCA-A4` (Tier 3) | Same | Eligibility unclear, likely restricted | Ask ARCA |
| `AR-ARCA-RPBF`, `AR-ARCA-NOCONF` | Not accessible to third parties | n/a | Gap: documents/declarations instead |
| `AR-RNS-BULK`, `AR-IGJ-BULK` (Tier 1) | Open data, bulk, CC-BY | Open government data license; IGJ has personal data (purpose limits) | Low |
| `AR-IGJ-VISTAS`, `AR-IGJ-TAD` (Tier 2) | Web scrape; TAD with Clave Fiscal level 2+ | Public registry | Low-medium |
| `AR-BORA` (Tier 2), `AR-BO-PROV` (Tier 3) | Public web/PDF | Public by design (legal publicity of corporate acts) | Low; respect site terms and rate |
| `AR-PROV-REG` (Tier 3) | Web consultation, often none | Public registries; terms vary | Medium; prefer documents |
| `AR-BCRA-CDEU` (Tier 1) | Open REST, no auth, IP rate limiting | Public by design (Ley 25.326 art. 26 timing rules) | Low; use as signal, not as credit decision unless the customer has its own basis |
| `AR-REPET`, `AR-UN-OFAC` (Tier 1) | Public | Public by design; mandatory check for obligated subjects | Low |
| `AR-RENAPER-SID` (Tier 1, indirect) | Convenio via TAD, legitimate-interest review | Ley 25.326 art. 11 consent; **no passing the service to third parties; compared data not stored** | High for a B2B API (§7) |
| PEP / adverse media vendor; `AR-OA-DDJJ` (Tier 2) | Vendor; open data | Vendor's basis + customer's AML obligation | Vendor due diligence |
| `AR-VND-NOSIS`, `AR-VND-VERAZ` (Tier 2) | Commercial contracts | Bureau regime under Ley 25.326 art. 26 | Contract terms, cost |

---

## 7. Build vs buy

| Capability | Decision | Reasoning |
|---|---|---|
| CUIT validation + `AR-ARCA-CI` / `AR-ARCA-A13` / `AR-ARCA-APOC` | **Build** | Core, free, well documented; the hard part (certificates, ticket caching, outage handling) is generic connector work we need anyway. Commercial KYB vendors mostly wrap ARCA + RNS + IGJ, so buying adds little. |
| Document extraction for AR documents | **Build** | This is the product's core. Argentine escrituras are the same problem class as corporate deeds in other markets. |
| `AR-RNS-BULK` + `AR-IGJ-BULK` mirrors | **Build (bulk ingest)** | Open data, low effort, high value (national index + CABA officers with DNI). |
| `AR-BORA` crawler + index | **Build, Tier 2** | No vendor does it well as structured data for KYB; it also seeds monitoring later. |
| Provincial registries | **Defer / document-only** | Low ROI per province; build scrapers only where customer volume concentrates. |
| Identity (`AR-RENAPER-SID` data/face match, liveness) | **Don't resell. Default: customer-supplied result; option: licensed vendor under the customer's own account; own convenio only after legal review** | RENAPER requires a convenio, a legitimate-interest review, prior consent, no storage of compared data, and **forbids passing the service to third parties**. An API that calls RENAPER and returns the result to a customer looks exactly like that, so "buy from a vendor and resell" has the same problem one level down. Options in order: (1) the obligated customer (PSP/bank) runs RENAPER with its own convenio or IDV vendor and passes the result in (`identity_verification` input); (2) dossier orchestrates a licensed vendor contracted by the customer, acting as the customer's processor; (3) an own convenio as processor for obligated subjects, if RENAPER accepts that legitimate interest. Liveness is outside SID scope anyway, so a vendor is needed for it in any option. |
| Bureau / credit data (Nosis, Veraz/Equifax, others) | **Buy, optional module** | Mature, comprehensive (company relationships, judicial records, contact data). Price per query matters, so call it only when policy requires. |
| BCRA Central de Deudores | **Build** | Free public API, trivial. |
| Sanctions lists (RePET, UN, OFAC, EU, UK) | **Build ingestion** | Deterministic, cheap, auditable. |
| PEP + adverse media for Argentina | **Buy** | No official list; maintaining provincial and municipal officials is a data business. Evaluate coverage on a sample of known Argentine PEPs before choosing. |
| Name matching / entity resolution | **Build** | Shared matcher with Argentine normalizations. |

---

## 8. Build order

Milestones, mirrored in `docs/roadmap.md` and [c4.md](c4.md) §14.

### Stage 1: foundations, one happy path (CABA first)

- Legal workstreams start first because of long lead times: opinion on ARCA access and local entity/CUIT for the certificate; RENAPER position (customer-supplied vs vendor vs own convenio); DPA with model clauses.
- ARCA connectors `AR-ARCA-CI` (incl. batch of 250) and `AR-ARCA-A13` (homologación then producción); connector framework with snapshots, cache, breaker (`dummy` probe), rate limit.
- Bulk mirrors: `AR-RNS-BULK`, `AR-IGJ-BULK` (entities + officers by DNI), `AR-ARCA-APOC` nightly; diff jobs.
- `country_code: ar` behind a per-account flag; CUIT validation; entity types SA/SRL/SAS.
- Extractors for `constancia_inscripcion_arca`, `dni`, `estatuto`/`contrato_social`, `acta_designacion_autoridades`. Grounding verifier with Argentine validators.
- Golden set v0, eval harness wired into CI.
- **Milestone:** a CABA SRL goes end to end with a correct report, officers corroborated against IGJ.

### Stage 2: completeness

- Poder + registro de accionistas + RPBF self-extract extraction; `applicant_authorization` rules (mandate validity, powers sufficiency).
- Ownership graph with 10% rule + DDJJ reconciliation; recursive CUIT resolution of corporate shareholders; RFI codes and the partial re-run.
- Screening: `AR-UN-OFAC` ingestion + `AR-REPET` national additions, vendor PEP/adverse media; Spanish name matching tuned on labeled hits.
- `AR-BCRA-CDEU` (debts, history, cheques rechazados) on the company and every person CUIT.
- `control_proof` v1 (officer match + customer-supplied identity and CBU titularity inputs).
- Review console additions (click-to-source for AR docs), AR report template in Spanish (Res. 14/2023 art. 23 sections).
- **Milestone:** a data test on 300+ historical cases, with decision agreement and field accuracy reported.

### Stage 3: production

- Production enablement for early customers; auto-approve off by default; webhooks, sandbox fixtures for AR (test CUITs).
- Re-check jobs after outages, RNS-mirror fallback; source health dashboards; per-source status entries.
- Shadow mode for model changes; monthly audit sampling process in place.
- Compliance updates (vendors, keys, runbooks); DPA with model clauses signed.
- **Milestone:** first production cases; first customer decision on enabling auto-approve based on measured precision.

### Later (Tier 2-3)

Tier 2: `AR-BORA` crawler (history between IGJ dumps, nationwide reverse search, quiebra edicts); `AR-IGJ-VISTAS` deltas and `AR-IGJ-TAD` informes for high-risk cases; `AR-OA-DDJJ` PEP seed; `AR-VND-NOSIS`/`AR-VND-VERAZ` enrichment; persona humana with CUIT once the identity path is settled; `GET /ar/companies/{cuit}` and `GET /ar/people?dni=` lookups. Tier 3: `AR-PROV-REG` and `AR-BO-PROV` in demand order (likely Buenos Aires DPPJ, Córdoba IPJ, Santa Fe, Mendoza), `AR-ARCA-A4` if ARCA grants it, `AR-PJN`, `AR-CNV-SUM`. Also cross-border owners and monitoring events from ARCA batch re-checks, IGJ diffs and BO notices.

### What to measure

Time to decision p50/p95; straight-through rate; auto-approve precision; field accuracy on critical fields; RFI rate and rounds; reviewer minutes per case; source availability and re-check success rate; cost per case (tokens + vendors + review minutes).

### Risks and mitigations

| Risk | Mitigation |
|---|---|
| ARCA legal/certificate path slower than expected, or quotas too low | Start legal work first; ask ARCA for volume terms; RNS mirror + constancia document as degraded evidence |
| RENAPER no-resale clause blocks a platform-run identity check | Customer-supplied identity result as the default; vendor under customer contract; own convenio only with legal sign-off |
| No remote proof of CUIT control | Layered `control_proof` (officer match + identity + bank titularity); validate the design with customers' compliance teams |
| ARCA outages near deadlines | Breaker + cache + re-check jobs; ARCA not blocking for case completion |
| Provincial registries offline | Document-only evidence with explicit `warn`, not silent pass |
| Too little labeled data | Data tests as dataset; public SRL texts for bootstrapping; synthetic set for development; annotation budget agreed upfront |
| Stale IGJ/RNS mirrors (semester/bimester lag) | Treat as corroboration, not truth; documents + ARCA live win; IGJ Vistas deltas in Tier 2 |
| LLM accuracy on long, scanned escrituras | Page routing, schema-constrained extraction, abstention, human review for low confidence |
| PII transfer objections from banks | Region-pinnable storage designed in; tokenization; regional model endpoints evaluated early |
| BO matching errors create false facts | BO matches below threshold shown as tentative evidence only, never as facts in reports |

---

## 9. Open questions

1. What quotas and access terms does ARCA apply to the constancia service at KYB volume, and can a private operator enable `ws_sr_padron_a4` (relations)?
2. How can identity checks be offered without breaching RENAPER's no-resale clause: customer-supplied results only, a vendor under the customer's contract, or an own convenio as processor?
3. Is the layered `control_proof` acceptable to customers' compliance advisors as a substitute for a remote proof of CUIT control?
4. Is the access route to CBU/CVU titularity open to a non-bank operator?
5. Which regulated segment drives the first policy (PSPs/non-bank lenders under Res. UIF 200/2024, banks under 14/2023, ALyCs under CNV)? That sets required fields and UBO depth.
6. Are semester/bimester mirror lags acceptable, or do IGJ Vistas and BO deltas need to move into the MVP?
7. Does the AAIP database registration obligation apply to the operator as a processor?

---

## Sources checked for this document

- Primary source map for Argentina: [sources-ar.md](sources-ar.md) (source IDs, tiers, CONFIRMED/INFERRED marks).
- ARCA web services catalog (constancia de inscripción replaces padrón A5): [arca.gob.ar/ws/documentacion/catalogo.asp](https://arca.gob.ar/ws/documentacion/catalogo.asp); WSAA and certificates: [afip.gob.ar/ws/documentacion/wsaa.asp](https://www.afip.gob.ar/ws/documentacion/wsaa.asp), [certificados digitales](https://www.afip.gob.ar/ws/programadores/certificados-digitales.asp).
- BCRA Central de Deudores API: [developer manual](https://www.bcra.gob.ar/archivos/Catalogo/Content/files/pdf/central-deudores-v1.pdf), [announcement 2024-09](https://www.bcra.gob.ar/noticias/nueva-api-del-bcra-que-mejora-la-accesibilidad-a-la-central-de-deudores/).
- PEP regime: [Res. UIF 35/2023](https://www.argentina.gob.ar/normativa/nacional/380196/texto), [Res. UIF 192/2024](https://www.argentina.gob.ar/normativa/nacional/407011/texto), [UIF update note](https://www.argentina.gob.ar/noticias/la-uif-actualiza-su-regulacion-para-personas-expuestas-politicamente).
- RePET: [Decreto 489/2019](https://www.argentina.gob.ar/normativa/nacional/325214/texto).
- RENAPER SID products and convenio: [argentina.gob.ar/sid/modalidades-y-productos](https://www.argentina.gob.ar/sid/modalidades-y-productos), [SID terms](https://www.argentina.gob.ar/sid-sistema-de-identidad-digital/terminos-y-condiciones).
- Boletín Oficial Segunda Sección (sociedades), issues hosted at otslist.boletinoficial.gob.ar; no documented public API found.
