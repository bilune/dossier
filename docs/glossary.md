# Glossary

Terms used across dossier's code, docs and specs. Source IDs (`AR-...`) point to
[architecture/sources-ar.md](architecture/sources-ar.md).

## Argentine domain

- **CUIT**: Clave Única de Identificación Tributaria, the 11-digit tax ID of companies and
  businesses (prefix 30/33/34 for legal entities, 20/23/24/27 for persons), with a mod-11 check
  digit.
- **CUIL**: Código Único de Identificación Laboral, the 11-digit ID of a person; digits 3 to 10 are
  the DNI. Same format and check digit as CUIT.
- **DNI**: Documento Nacional de Identidad, the 7 or 8 digit national ID number and the card that
  carries it (with a PDF417 barcode on the front).
- **ARCA**: Agencia de Recaudación y Control Aduanero, the federal tax authority (formerly AFIP).
- **WSAA**: ARCA's authentication web service; exchanges a CMS-signed request (X.509 certificate)
  for a ticket de acceso (token + sign) valid about 12 hours.
- **Clave Fiscal**: the personal or company credential for ARCA's web portal; levels set what it
  can do.
- **Administrador de Relaciones**: ARCA portal function that associates a certificate or another
  CUIT with a web service.
- **Constancia de inscripción**: ARCA's registration certificate for a CUIT; also the web service
  that returns its data (`AR-ARCA-CI`).
- **Padrón A13**: ARCA web service with identity data and the DNI → CUIT/CUIL lookup (`AR-ARCA-A13`).
- **Padrón A4 / A10**: ARCA services with relations (A4, restricted) and a minimal record (A10,
  fallback) (`AR-ARCA-A4`, `AR-ARCA-A10`).
- **Apócrifos**: CUITs ARCA flags as issuers of fake invoices (shell invoicers) (`AR-ARCA-APOC`).
- **Contribuyentes no confiables**: ARCA's base of limited CUITs; not queryable per CUIT
  (`AR-ARCA-NOCONF`).
- **Monotributo**: simplified tax regime for small taxpayers; monotributista is a person in it.
- **IVA / Ganancias**: value added tax and income tax regimes reported in the constancia.
- **IGJ**: Inspección General de Justicia, the companies registry for CABA (`AR-IGJ-BULK`,
  `AR-IGJ-VISTAS`, `AR-IGJ-TAD`).
- **RNS**: Registro Nacional de Sociedades, the national open dataset of legal entities derived
  from ARCA (`AR-RNS-BULK`).
- **DPPJ**: Dirección Provincial de Personas Jurídicas, the Buenos Aires province registry; one of
  23 provincial registries (`AR-PROV-REG`).
- **BORA**: Boletín Oficial de la República Argentina; its second section publishes corporate acts
  and judicial notices (`AR-BORA`).
- **TAD**: Trámites a Distancia, the federal online procedures platform.
- **CABA**: Ciudad Autónoma de Buenos Aires.
- **SA**: sociedad anónima (corporation with shares and a directorio).
- **SAU**: sociedad anónima unipersonal (single-shareholder SA).
- **SRL**: sociedad de responsabilidad limitada (partners hold cuotas; managed by gerentes).
- **SAS**: sociedad por acciones simplificada (Ley 27.349), simplified company common with startups.
- **Estatuto / contrato social**: the company's founding instrument (estatuto for SA, contrato
  social for SRL).
- **Instrumento constitutivo SAS**: the founding instrument of a SAS, often a standard model.
- **Acta de asamblea**: minutes of the shareholders' meeting, for example appointing directors.
- **Acta de directorio**: minutes of the board, for example distributing offices (presidente,
  vicepresidente).
- **Acta de designación de autoridades**: the acta that appoints officers and sets their mandate.
- **Poder / escritura de poder**: power of attorney granted before an escribano (notary).
- **Apoderado**: the person who holds a poder.
- **Escribano**: notary public who certifies instruments and grants escrituras.
- **Gerente**: manager of an SRL with representation powers.
- **Directorio**: board of directors of an SA; its presidente usually represents the company.
- **Síndico**: statutory auditor of an SA.
- **Socio**: partner of an SRL.
- **Cuotas / acciones**: ownership units of an SRL / an SA.
- **Registro de acciones**: the SA's private share register.
- **Nómina de socios**: list of partners and their cuotas.
- **DDJJ**: declaración jurada, a sworn statement (for beneficial owners, PEP status, assets).
- **Beneficiario final**: beneficial owner; a natural person with at least 10% of capital or votes,
  or final control (Res. UIF 112/2021).
- **RPBF**: ARCA's Registro Público de Beneficiarios Finales (RG 5529/2024); not queryable by third
  parties (`AR-ARCA-RPBF`).
- **UIF**: Unidad de Información Financiera, the financial intelligence unit that regulates
  obligated subjects (Res. 14/2023 banks, Res. 200/2024 PSPs and non-bank lenders).
