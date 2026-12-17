# dossier

A multi-country KYB (Know Your Business) verification platform prototype, starting with Argentina.
A *dossier* is the compliance file a KYB process builds for a company: who the company is, who runs it,
who owns it, and the evidence behind each answer.

Status: prototype. Every external source and model provider runs against local simulators.

## Quickstart

Requirements: macOS with Homebrew and Docker.

```sh
brew bundle
make bootstrap
make help
```

How to work in this repository, for people and agents alike: [AGENTS.md](AGENTS.md).

## Demo

```sh
make up
make demo
```

`make demo` starts the source simulator, document pipeline, connector worker, jobs and web app on a
fresh `dossier_demo` database, then runs four cases through the public API with the synthetic dataset:

1. an ARCA constancia outage: the check turns unverified, a re-check a few seconds later reaches ARCA
   and the case is approved;
2. a complete case under `pol_ar_auto_approve`, approved without a reviewer;
3. the same case under the default policy, routed to review and approved by an analyst;
4. a case missing its acta: the rules request it, the applicant uploads it and the case is approved.

Each case prints its statuses and check outcomes. The run takes under a minute and prints where to
look: the review console on <http://localhost:3010/console> with the API key it created, each case's
verification report in `tmp/demo/`, its trace in Grafana and the dashboards. In a terminal the
services stay up until you press Enter; they always stop at the end, and their logs are in
`tmp/demo/`. Running it again starts over from an empty database.
