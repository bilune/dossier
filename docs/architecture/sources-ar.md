# Argentina KYB data sources

This is the reference source map for dossier's Argentine country pack. ADRs in `docs/adr/` and OpenSpec specs in `openspec/specs/` are authoritative where they differ from it. The prototype substitutions are recorded in ADR 0017 (`docs/adr/0017-prototype-infrastructure-substitutions.md`); in the prototype every source below is served by the local simulator.

Research date: 2026-12-13. Scope: verifying a company (persona jurídica, plus persona humana with CUIT acting as a business), its legal representatives and its beneficial owners (beneficiarios finales), plus sanctions/PEP/AML screening. How these sources are used is in [argentina.md](argentina.md); terms are in the [glossary](../glossary.md).

Marking convention: **CONFIRMED** = URL + short quote (≤15 words). **INFERRED** = a reading or common practice, not verified against a primary source. "Not public" means no public access route was found.

Source IDs (`AR-...`) are stable. Connectors, packs and docs reuse them.

---

## Summary in 10 lines

1. Tax data is the base layer. ARCA's SOAP web services (`AR-ARCA-CI` Constancia de Inscripción, `AR-ARCA-A13`) give CUIT status, activities, fiscal and legal address, IVA/Ganancias/Monotributo, deceased flag, and map DNI to CUIT. Access goes through WSAA with an X.509 certificate tied to the operator's own CUIT.
2. The tax side also gives a fraud signal. `AR-ARCA-APOC` (apócrifos, meaning shell invoicers) has its own web service with a full-list download plus a by-CUIT lookup. Mirror it nightly.
3. Registries are fragmented, but bulk data helps. `AR-RNS-BULK` (Registro Nacional de Sociedades, sourced from ARCA, national, CC-BY) and `AR-IGJ-BULK` (CABA: entities, authorities with DNI, assemblies, balances) are free bulk downloads.
4. Shareholders, cap tables and powers of attorney are not in any open source. The facts are in the documents: estatuto, acta de designación de autoridades, registro de accionistas, poderes. LLM extraction is the core of the product.
5. UBO registries exist, but third parties can't query them. ARCA's Registro Público de Beneficiarios Finales (RG 5529/2024, 10% threshold) lets obligated subjects get data only when the company shares it. IGJ UBO filings are kept out of the public file (RG IGJ 12/2026).
6. Identity: RENAPER SID (`AR-RENAPER-SID`) offers DNI data, fingerprint and face validation. It needs a convenio, a legitimate-interest review and a resale ban, and the tariff annex is not public. Licensed vendors resell it.
7. Credit: the BCRA Central de Deudores API (`AR-BCRA-CDEU`) is free, needs no auth, takes any CUIT/CUIL, and includes rejected checks. Nosis and Veraz/Equifax are paid enrichment.
8. Sanctions: RePET (UN list plus national designations, web search only), UN/OFAC lists, and freeze procedure Res. UIF 207/2025. The UIF publishes no PEP list, so PEP screening rests on a sworn statement (Res. UIF 192/2024) plus vendor lists and Oficina Anticorrupción asset declarations.
9. The likely buyers are regulated: payment providers and non-bank lenders under Res. UIF 200/2024, banks under Res. UIF 14/2023 (amended by 199/2024). Res. 14/2023 art. 23 lists the KYB data points; art. 25 allows automated remote verification.
10. The structural gaps are: no national registry with filings, provincial registries mostly manual, no way to prove the applicant controls the CUIT, shareholders not public, and no queryable PEP list.

---

## Source table

