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
| `applicant.igj_officer` | `ar.dni` of the applicant when IGJ must corroborate them as an officer in force (the company is not known to be registered elsewhere), else none |
| `case.entity_name` | `entity.name`: the constancia's legal name when its CUIT is the company's, else the estatuto's |
| `case.people` | `person.name` of each person of the case |
| `case.people_with_dni` | `person.name` plus `ar.dni` when known |

The case's people (`CasePeople`) are the acta's officers, the register's natural-person holders
(by DNI, CUIL or personal CUIT, whatever their share, or by name when the identifier is unreadable
and the row is not a company), the poder's attorneys, the beneficial owners
the ownership derivation finds, the declared ones and the applicant. One entry is kept per DNI and
normalized name, so a person known under two names is screened under both. A person without a
matchable name is not screened. Identical questions are asked once.

A derived check starts once its document checks have settled, and its subjects are resolved from the
document versions those checks accepted, the same versions its derivation reads. An RFI answer
bringing one of its types sends it back to `pending`, also while it runs a re-check.

## Applicant authorization

`Derivations::ApplicantAuthorization` reads the constancia, estatuto, acta and poder, and the IGJ
roles of the applicant's DNI when they were asked for. Signals:

- `applicant`: `present` or `missing`;
- `acta`: `matches` when its grounded company name equals the company's, `mismatch` otherwise,
  `company_unknown` without the company's name, or `missing`; only a matching acta's officers
  count. The company's name is the one the constancia grounds next to the submission's CUIT; names
  must be equal, not contained in one another;
- `officer`: over acta officers with the applicant's DNI and a representative role
  (`params.representative_roles`; alternates such as DIRECTOR SUPLENTE do not represent the
  company): `in_force`, `expired` (grounded end before the reference date, whatever the start),
  `not_started`,
  `dates_unknown` or `none`;
- `registry`: `igj` when the estatuto's registry or jurisdiction names IGJ or CABA, `other` when it
  names something else, `unknown` when it names neither;
- `registry_corroborated`: an IGJ role of the applicant for the company's CUIT;
- `officer_match`: in force, and corroborated unless `registry` is `other`;
- `attorney`: `valid`, `expired`, `validity_unknown`, `insufficient_powers`, `grantor_unverified` or
  `none`. A poder is in force from a grounded `granted_on` on or before the reference date until
  `valid_until` (absent means open-ended); a term the verifier rejected is `validity_unknown`. Valid
  also needs a power in `params.sufficient_powers` (`administracion`, `bancario`, `general_amplio`)
  and the company as grantor (grounded `grantor_cuit`, else grounded `grantor` name), signed by a
  representative officer whose mandate covered the grant date.

Rules, first match: no applicant `unverified applicant_unknown`; `officer_match` `pass`; valid
attorney `pass`; no company name to compare `warn company_name_unknown` (asks for the constancia);
acta of another company `warn acta_company_mismatch`; officer in force but not
corroborated `warn officer_not_in_registry`; expired mandate `warn mandate_expired`; mandate not
started or with unreadable dates `warn mandate_unverified`; expired poder `warn poder_expired`;
unconfirmed term `warn poder_validity_unknown`; insufficient powers `warn poder_insufficient_powers`;
unverified grantor `warn poder_grantor_unverified`; otherwise `fail no_authority`. Each warn about the
acta or the poder, and `no_authority`, asks for that document.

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
