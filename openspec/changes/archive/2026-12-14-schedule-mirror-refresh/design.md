## Decision

`dossier.workers.mirrors.refresh_due` refreshes the sources whose current load is missing or older
than `REFRESH_EVERY[source]`, defined as a quarter of each connector's `MAX_AGE` (12 hours for
apócrifos and the sanctions lists, 42 hours for RNS and IGJ), so three failed cycles still leave the
mirror fresh. The worker runs it on its own thread and connection every five minutes, next to the
health probes. Refreshes already serialize per source with an advisory lock, so several workers
never load the same source at once; a source locked elsewhere is skipped.

## Alternatives

- A Solid Queue recurring job in Rails: the refresh code and its credentials live in Python.
- A cron entry calling `make mirrors`: nothing in the local stack runs cron.