| ID | Source | What it gives | Access | Cost | Legal / who may consume | Coverage limits | Tier |
|---|---|---|---|---|---|---|---|
| AR-ARCA-CI | ARCA ws_sr_constancia_inscripcion (ex padrón A5) | Name/razón social, CUIT status, fiscal address, activities, taxes, regimes, Monotributo category, deceased flag; up to 250 CUITs per call | SOAP + WSAA token (X.509 cert, Clave Fiscal, Administrador de Relaciones) | Free (INFERRED) | Data is the public constancia; service ToS "authorizations and special agreements" for some WS | National, all CUITs | 1 |
| AR-ARCA-A13 | ARCA ws_sr_padron_a13 | Identity data, key status, legal + fiscal address; DNI → CUIT(s) lookup | Same as above | Free (INFERRED) | Same | National | 1 |
| AR-ARCA-A10 | ARCA ws_sr_padron_a10 | Minimal taxpayer record | Same | Free (INFERRED) | Same | National | 2 (fallback) |
| AR-ARCA-A4 | ARCA ws_sr_padron_a4 | Full record incl. relations (Presidente, Director Titular, Socio, Representante, Poderdante) | Same; eligibility unclear | Unknown | Likely restricted (INFERRED) | National | 3 (ask ARCA) |
| AR-ARCA-APOC | ARCA wsapoc (contribuyentes apócrifos) | CUITs flagged as apócrifos: full list, by CUIT, deltas by date | SOAP + WSAA; also a free public micro-site | Free | Same data as public site | National | 1 |
| AR-ARCA-NOCONF | ARCA "base de contribuyentes no confiables" | Limitation on CUIT, triggers payment restrictions | No third-party lookup found | n/a | Not public per CUIT (INFERRED) | National | Gap |
| AR-ARCA-RPBF | ARCA Registro Público de Beneficiarios Finales (RG 5529/2024) | UBOs at 10% | Agencies query directly; companies may share their own data with obligated subjects | n/a | Not queryable by third parties | National | Gap (doc-driven) |
| AR-RNS-BULK | Registro Nacional de Sociedades (MinJus, datos.jus.gob.ar / datos.gob.ar) | CUIT, razón social, contract date, entity type, fiscal + legal address with status, activities | Bulk CSV/ZIP (annual, semester, bimester), CKAN API | Free, CC-BY 4.0 | Open data | National legal persons (source: ARCA); no officers, no owners | 1 |
| AR-IGJ-BULK | IGJ datasets (entities, addresses, authorities with DNI, assemblies, balances) | Officer names + DNI, balances, assemblies, deregistrations | Bulk ZIP per semester, CKAN API | Free, CC-BY (INFERRED) | Open data (contains personal data: apply Ley 25.326 purpose limits) | CABA only | 1 |
| AR-IGJ-VISTAS | IGJ Consulta de Trámites y Vistas | Lookup by denominación / correlativo, filing status | Web (scrape) | Free | Public web | CABA | 2 |
| AR-IGJ-TAD | IGJ pedido de informes via TAD | Registered data, estatuto and amendments, last + historical authorities, capital, liens | TAD (Clave Fiscal level 2+), async, human-processed | 8 módulos per standard request | Any TAD user | CABA | 2 |
| AR-PROV-REG | Provincial registries (DPPJ BA, IPJ Córdoba, IGPJ Santa Fe, DPJ Mendoza, 20 more) | Vigencia certificates, informes, legajos | Mostly manual/TAD-like portals; Córdoba has a public-data service spec | Fees per province | Varies | 23 provinces, each different | 3 (by demand) |
| AR-BORA | Boletín Oficial nacional, 2nd section (sociedades + judicial notices) | Incorporations, board appointments, share/quota transfers, mergers, concursos/quiebras edicts | Web/PDF, scrape; no official API found | Free to read | Public | National section, mostly CABA-registered companies (INFERRED) | 2 |
| AR-BO-PROV | Provincial official gazettes | Same for provinces | Scrape, each different | Free/varied | Public | Per province | 3 |
| AR-RENAPER-SID | RENAPER Sistema de Identidad Digital | DNI data validation (REST), fingerprint (SOAP), face (REST) | Convenio via TAD, legitimate-interest review | Tariff by Res. 19/2026 annex (amounts not found) | Ley 25.326 art. 11 consent; no resale to third parties; no storage of compared data | National DNI holders | 1 (direct or via licensed vendor) |
| AR-BCRA-CDEU | BCRA Central de Deudores API | Debt situation 1 to 6 per lender, amounts, days late, 24-month history, rejected checks with cause | Open REST, no auth, IP rate limiting | Free | Ley 25.326 art. 26 timing rules | Financial system + non-bank lenders | 1 |
| AR-BCRA-CHQDEN | BCRA cheques denunciados API | Reported lost/stolen checks | Open REST | Free | Public | National | 3 |
| AR-REPET | RePET (MinJus) | UN Security Council consolidated list + national designations (e.g. Tren de Aragua, IRGC) | Web search, no export found | Free | Mandatory check for obligated subjects | n/a | 1 |
| AR-UN-OFAC | UN, OFAC SDN, EU, UK lists (global) | Sanctions | Bulk XML/CSV from issuers (INFERRED) | Free | n/a | Global | 1 |
| AR-UIF-PEP | PEP regime Res. UIF 35/2023 as amended by 192/2024 | Definition of PEP categories; sworn statement required | No list published | n/a | n/a | n/a | 1 (as DDJJ form) |
| AR-OA-DDJJ | Oficina Anticorrupción sworn asset statements | National executive officials' declarations 2012-2024 (assets, debts, family) | Bulk CSV/ZIP on datos.gob.ar + web lookup | Free | Open data | National executive branch only | 2 (PEP seed list) |
| AR-CNV-SUM | CNV sumarios / disciplinary publications (RG 1131/2026) | Opening/closing of proceedings, suspensions | Web, scrape | Free | Public | Capital-markets actors | 3 |
| AR-PJN | Poder Judicial de la Nación, Sistema de Consulta Web | Federal/national court cases | Public access for non-restricted cases; party-name search unreliable | Free | Public | National + federal courts only, not provincial | 3 |
| AR-VND-NOSIS | Nosis (credit bureau) | ~500 data points on people and companies, risk score, API | Paid web services | Not published | Ley 25.326 credit-bureau regime | National | 2 (enrichment / fallback) |
| AR-VND-VERAZ | Veraz (Equifax) (credit bureau) | Credit reports, scores | Paid | Not published | Same | National | 2 |

---

## 1. Tax: ARCA (ex AFIP)

### 1.1 Constancia de Inscripción web service (`AR-ARCA-CI`)

