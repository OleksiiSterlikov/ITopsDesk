# Release gate sign-off

This document is the required external gate record for tagging and launching `v0.1.0`. Do not mark
a gate as passed unless the named owner has executed the check and recorded evidence.

## Release candidate

| Field | Value |
| --- | --- |
| Candidate code commit | `0892cdc` |
| Candidate code CI run | https://github.com/OleksiiSterlikov/ITopsDesk/actions/runs/29717204864 |
| Final tag commit | Fill after all external gates pass. |
| Candidate evidence | `docs/operations/mvp-release-candidate.md` |
| Target tag | `v0.1.0` |
| Tag status | Blocked until all external gates below are passed. |

## External gates

| Gate | Owner | Status | Evidence required |
| --- | --- | --- | --- |
| OSLK/KeePassXC restore/open drill | `OSLK-admin` | Pending | Restored copy path or backup identifier, KeePassXC open result, operator, date, destroyed-copy confirmation. |
| Business UAT sign-off | Business owner and IT lead | Pending | Completed `docs/user-guides/uat-checklist.md`, blocking defect list, approver names and date. |
| Production reverse proxy/TLS verification | DevOps | Pending | Target URL, TLS result, proxy headers, `/health/ready/` result through proxy, operator and date. |
| Staging or target dry-run | DevOps | Prepared locally; target evidence pending | Completed `docs/operations/staging-dry-run.md` on the target-like host. |

## Sign-off log

Add one entry per gate when it is actually executed.

```text
Gate:
Status:
Environment:
Operator:
Approver:
Date:
Evidence:
Blocking defects:
Follow-up actions:
```

## Tagging rule

Create `v0.1.0` only after all external gates are passed:

```bash
git tag -a v0.1.0 -m "Release v0.1.0"
git push origin v0.1.0
```

If any gate is pending or failed, do not create the tag. Use another release-candidate commit after
fixes are merged.