- **Sujeto obligado**: an entity with AML obligations under UIF rules.
- **PEP**: persona expuesta políticamente; defined by Res. UIF 35/2023 and 192/2024, with no
  official list (`AR-UIF-PEP`).
- **OA DDJJ**: Oficina Anticorrupción asset declarations of national executive officials, a PEP seed
  (`AR-OA-DDJJ`).
- **RePET**: Registro Público de Personas y Entidades vinculadas a actos de Terrorismo y su
  Financiamiento (`AR-REPET`).
- **BCRA Central de Deudores**: the central bank's debtor registry API (`AR-BCRA-CDEU`).
- **Situación 1-6**: BCRA debtor classification, from 1 (normal) to 6 (irrecoverable).
- **Cheques rechazados**: bounced checks reported to the BCRA, with cause.
- **Situación jurídica**: BCRA field flagging concordatos and other insolvency arrangements.
- **Concurso / quiebra**: insolvency proceedings (reorganization / bankruptcy).
- **RENAPER SID**: Registro Nacional de las Personas, Sistema de Identidad Digital; DNI data and
  biometric validation under a convenio with a no-resale clause (`AR-RENAPER-SID`).
- **Convenio**: the formal agreement required to consume RENAPER SID.
- **CBU / CVU**: bank and virtual account identifiers; titularity links an account to a CUIT.
- **Ley 25.326**: the personal data protection law; AAIP is its enforcement agency.
- **Homologación / producción**: ARCA's test and production environments.

## KYB and product

- **KYB**: know your business; verifying a company, who runs it, who owns it and whether anyone in
  it is risky.
- **Submission**: one verification case for one business (`sub_...`).
- **Statuses**: `pending`, `processing`, `needs_review`, `pending_rfi`, `approved`, `rejected`.
- **Check**: one verification question with an outcome (for example `business_existence`).
- **Check outcomes**: `pass`, `fail`, `warn` (red flag that did not fail), `unverified` (could not
  be completed).
- **Reason code**: machine-readable cause attached to a check outcome (`source_unavailable`,
  `registry_not_online`).
- **Policy**: per-account or per-submission configuration of which checks run, thresholds and
  whether auto-approve is enabled (`pol_ar_default`).
- **RFI**: request for information; one machine-coded item per gap (`rfi.acta_designacion_expired`).
- **UBO**: ultimate beneficial owner; see beneficiario final.
- **Control proof**: layered evidence that the applicant really acts for the company
  (`control_proof` check).
- **Applicant**: the person onboarding the business on its behalf.
- **Auto-approve precision**: share of auto-approved cases an analyst would also approve; must reach
  at least 99% before auto-approve is enabled.
- **Straight-through rate**: share of submissions decided without a human.
- **Data test**: running the platform on a customer's historical cases to measure agreement before
  enabling automation.
- **Report**: the downloadable record of verified facts with sources for a submission.

## Internal vocabulary

- **Capability**: a named question a connector can answer (`entity.tax_status`,
  `person.tax_id_from_national_id`).
- **Connector**: an adapter to one source or vendor that implements the connector contract.
- **Manifest**: a connector's declaration of capabilities, input schemes, authority, freshness,
  cost, limits, health and legal scope.
- **Authority**: how much a source counts: `authoritative`, `corroborating`, `self_declared`.
- **Freshness**: maximum age of a fact for a given use (auto-approve, pre-fill, monitoring).
- **Fact**: an append-only assertion about a subject with source, evidence pointer, times and scope.
- **Scope**: `public` (shared across tenants) or `tenant:<id>` (visible only to that tenant).
- **Snapshot**: the raw source response stored as evidence, with SHA-256, operation and connector
  version.
- **Country pack**: the versioned directory with a country's identifiers, schemas, prompts, rules,
  routing, policies and evals; lifecycle `shadow`, `beta`, `ga`.
- **Rule pack**: the versioned, declarative check rules inside a country pack (`ar/rules@0.1`).
- **Verification**: a decision record pinning the fact set, rule pack and policy versions used.
- **Check run**: the state and outcome of one check within one submission.
- **Connector task**: a row in `connector_tasks` that Python workers claim with `SKIP LOCKED`.
- **Timer**: a durable row that schedules a re-check, deadline or RFI expiry.
- **Invariant checker**: the job that alarms on any non-terminal case without a pending task or
  timer.
- **Outbox**: events written in the same transaction as the state change, then delivered.
- **Subject ref**: `HMAC(tenant_key, identifier)`, the only form of an identifier allowed in logs.
- **Grounding**: checking that an extracted value appears in, or derives from, the cited span.
- **Golden record**: a known input with expected facts used in connector contract tests.
- **Sim**: the local simulator (`dossier-sim`) that serves every external source in the prototype.
- **Scenario**: a named synthetic case (for example `arca_outage_recovers`) that drives seeds, e2e
  tests and evals.
- **Eval set**: labeled documents with ground truth used to gate extraction changes.
