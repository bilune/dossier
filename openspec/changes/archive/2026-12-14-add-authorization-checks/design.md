# Design

## Inputs on the submission

`POST /v1/submissions` accepts, all optional:

- `applicant`: `{dni, name}`;
- `identity_verification`: `{result: match | no_match, dni, vendor, reference, verified_at}`, the
  customer's own identity check of the applicant (argentina.md §2.7 signal 2);
- `bank_account`: `{titular_cuit, result: match | no_match, reference}`, a titularity check of an
  account (signal 3).

They are stored as JSON on the submission and returned with it.

## Subjects

`CheckPlanner::SUBJECTS` maps a subject to a list of identifier lists, one task each:

| Subject | Identifiers |
|---|---|
| `business.tax_id` | `ar.cuit` |
| `applicant.dni` | `ar.dni` of the applicant, none without one |
| `case.entity_name` | `entity.name`: the legal name grounded in the constancia, else the estatuto |
| `case.people` | `person.name` of each person of the case |
| `case.people_with_dni` | `person.name` plus `ar.dni` when known |

The case's people (`CasePeople`) are the applicant, the acta's officers, the register's natural-person
holders, the poder's attorneys, the declared beneficial owners and those the ownership derivation
finds, read from the case's current documents and merged by DNI (a person without DNI is kept by
normalized name). A person without a matchable name is not screened.

## Applicant authorization

`Derivations::ApplicantAuthorization` reads the acta, poder and estatuto and the IGJ roles of the
applicant's DNI. Signals:

- `applicant`: `present` or `missing`;
- `officer`: `in_force`, `expired` or `none`, over acta officers with the applicant's DNI and a
  representative role (`params.representative_roles`; alternates such as DIRECTOR SUPLENTE do not
  represent the company);
- `registry_applies`: the estatuto names IGJ as registry or CABA as jurisdiction;
- `registry_corroborated`: an IGJ role of the applicant for the company's CUIT;
- `attorney`: `valid`, `expired`, `validity_unknown` (the term was rejected by the verifier),
  `insufficient_powers`, `grantor_unverified` or `none`. Valid means
  the applicant is named in a poder whose `valid_until` is absent (open-ended) or not before the
  reference date, with a power in `params.sufficient_powers` (`administracion`, `bancario`, `general_amplio`), signed by a person whose name matches
  a representative officer of the acta whose mandate covered the grant date.

Rules, first match: no applicant `unverified applicant_unknown`; officer in force and corroborated or
outside IGJ `pass`; valid attorney `pass`; officer in force but missing from IGJ
`warn officer_not_in_registry`; expired mandate `warn mandate_expired`; expired poder
`warn poder_expired`; unreadable term `warn poder_validity_unknown`; insufficient powers `warn poder_insufficient_powers`; unverified grantor
`warn poder_grantor_unverified`; otherwise `fail no_authority`. The mandate, poder and `no_authority` items
request the acta or the poder.

## Control proof

`Derivations::ControlProof` counts independent signals: the officer match (as above: in force and
corroborated or outside IGJ), an identity verification that matched the applicant's DNI, and a bank
account whose titular CUIT is the company's with a matching result. `strength` is `strong` (two or
more), `single` or `none`; rules give `pass`, `warn control_proof_single_signal` and
`unverified control_proof_unavailable`.

## Rules without a task

A connector condition about a capability the check asked nobody about (no subject known) matches
nothing, instead of raising.

## Versions

The pack moves to 0.3.0, the rule pack to `ar/rules@0.3` and `pol_ar_default` to version 3.

## Watchlists

`watchlists` reads the constancia, estatuto, acta, register and poder (it waits for them) to know
whom to screen; the beneficial owners come from running the ownership derivation over the same
documents. It asks
`screening.sanctions` about the company name and every person, and `screening.pep` and
`screening.adverse_media` about every person with DNI when known. Its derivation only says whether
the company name was known. Rules: a source that did not answer leaves it unverified; an unknown
company name `warn entity_name_unknown`; any sanctions hit `warn sanctions_hit`; any PEP match
`warn pep_match`; any adverse media article `warn adverse_media_hit`; otherwise `pass`. Merged inputs
keep every subject's facts. A rule about a capability that has no task matches nothing.
