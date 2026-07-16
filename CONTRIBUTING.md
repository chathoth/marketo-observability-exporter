# Contributing

Issues and PRs are welcome.

## Verify before claiming

- `pytest tests/` - unit and integration tests, including the
  documented rate-limit and token-expiry behaviors
- `./integration_test.sh` - the full stack (exporter, Prometheus,
  Grafana), real metrics through every layer

CI runs the `pytest` suite automatically on every PR - it has no
external dependency and needs no credentials, so it's safe to run
unattended.

## Read-only by design

`src/marketo_exporter/client.py` has no methods for `POST`/`PUT`/
`DELETE` - only `GET`. If you're adding a new Marketo API integration
to this exporter, keep it that way. An observability tool has no
legitimate reason to write to the system it's observing.

## Verify endpoint shapes, don't assume

If you add a new Marketo API call, check its real shape against
Adobe's current Marketo developer documentation before writing the
integration - not from memory, not from an old blog post. Marketo's
API has real, documented quirks (see `docs/02-Marketo-API-Rate-Limits-Explained.md`)
that are easy to get wrong if you don't check.

## Keep the docs/ chapters accurate

If a change affects what a chapter describes, update the relevant
`docs/*.md` file in the same PR.
