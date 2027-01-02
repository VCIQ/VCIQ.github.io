# Venture taxonomy runtime integration

## Sources of truth

The private `VCIQ/tracking-admin` PostgreSQL taxonomy registry is the management source of truth for:

- sector identities, aliases and discovery keywords;
- independently managed business object types;
- many-to-many sector/object-type relations.

The public repository keeps a validated runtime projection at `config/venture_taxonomy.json`. Its `trackMappings` are public collection policy and remain locally owned by this repository. The private registry may update sector/type/relation data but cannot overwrite or delete track mappings. It may also export append-only audited sector-merge redirects; the public sync writer uses those redirects to remap existing track mappings to the surviving sector, including multi-step merges, and rejects cycles or unknown final targets.

## Cross-repository synchronization

1. An authenticated administrator selects **同步至公开采集端** in the private taxonomy workbench.
2. The private server reads the current PostgreSQL projection and dispatches `.github/workflows/sync-venture-taxonomy.yml` in this repository using the existing server-side `GITHUB_WORKFLOW_TOKEN`.
3. The workflow checks the triggering GitHub actor against `config/tracking_admins.json`.
4. `tools/sync_venture_taxonomy.py` validates schema version, stable slugs, runtime adapters, relation references and every existing track mapping.
5. The writer preserves `trackMappings`, writes to a temporary file and atomically replaces the projection only after validation. A no-op does not create a commit.
6. A changed projection is committed to `main`; the normal scheduled-sync workflow then consumes the updated taxonomy.

The public workflow never receives a database URL, database credential, Cloudflare Access token or private audit record. The only payload is the public taxonomy projection.

## Runtime consumers

- `tools/tracking_taxonomy.py` adds governed sector names, aliases and keywords to discovery identity terms.
- `tools/expand_tracking_entities.py` appends taxonomy sector terms after owner-maintained keywords, within the existing bounded query planner. Existing manual keywords retain precedence.
- `tools/entity_resolution.py` validates an optional `taxonomyType` against the same registry and checks that its `runtimeKind` matches the requested company/person/topic resolver.
- `lib/entity-resolution.ts` applies the same compatibility gate for browser capture.
- `lib/tracking-capture.ts` includes `taxonomyType` in capture IDs and records, so the same legal entity captured as an investment institution and as an investment project does not collapse into one capture record.
- `tools/reconcile_entity_resolution.py` and the company-trust pipeline preserve the type. Funds and investment institutions are not silently promoted into the operating-company publication path.

## Identity contract

`runtimeKind` is an adapter only:

| Taxonomy type | Runtime kind | Meaning |
|---|---|---|
| investment-institution | company | Institution identity and investment activity |
| fund | company | Fund vehicle/product, not an operating company profile |
| investment-project | company | Financing/investment project |
| founder | person | Founder identity |
| investor | person | Investor/decision-maker identity |
| technology | technology | Technical topic or route |
| company | company | Operating/industry company |

The business taxonomy type is retained as `taxonomyType`; it must not be inferred from the runtime adapter.

## Safety and rollout

- Invalid or mismatched taxonomy types are queued for review; they do not silently fall back to company.
- Unknown or duplicate slugs and dangling relations fail the sync.
- If a sector removal would orphan a current public track mapping without a valid audited merge redirect, the sync is rejected and the previous projection remains unchanged.
- The sync is explicit and event-driven; it does not add a new schedule, paid API, crawler request or automatic publication path.
- This PR does not deploy the private admin app or apply its PostgreSQL migration. The admin migration must be applied through its existing controlled migration process before the sync button is used in production.