- Replaces padrón A5: the WS was "antes llamado de Alcance 5 (ws_sr_padron_a5)". CONFIRMED, [WSCI manual v4.1, Mar 2026](https://www.afip.gob.ar/ws/WSCI/manual_ws_sr_ws_constancia_inscripcion.pdf). The catalog says A5 "está deprecado". CONFIRMED, [ARCA WS catalog](https://www.afip.gob.ar/ws/documentacion/catalogo.asp).
- Input is a CUIT; output is "los datos que constituyen la constancia de inscripción". CONFIRMED, same manual. Response blocks: `datosGenerales` (incl. `domicilioFiscal`, `estadoClave`), `datosRegimenGeneral` (`actividad`, taxes, regimes), `datosMonotributo`, `errorConstancia`. CONFIRMED, manual §3.2. Since v3.4 (May 2023) it includes a deceased-person flag: "se incorpora el dato de persona fallecida". CONFIRMED.
- Batch: `getPersonaList_v2` covers "una lista de hasta 250 claves tributarias". CONFIRMED, manual §3.3.
- Auth: all calls except `dummy` "requieren credenciales válidas (token y sign)" from WSAA. CONFIRMED, manual §2.3. Production endpoint `https://aws.arca.gob.ar/sr-padron/webservices/personaServiceA5`. CONFIRMED.
- **Who can access:** the manual says "organismo externo" / "organismo usuario". The catalog warns "se requieren autorizaciones y acuerdos especiales con ARCA" for some services. CONFIRMED, [catalog](https://www.afip.gob.ar/ws/documentacion/catalogo.asp). In practice invoicing/ERP software enables it self-service: you generate a production certificate under your own CUIT and associate the service in "Administrador de Relaciones de Clave Fiscal". INFERRED (common practice). ARCA publishes no quotas or SLAs, so confirm with ARCA before relying on it at KYB volume.
- Personas humanas with CUIT (sole traders, Monotributistas) appear in the same service, so the "persona humana acting as a business" case is covered. INFERRED from the Monotributo block.
- Reliability: ARCA services are known to slow down around filing deadlines. INFERRED. The `dummy` method reports appserver/authserver/dbserver health. CONFIRMED, manual §3.1. Use it for circuit breaking.

### 1.2 Padrón A13 (`AR-ARCA-A13`): the DNI-to-CUIT bridge

- Two access paths: "Por Clave" (identity, key status, legal and fiscal address) and "Por Documento: Permite recuperar las claves asociadas a un número de documento". CONFIRMED, [A13 manual v1.4](https://www.afip.gob.ar/ws/ws-padron-a13/manual-ws-sr-padron-a13-v1.4.pdf). Method `getIdPersonaListByDocumento`.
- IGJ authority data and DNI images give a DNI, and A13 turns it into a CUIT/CUIL that then feeds the BCRA and sanctions checks. INFERRED (design).

### 1.3 Padrón A4 (`AR-ARCA-A4`): relations, eligibility unclear

- The A4 data model has `relacion` objects with `personaAsociada` (a CUIT). Subtypes include "Director Titular", "Presidente", "Socio", "Representante". CONFIRMED, [A4 manual v1.3](https://www.afip.gob.ar/ws/ws_sr_padron_a4/manual_ws_sr_padron_a4_v1.3.pdf), annex 5.6-5.7.
- That would be a tax-side officer/partner graph. The catalog lists no eligibility for A4, and no public source confirms that private companies can enable it. Treat it as restricted until ARCA confirms. INFERRED.

### 1.4 Apócrifos (`AR-ARCA-APOC`)

- WS purpose: a list of "sujetos / CUIT's que fueron calificados como apócrifos". CONFIRMED, [wsapoc manual v1.0.9, Jan 2025](https://www.afip.gob.ar/ws/wsapoc/ManualUsuario-1.0.9.pdf). The data "coincide con la expuesta en el sitio web institucional", which is the [public micro-site](https://servicioscf.afip.gob.ar/Facturacion/facturasApocrifas/default.aspx). CONFIRMED.
- Methods: `GetAll` (all current cases), `GetPublicacionAPOC` (by CUIT), `GetAllByPublicacion` (deltas by date range). CONFIRMED. The WSAA service name is `wsapoc`, enabled via Administrador de Relaciones. CONFIRMED.
- Design: mirror with GetAll plus daily deltas, and screen both the company and the officers' CUITs. INFERRED.

### 1.5 Other tax risk lists

- **Contribuyentes no confiables:** CUITs with "irregularidades que no pudimos verificar o constatar" get limitations. CONFIRMED, [ARCA](https://www.arca.gob.ar/estadosAdministrativosCUIT/limitaciones/contribuyentes-no-confiables.asp). No third-party lookup or WS found. Not public per CUIT (INFERRED). Press reports that BCRA Com. "A" 8144 restricts payment methods for listed CUITs. Press-only, so INFERRED.
- **Risk-based fiscal address restrictions:** RG 5809 lets ARCA limit fiscal address changes based on the taxpayer's SIPER risk profile (press). INFERRED. SIPER scores are not public. No public "domicilio en zona de riesgo" list found.
- **Debt check (`sud_restricciones`):** "reservado a entidades bancarias". CONFIRMED, [catalog](https://www.afip.gob.ar/ws/documentacion/catalogo.asp). Not available to non-bank operators.
- **CUIT check digit:** an 11-digit mod-11 algorithm. Validate locally before any call. INFERRED (well known).
- **Fiscal secrecy:** the full tax file is protected (Ley 11.683 art. 101). Only constancia-level data is public. INFERRED.

---

## 2. Corporate registries

### 2.1 Registro Nacional de Sociedades bulk (`AR-RNS-BULK`)

- Published by MinJus, sourced from ARCA: "Fuente: Padrón Federal de Personas Jurídicas de la AFIP". CONFIRMED, [datos.gob.ar dataset](https://datos.gob.ar/ar/dataset/justicia-registro-nacional-sociedades). Files are annual since 2019, plus 2025/2026 semesters and a "2026 tercer bimestre" ZIP. The CKAN record was modified 2026-11-20. CONFIRMED, [datos.jus.gob.ar CKAN](https://datos.jus.gob.ar/api/3/action/package_show?id=registro-nacional-de-sociedades). License CC-BY 4.0. CONFIRMED (same).
- Sample columns (checked directly): `cuit, razon_social, fecha_hora_contrato_social, tipo_societario, numero_inscripcion, dom_fiscal_*, dom_fiscal_estado_domicilio, dom_legal_*, actividad_*`. CONFIRMED, [sample CSV](https://datos.jus.gob.ar/dataset/ee83de85-4305-4c53-9a9f-fd3d15e42c36/resource/6096331b-0511-4728-b01b-6c6b535f4c2b/download/registro-nacional-sociedades-muestreo.csv). Address status values include "INEXISTENTE - DESCONOCIDO", a useful risk signal.
- Limits: no officers, no shareholders, and it is tax-derived, not a registry record. Use it as a national entity index and for name/CUIT resolution. INFERRED.
- The government announced it as a unified, free database covering the 24 jurisdictions. CONFIRMED, [argentina.gob.ar](https://www.argentina.gob.ar/node/151495) (via search snippet).

### 2.2 IGJ (CABA) (`AR-IGJ-BULK`, `AR-IGJ-VISTAS`, `AR-IGJ-TAD`)

- Bulk datasets: entities, addresses, balances, authorities, assemblies, published per semester through "IGJ - 2026 semestre 2". CONFIRMED, [CKAN](https://datos.jus.gob.ar/api/3/action/package_show?id=entidades-constituidas-en-la-inspeccion-general-de-justicia-igj) (modified 2026-12-04).
- Authorities sample header: `numero_correlativo, apellido_nombre, tipo_administrador, tipo_documento, numero_documento`, i.e. officer name plus DNI. CONFIRMED (sample CSV, read directly). This supports a CABA reverse search of people across companies, joined to A13 for CUIT. INFERRED (design).
- Balances carry `fecha_balance, fecha_presentacion, capital_informado`. CONFIRMED (sample). SRLs outside art. 299 Ley 19.550 don't file balances with IGJ, so a missing balance is not a red flag. CONFIRMED, [IGJ informes page](https://www.argentina.gob.ar/servicio/realizar-un-pedido-de-informes-la-igj).
- Online lookup: the correlativo is found in "Consulta de Trámites y Vistas" by denominación (www2.jus.gov.ar/igj-vistas). CONFIRMED, [argentina.gob.ar](https://www.argentina.gob.ar/consulta-de-tramites-y-vistas-de-igj).
- Formal reports via TAD cover registered data, "estatuto y modificaciones", last and historical authorities, capital and cautelares. Cost: "Trámite común: 8 módulos". TAD needs "clave fiscal nivel 2 o superior". CONFIRMED, [IGJ informes](https://www.argentina.gob.ar/servicio/realizar-un-pedido-de-informes-la-igj). No turnaround time is stated. Async and human-processed, so not suitable for real-time decisions (INFERRED).
- Gap: bulk data has no shareholders. For an SA, shareholders sit in the company's private share register. For an SRL, quotas appear in the contract and its amendments. INFERRED (corporate-law knowledge).

### 2.3 Provincial registries (`AR-PROV-REG`)

- MinJus lists 23+ local bodies, e.g. "Dirección Provincial de Personas Jurídicas" (Buenos Aires), IPJ Córdoba, IGPJ Santa Fe, DPJ Mendoza. CONFIRMED, [Registros Locales](https://www.argentina.gob.ar/node/458771). The page does not say which offer online lookups.
- DPPJ Buenos Aires: online procedures include "Solicitud de Certificado de Vigencia Sociedades". CONFIRMED, [DPPJ trámites digitales](https://www.gba.gob.ar/dppj/tramites_digitales). Tracking works by legajo/expediente/denominación. CONFIRMED, [DPPJ trámites a distancia](https://www.gba.gob.ar/dppj/comunicaciones/tramites_distancia). No open company search or API found.
- Córdoba IPJ: a "servicio de datos públicos de persona jurídica IPJ" spec exists on the provincial tech portal (title CONFIRMED via search; [portaltecnologico.cba.gov.ar](https://portaltecnologico.cba.gov.ar/especificacion-del-servicio-de-datos-publicos-de-persona-juridica-ipj-docx) returned 403). Who can consume it is unknown. Córdoba also runs a public "Observatorio de Datos" with aggregates (press snippet).
- Santa Fe: the computerized Registros Públicos (Santa Fe, Rosario, Venado Tuerto, Reconquista, Rafaela) issue "Informe de Sociedad y Subsistencia". CONFIRMED via search snippet of a [santafe.gov.ar PDF](https://www.santafe.gov.ar/index.php/web/content/download/235240/1238410). No online channel found.
- Mendoza and the rest: not researched in depth. No API found.
- **SAS:** SAS are registered in whichever jurisdiction holds the seat. In Córdoba they are the bulk of new companies ("79% son SAS", press). There is no separate national SAS registry. INFERRED.

### 2.4 Boletín Oficial (`AR-BORA`, `AR-BO-PROV`)

- The national BO's 2nd section ("Sociedades y Avisos Judiciales") carries incorporations, authority designations, transfers and judicial notices including concursos/quiebras. Each notice has an ID like "e. 27/05/2026 N° 35433/26". CONFIRMED via [otslist.boletinoficial.gob.ar PDFs](https://otslist.boletinoficial.gob.ar/ots/download/c085430394b8537bdaf41ccacb090302cd5f2d4936e7f4a4ea985bf97f1ab70f/0) (search snippet).
- No official API or open dataset found. The approach is to scrape daily PDFs/HTML, then LLM-extract (company name, act type, officers, capital, transfer parties). INFERRED.
- For quiebras/concursos, the BO judicial notices are the practical national feed. No open "Registro de Concursos y Quiebras" dataset confirmed.

---

## 3. Beneficial ownership

- **Definition:** Res. UIF 112/2021 sets a natural person with ≥10% of capital or votes, or final control, and at least one natural person must always be declared. CONFIRMED, [Res. UIF 112/2021](https://www.argentina.gob.ar/normativa/nacional/355684/texto). Effective 15 Nov 2021. No 2024-2026 amendment found (absence not proven).
- **ARCA Registro Público de Beneficiarios Finales (`AR-ARCA-RPBF`):** created by Ley 27.739 and implemented by RG 5529/2024 (published 19-07-2024). Threshold "DIEZ POR CIENTO (10%) de la participación y/o de los derechos de voto". CONFIRMED, [RG 5529/2024](https://www.argentina.gob.ar/normativa/nacional/norma-401787/texto). It is fed by the RG 3312 and RG 4697 reporting regimes, which remain in force. CONFIRMED (art. 2).
  - Direct consultation is for MPF, the judiciary, UIF, BCRA, CNV, SSN, INAES and registries. Taxpayers can see their own data and share it with art. 20 obligated subjects "a su requerimiento". CONFIRMED (art. 4). Third-party platforms and their customers therefore cannot query it. The best they can do is ask the company for its own RPBF extract as a document. INFERRED (design).
- **IGJ:** RG IGJ 12/2026 (BO 4 Nov 2026, effective 4 Dec 2026) replaces Book XI of RG IGJ 15/2024. UBO declarations are "reservadas y no integran el legajo público". IGJ cross-checks them against the RPBF, RENAPER, UN lists and RePET. Administrators must declare PEP status. CONFIRMED via law-firm summary; primary text at [Colegio de Escribanos PDF](https://www.colegio-escribanos.org.ar/noticias/2026_11_04_IGJ-Res-Gral-12-2026.pdf), not read. **Not public.**
- No third-party UBO source exists. UBO data has to come from the company's sworn statement + extraction from estatuto/actas/share register + the RPBF extract supplied by the client + recursive CUIT lookups for corporate shareholders. INFERRED.

### 3.1 What the buyer must collect (sets the API's required fields)

- Res. UIF 14/2023 art. 23 (banks) requires: "Denominación o razón social", "Fecha y número de inscripción registral", CUIT, "instrumento de constitución y/o estatuto social actualizado", legal reps/attorneys, "Nómina de los integrantes del órgano de administración", "Titularidad del capital social", "Identificación de beneficiarios finales". CONFIRMED, [Res. 14/2023](https://www.argentina.gob.ar/normativa/nacional/379085/texto).
- Verification from "documentos, datos o información de fuentes confiables". Remote onboarding is allowed by "medios electrónicos sustitutivos de la presencia física" (art. 25). Art. 16 allows reliance on other obligated subjects. CONFIRMED, same.
- Res. UIF 199/2024 deepens the risk-based approach for banks and FX houses. Res. UIF 200/2024 covers payment service providers and non-financial credit providers, replaces Res. 76/2019, and had a deadline of 1 May 2025. CONFIRMED via legal summaries; primary text of 199/2024 at [argentina.gob.ar](https://www.argentina.gob.ar/normativa/nacional/407428/texto). Fintech PSPs are the most likely early customers (INFERRED).

---

## 4. Identity of persons

- **RENAPER SID (`AR-RENAPER-SID`):** products are "Validación de Datos del DNI" (REST), fingerprint (SOAP), face photo (REST). Liveness is outside scope. CONFIRMED, [SID modalidades](https://www.argentina.gob.ar/sid/modalidades-y-productos).
  - Access: comply with Ley 25.326. RENAPER decides on legitimate interest (art. 11 transfer with prior consent). The service cannot be passed to third parties. A "Convenio Único de Confronte de Datos con el Renaper a través TAD" is required. CONFIRMED, same page. Compared data must be destroyed and not stored. CONFIRMED via search snippet of [SID T&C](https://www.argentina.gob.ar/sid-sistema-de-identidad-digital/terminos-y-condiciones).
  - **Implication for a B2B API:** the no-resale clause means the platform would need its own convenio and a defensible legitimate interest, or each customer uses its own convenio, or the platform goes through a licensed vendor under the customer's contract. Needs legal review. INFERRED.
  - Price: tariffs set by RESOL-2026-19-APN-MI (effective 6 Mar 2026), amounts in annex IF-2026-20279196, not read. CONFIRMED (existence), [BO](https://www.boletinoficial.gob.ar/detalleAviso/primera/339006/20260303).
- **CUIL/CUIT of persons:** get it from DNI via `AR-ARCA-A13`, or compute possible values (20/23/24/27 prefix + DNI + check digit) and confirm. INFERRED.
- **Domestic e-signature:** Argentina has firma digital (Ley 25.506) and Clave Fiscal, but no third-party service proves that an applicant controls a company's Clave Fiscal or CUIT. Not public / gap. INFERRED.

---

## 5. Credit and financial risk

- **BCRA Central de Deudores API (`AR-BCRA-CDEU`):** a report by "CUIT, CUIL o CDI para una persona humana o jurídica" covering banks, trusts, card issuers, non-bank lenders, SGRs and P2P platforms, "Además, cheques rechazados". Authentication: "No requerida". Traffic is controlled "basado en las direcciones IP". CONFIRMED, [developer manual](https://www.bcra.gob.ar/archivos/Catalogo/Content/files/pdf/central-deudores-v1.pdf).
  - Endpoints: `GET api.bcra.gob.ar/CentralDeDeudores/v1.0/Deudas/{id}`, `/Deudas/Historicas/{id}`, `/Deudas/ChequesRechazados/{id}`. CONFIRMED (same). Rejected checks come from data "recibidos diariamente de los bancos", published per Ley 25.326 art. 26 inc. 4. CONFIRMED. Launched Sep 2024. CONFIRMED, [BCRA news](https://www.bcra.gob.ar/noticias/nueva-api-del-bcra-que-mejora-la-accesibilidad-a-la-central-de-deudores/).
  - Unpaid rejected checks drop off after 5 years. CONFIRMED, [BCRA texto ordenado](https://www.bcra.gob.ar/archivos/Pdfs/texord/t-ceninf.pdf).
  - Use: run it on the company and on every officer/UBO CUIT. Also flags `situacionJuridica` (concordatos, i.e. insolvency arrangements). CONFIRMED (field in manual).
- **Nosis (`AR-VND-NOSIS`):** credit bureau with an API exposing ~500 data points on people and companies via web services. Price not published.
- **Veraz/Equifax (`AR-VND-VERAZ`):** credit bureau run by Equifax S.A. Business API pricing not published. INFERRED.
- **Free vs paid:** BCRA, ARCA WS and the bulk datasets are free. Bureaus and RENAPER are paid.

---

## 6. Sanctions, PEP, AML, judicial

- **RePET (`AR-REPET`):** [repet.jus.gob.ar](https://repet.jus.gob.ar/). It "incluye el listado consolidado por el Consejo de Seguridad de las Naciones Unidas". CONFIRMED, [UIF](https://www.argentina.gob.ar/uif/busqueda-del-terrorista). Since 2024 the Executive can add national designations (Decreto 496/2024), e.g. Tren de Aragua (2025) and the IRGC (2026). CONFIRMED via search snippets. No export, and the UIF recommends printing results as evidence. Matching and freeze procedure: Res. UIF 207/2025. CONFIRMED (same page). Design: ingest UN XML directly, scrape RePET for the national-only additions, and store evidence snapshots. INFERRED.
- **PEP (`AR-UIF-PEP`):** Res. UIF 192/2024 (BO 10 Dec 2024) amends 35/2023. Clients must sign a "declaración jurada en la que manifiesten si revisten o no" PEP status. Status lasts two years after leaving office. State-owned companies count at ≥20%. CONFIRMED, [Res. 192/2024](https://www.argentina.gob.ar/normativa/nacional/407011/texto). There is no official PEP list: the resolution defines categories only. CONFIRMED (no list in text).
  - Seed sources: `AR-OA-DDJJ`, national executive officials' asset declarations 2012-2024 in open formats. CONFIRMED, [datos.gob.ar](https://datos.gob.ar/ko_KR/dataset/justicia-declaraciones-juradas-patrimoniales-integrales-caracter-publico). OA covers "sólo al ámbito del Poder Ejecutivo Nacional". CONFIRMED (snippet). Provincial, municipal and judicial PEPs need vendor data or curation. INFERRED.
- **Global lists (`AR-UN-OFAC`):** UN, OFAC SDN, EU and UK, the standard global set. INFERRED.
- **CNV (`AR-CNV-SUM`):** RG 1131/2026 reworked Title XIII. Decisions opening/closing sumarios and precautionary suspensions are published on the CNV site after notification. CONFIRMED via the [BO notice](https://www.boletinoficial.gob.ar/detalleAviso/primera/341302/20260429). No consolidated sanctions list found.
- **BCRA sanctions:** no structured public list found. Not confirmed.
- **Judicial (`AR-PJN`):** the PJN has had a public no-login case lookup for non-restricted cases since at least 2014. CONFIRMED, [CSJN note](https://www.csjn.gov.ar/archivo-cij/nota-13413-Se-realizaron-m-s-de-600-mil-consultas-online-de-causas-judiciales.html). Party-name search is reported as unreliable (INFERRED). Provincial courts (where most commercial insolvency happens outside CABA) each run their own systems. INFERRED. Quiebras: rely on BO edicts plus BCRA `situacionJuridica` plus ARCA A4 "PERSONA FISICA CON QUIEBRA" relation if A4 access is granted. CONFIRMED (relation type exists in the A4 manual).

---

## 7. Build vs buy read

Build the company layer (ARCA WS, bulk RNS/IGJ, BCRA, BO scraping, document extraction): these are free, public sources and commercial KYB data vendors mostly wrap the same ones. Buy RENAPER biometrics through a licensed vendor under the customer's contract (convenio friction), the PEP/adverse-media list, and optionally bureau data for enrichment. INFERRED. The decision table is in [argentina.md](argentina.md) §7.

---

## 8. Tiering

**Tier 1, MVP (a CABA-heavy launch is credible with these):**

1. `AR-ARCA-CI` + `AR-ARCA-A13` (status, activity, addresses, tax regime, deceased flag, DNI→CUIT).
2. `AR-RNS-BULK` + `AR-IGJ-BULK`, mirrored locally (entity index, officers with DNI for CABA, balances, reverse person search).
3. `AR-ARCA-APOC`, mirrored.
4. `AR-BCRA-CDEU` (company plus every person's CUIT, incl. rejected checks).
5. `AR-REPET` + `AR-UN-OFAC` + vendor PEP list + PEP/UBO sworn-statement capture (`AR-UIF-PEP`).
6. `AR-RENAPER-SID`, through the customer or a licensed vendor, for reps and UBOs (DNI data + face).
7. Document extraction: estatuto/contrato social, acta de designación de autoridades, registro de accionistas, poder, ARCA constancia, DNI, RPBF self-extract.

**Tier 2:**

- `AR-BORA` scraper + extraction (appointments, transfers, quiebras).
- `AR-IGJ-TAD` informes for high-risk cases (async, needs human handling).
- `AR-IGJ-VISTAS` scrape for freshness between semester dumps.
- `AR-OA-DDJJ` as a PEP seed. `AR-VND-NOSIS` / `AR-VND-VERAZ` for enrichment and credit products.
- `AR-ARCA-A10` as a fallback.

**Tier 3:**

- `AR-PROV-REG` province by province, in demand order (likely Buenos Aires DPPJ, Córdoba IPJ, Santa Fe, Mendoza; INFERRED).
- `AR-BO-PROV`, `AR-PJN`, `AR-CNV-SUM`, `AR-BCRA-CHQDEN`.
- `AR-ARCA-A4` if ARCA grants access (it would add a tax-side officer/partner graph).

---

## 9. Structural gaps

- **No national registry with filings or API.** RNS bulk is tax-derived with no filings, IGJ bulk covers CABA only, and the 23 provincial registries are mostly manual.
- **National reverse person search** is only possible from IGJ authorities (CABA) today, and nationwide only once BO scraping exists; A4 relations would help if access were granted.
- **No remote proof of CUIT control.** The fallback is documents + RENAPER face match of the rep + a bank-account ownership check (CBU/CVU, access route not researched).
- **Shareholders are not public.** UBO data comes from documents (10% threshold); the RPBF is not queryable.
- **No PEP list.** Screening depends on vendor data and the sworn statement.
- **"No confiables" base is not queryable** per CUIT; apócrifos are.
- Strengths: ARCA constancia WS is rich, DNI → CUIL via A13, credit data from BCRA is free and open, and RNS + IGJ open data is available in bulk under CC-BY.

---

## 10. Open questions (for ARCA, RENAPER and legal counsel)

1. How can a B2B platform use RENAPER SID without breaching the no-resale clause?
2. Can a private company enable `ws_sr_padron_a4` (relations: presidents, directors, partners)? What quotas apply to the constancia WS at KYB volume?
3. What launch geography is realistic? CABA-registered companies are well covered; Buenos Aires province and Córdoba are not.
4. Which customer segment and which UIF resolution drives the policy (PSP under 200/2024 vs banks under 14/2023 vs ALyCs/CNV)? That sets the required fields and the 10% UBO depth.
5. How is applicant representation proven without a remote CUIT-control check? Options: rep face match + acta/poder extraction + a bank-account ownership check (not researched).
6. Which PEP list provider covers provincial and municipal PEPs?
7. Freshness: IGJ bulk is semestral, RNS bimestral/semestral. Is that acceptable, or do IGJ Vistas/BO scraping deltas move into scope?
8. Ley 25.326 still governs; reform bills (e.g. 3397-D-2026) are pending, not passed ([AAIP](https://www.argentina.gob.ar/aaip/datospersonales/proyecto-ley-datos-personales)). Does the operator need to register databases with the AAIP (RENAPER requires the consuming entity to be registered, per search snippet)?

---

## Sources

- ARCA WS catalog: <https://www.afip.gob.ar/ws/documentacion/catalogo.asp>
- ARCA ws_sr_constancia_inscripcion manual v4.1: <https://www.afip.gob.ar/ws/WSCI/manual_ws_sr_ws_constancia_inscripcion.pdf>
- ARCA ws_sr_padron_a13 manual v1.4: <https://www.afip.gob.ar/ws/ws-padron-a13/manual-ws-sr-padron-a13-v1.4.pdf>
- ARCA ws_sr_padron_a4 manual v1.3: <https://www.afip.gob.ar/ws/ws_sr_padron_a4/manual_ws_sr_padron_a4_v1.3.pdf>
- ARCA wsapoc manual v1.0.9: <https://www.afip.gob.ar/ws/wsapoc/ManualUsuario-1.0.9.pdf>
- ARCA apócrifos micro-site: <https://servicioscf.afip.gob.ar/Facturacion/facturasApocrifas/default.aspx>
- ARCA no confiables: <https://www.arca.gob.ar/estadosAdministrativosCUIT/limitaciones/contribuyentes-no-confiables.asp>
- ARCA WS architecture: <https://www.afip.gob.ar/ws/documentacion/arquitectura-general.asp>
- RG 5529/2024 (RPBF): <https://www.argentina.gob.ar/normativa/nacional/norma-401787/texto>
- Res. UIF 112/2021: <https://www.argentina.gob.ar/normativa/nacional/355684/texto>
- Res. UIF 14/2023: <https://www.argentina.gob.ar/normativa/nacional/379085/texto>
- Res. UIF 199/2024: <https://www.argentina.gob.ar/normativa/nacional/407428/texto>
- Res. UIF 192/2024 (PEP): <https://www.argentina.gob.ar/normativa/nacional/407011/texto>
- UIF PEP news (35/2023): <https://www.argentina.gob.ar/noticias/la-uif-actualiza-su-regulacion-para-personas-expuestas-politicamente>
- RG IGJ 12/2026 primary PDF: <https://www.colegio-escribanos.org.ar/noticias/2026_11_04_IGJ-Res-Gral-12-2026.pdf>
- IGJ beneficiario final page: <https://www.argentina.gob.ar/justicia/igj/ddjj/beneficiario-final>
- IGJ informes via TAD: <https://www.argentina.gob.ar/servicio/realizar-un-pedido-de-informes-la-igj>
- IGJ Consulta de Trámites y Vistas: <https://www.argentina.gob.ar/consulta-de-tramites-y-vistas-de-igj>
- RNS dataset: <https://datos.gob.ar/ar/dataset/justicia-registro-nacional-sociedades> ; CKAN: <https://datos.jus.gob.ar/api/3/action/package_show?id=registro-nacional-de-sociedades>
- IGJ datasets CKAN: <https://datos.jus.gob.ar/api/3/action/package_show?id=entidades-constituidas-en-la-inspeccion-general-de-justicia-igj>
- RNS unified database announcement: <https://www.argentina.gob.ar/node/151495>
- Registros Locales (provincial list): <https://www.argentina.gob.ar/node/458771>
- DPPJ Buenos Aires: <https://www.gba.gob.ar/dppj/tramites_digitales> ; <https://www.gba.gob.ar/dppj/comunicaciones/tramites_distancia>
- Córdoba IPJ public data service spec: <https://portaltecnologico.cba.gov.ar/especificacion-del-servicio-de-datos-publicos-de-persona-juridica-ipj-docx>
- Boletín Oficial 2nd section PDF (example): <https://otslist.boletinoficial.gob.ar/ots/download/c085430394b8537bdaf41ccacb090302cd5f2d4936e7f4a4ea985bf97f1ab70f/0>
- RENAPER SID products: <https://www.argentina.gob.ar/sid/modalidades-y-productos> ; T&C: <https://www.argentina.gob.ar/sid-sistema-de-identidad-digital/terminos-y-condiciones> ; tariff Res. 19/2026: <https://www.boletinoficial.gob.ar/detalleAviso/primera/339006/20260303>
- BCRA Central de Deudores manual: <https://www.bcra.gob.ar/archivos/Catalogo/Content/files/pdf/central-deudores-v1.pdf> ; launch: <https://www.bcra.gob.ar/noticias/nueva-api-del-bcra-que-mejora-la-accesibilidad-a-la-central-de-deudores/> ; cheques denunciados: <https://www.bcra.gob.ar/archivos/Catalogo/Content/files/pdf/Cheques-v1.pdf> ; texto ordenado: <https://www.bcra.gob.ar/archivos/Pdfs/texord/t-ceninf.pdf>
- RePET / UIF: <https://www.argentina.gob.ar/uif/busqueda-del-terrorista> ; <https://repet.jus.gob.ar/>
- OA asset declarations dataset: <https://datos.gob.ar/ko_KR/dataset/justicia-declaraciones-juradas-patrimoniales-integrales-caracter-publico>
- CNV RG 1131/2026: <https://www.boletinoficial.gob.ar/detalleAviso/primera/341302/20260429>
- PJN public lookup: <https://www.csjn.gov.ar/archivo-cij/nota-13413-Se-realizaron-m-s-de-600-mil-consultas-online-de-causas-judiciales.html>
- Data protection bills: <https://www.argentina.gob.ar/aaip/datospersonales/proyecto-ley-datos-personales>
