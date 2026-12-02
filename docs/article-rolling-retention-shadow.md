# Article rolling retention: shadow rollout

The frequent refresh could replace an entire historical source batch before
quality gates and global capacity were applied. The experimental
`--rolling-retention` option preserves eligible history, applies source
quarantine/link policy and classification/publication checks first, selects
stronger whole records during URL/title/event deduplication, and applies the
existing adaptive source limits and global capacity (1200) last.

Production scheduling and the default crawler path remain unchanged.

## Verification

```sh
python -m unittest tests.test_article_candidate_retention
python -m tools.audit_article_retention_replay --before c72afedc --after 49940d46 --ledger /tmp/vciq-retention-shadow.json
```

The replay uses a real historical baseline and only the newly published rows
visible in the later snapshot. It is not a raw historical crawl reconstruction;
rejected candidates and repeat observations are unavailable, and the later
source statuses are proxy inputs. Current configuration is used.

The optional live shadow workflow runs on an isolated checkout with read-only
repository permissions. It cannot push data or deploy Pages. Raw RSS/Atom
parser entries record reason codes and hashed title/URL identities; other
adapters currently enter the ledger at parsed acceptance. Indistinguishable
repeated identities are recorded as occurrences, not falsely assigned a unique
winner. Post-processing reconciliation uses exact identities and explicitly
reports downstream removals or identity changes. The detailed ledger is not
committed or uploaded to a public artifact. A private persistent sink and
parser-level coverage of the other adapters remain rollout requirements.

Before production activation: independently review source authority and
retention semantics; complete a real news shadow collection and compare the
same captured candidates using both algorithms; verify full-refresh and
publication/rebase interactions; approve the private ledger sink and the
separate activation change.
