# 01 - Why Observe a SaaS Dependency

## The gap

Marketo runs your marketing automation - campaigns, lead scoring,
email delivery, webhook syncs to your CRM. If you're the platform
team, you probably don't own it, but you're often the one paged when
"leads stopped syncing" or "the newsletter didn't go out." Marketo's
own Admin console has this data: API usage under
*Integration > Web Services*, campaign logs per-campaign, bulk export
job history. All real, all accurate.

The gap isn't the data - it's that none of it shows up anywhere your
team is already looking, and none of it can page anyone.

## What this project is honestly for

**Not** exposing hidden Marketo internals. **Is**: taking data
Marketo already exposes via its own documented REST API and putting
it where an SRE/platform team actually operates - a Prometheus/Grafana
stack, the same one watching your real infrastructure.

Three concrete things this buys you that clicking around Marketo's
UI doesn't:

1. **Alerting.** `marketo_api_daily_quota_used / marketo_api_daily_quota_total > 0.9`
   as a real Prometheus alert rule. Marketo has no equivalent - it
   just starts returning error 607 once you're over quota, and you
   find out from a broken integration, not a warning.
2. **Trend visibility.** A time series of campaign error rate over
   weeks shows a slow degradation before it's an incident. Marketo's
   reporting is largely point-in-time.
3. **One pane of glass.** If your team already has Grafana open for
   everything else, Marketo's health showing up there means nobody
   has to remember it's a separate system requiring a separate login
   and a separate habit of checking.

## The design principle this project holds to

**Every API call this exporter makes is read-only (`GET`).** An
observability tool has no legitimate reason to write to the system
it's observing - see `src/marketo_exporter/client.py`, which has no
`POST`/`PUT`/`DELETE` methods at all, not just a convention followed
by discipline. Chapter 2 explains a related constraint: even read-only
calls have a real cost against Marketo's shared API quota, which
shapes how this exporter is designed to poll.

## Next

[02 - Marketo API Rate Limits Explained](./02-Marketo-API-Rate-Limits-Explained.md)
