---
name: exact_surface_route_verification
description: Use before diagnosing a user-visible browser or device failure, declaring a route unavailable or manual only, or claiming a capability, file, endpoint, or result is absent. Pin the exact surface the user sees, verify the current route, and scope absence claims to what was inspected.
---

# Verify the exact surface and current route

## Pin the exact surface first

- Name the exact host, device, operating system, browser, profile, tab, extension, account, network, checkout, and version that the user is seeing before you diagnose the failure.
- Treat a result from another device, profile, tab, checkout, or account as evidence about that surface only. Do not transfer it to the user's surface without a matching check.
- Ask one short question when the surface cannot be identified from the evidence. State which surface you checked while you wait.
- Separate a stalled or partial load from cache, service worker, login, extension, and server failures. Reload or open a fresh tab on the same surface before you recommend clearing site data, signing in again, or other disruptive recovery.

## Verify the current route before a negative claim

- Check the current implementation, installed command line tools, bridges, connectors, recent successful runs, and connection state before you say a route is unavailable, unsupported, or manual only.
- Distinguish a technical limit from a policy prohibition, a stale rule, a missing permission, and a route that exists but has not been tested. Name which one applies and cite the check that showed it.
- Check what a route actually builds, sends, reads, or deploys, including the checkout or commit it uses, before you rely on it or ask the user to do the step manually.
- Prefer a verified command line, bridge, or connector route over dashboard and manual steps when it can perform the same read or authorized change and no user-set prohibition or manual confirmation boundary requires the manual step.

## Scope absence claims to what was inspected

- Search the relevant specification, related endpoints, file inventory, logs, and saved artifacts before you say a capability, classification, file, or result does not exist.
- Scope every absence claim to the endpoints, fields, folders, versions, and time range you actually inspected. Mark the uninspected remainder as unverified.
- Read back the created or changed object, such as the branch, head, commit, file, thread, run, or setting, before you report success. Report the requested value, the saved value, and the effective value separately when they can differ.

## Report the checked surface and the next step

- Report the exact surface checked, the evidence found there, and what remains unverified in one short block.
- Give the least disruptive next step first. Escalate to clearing data, reinstalling, reauthenticating, or manual work only after the exact surface check supports it.
- Flag a possibly stale rule or manual only note for the user's decision when current evidence suggests it no longer matches the implementation. Never update or override a user-set prohibition or manual confirmation boundary on your own authority, and keep following it until the user decides.

## Alternatives for better results

- Reproduce on the user's exact surface when a remote or alternate surface disagrees with the user's report.
- Use recent successful run logs to test whether a route is truly unavailable or only described that way by an older note.
- Keep a short surface tuple in the working notes for long tasks so later turns do not drift to another device, profile, checkout, or account.
