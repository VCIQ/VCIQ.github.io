# Personal-site storage policy

## Scope

The owner has chosen no new storage spending. Use the existing GitHub Pages and
Supabase resources; do not require a paid object-store subscription to publish
the site. Free quotas are finite. This policy does not promise unlimited history
or an independent backup that has not been configured and restored successfully.

## Public research reports

- Automatically discovered reports are a metadata and external-link index.
  Keep the title, publisher, company, date when known, summary, original PDF URL,
  and source page. Do not download or publish automatic PDF copies.
- Keep the `/reports/pdf/<slug>/` reading-page addresses usable. They present
  the summary and explicit links to the original PDF and source website.
  Opening a report page must not preload the third-party PDF in an iframe.
- Link discovery is not proof that the full PDF was downloaded or validated.
  Source websites control their availability, access requirements, and versions.
- Current lists keep their existing 3-per-company / 48-total window. Lightweight
  historical link records separately preserve older reading-page routes, even
  when a company leaves the current tracking configuration. The entire report
  index is limited to 2 MiB. At that limit, refresh fails before replacing the
  previous index; it does not automatically delete unique historical links.
- Merge only exact original-URL identities or previously verified file content
  identities. Shared company source pages and similar titles are not duplicate
  identities. Preserve old report slugs as aliases when merging metadata.
- User-uploaded documents without external originals retain one local copy per
  distinct file. Historical document IDs can point to that one copy. Equal
  titles or file sizes alone do not establish equal content.

## Measured baseline and gates

Baseline commit: `da82e2e64c669c41817958b622c7e80c10dadc60`.

| Category | Baseline bytes | Policy |
| --- | ---: | --- |
| All tracked files in that tree | 152,361,230 | Distinct from Git history size |
| Files under `public/` | 131,443,290 | Project budget: 80,000,000 bytes after migration |
| 33 automatic PDF copies | 87,357,492 | External links, zero local automatic PDFs |
| One repeated uploaded PDF | 522,153 | Reuse the original file and retain both document routes |
| Unique uploaded PDF/DOCX files | 4,467,244 | Preserve all three unique originals |

Removing the automatic PDFs and the repeated upload saves **87,879,645 bytes**
of files in the current tree, before small metadata/code changes. It does not
erase old Git objects or reclaim that amount from the GitHub repository history.
No history rewrite is part of this change. Direct URLs to removed binary copies
are retired; stable report and document reading-page routes remain available.

`npm run check:storage` measures the public directory, rejects automatic PDF
copies, and compares uploaded file contents with SHA-256 to reject duplicate
physical copies across every upload channel. It runs in frontend CI and both
before and after `npm run build:pages`, including its generated public data.
The 80 MB gate is a project choice with headroom above the approximately 44 MB
post-migration baseline, not a representation of a hosting-provider quota.

## Existing article and evidence boundaries

- The current article snapshot already removes exact canonical-URL duplicates
  and caps the newest-first set at 1,200 articles. The audited baseline had
  612 articles and no duplicate ID, original URL, or canonical URL.
- Multiple sources reporting an event, or revised editions of a report, remain
  distinct evidence. Do not delete them based only on a similar title.
- Source-health records already retain the latest 30 runtime samples per source.
  Repeated counters at different observation times are different observations.
- The research-event ledger already has 180-day, 2,500-event, and 4 MB bounds.
  Preserve its exact historical reference identifiers.

## Private storage and spending boundaries

The existing private archive uploader rejects a new write when database usage
plus its 32 MiB reserve would exceed 400,000,000 bytes. Its immutable hash-keyed
rows are read back and verified before a successful receipt. This is a
conservative application guard; it does not govern other database writers or
the organisation-wide billing calculation. No automatic archive deletion or
additional production archival schedule is enabled by this report-link change.

The last measured production-shaped source + terminal archive pair was
4,692,019 compressed bytes. At 12 pairs/day that would add about 56.3 MB/day
or 1.69 GB/30 days, before database overhead. This is an estimate from a sample,
not current measured growth. Unlimited complete history cannot fit a free tier.

An independent private backup is a separate acceptance item. A prototype, a
public Actions artifact, or the existing primary database is not evidence that
an independent, recoverable copy exists.

## Free resources reviewed

Official pages checked for the zero-spending decision:

- [Supabase pricing](https://supabase.com/pricing): Free includes 500 MB database
  size, 1 GB file storage, 5 GB ordinary egress and a separate 5 GB cached-egress
  allowance. Idle free projects can pause after one week.
- [Supabase database size](https://supabase.com/docs/guides/platform/database-size):
  quota and physical disk limits differ. Do not assume reaching 500 MB is a
  dependable automatic write stop. Keep application headroom.
- [Supabase backups](https://supabase.com/docs/guides/platform/backups): Free
  users should make their own off-site exports; database backups do not contain
  Storage object bytes.
- [Backblaze B2 pricing](https://www.backblaze.com/cloud-storage/pricing) and
  [signup](https://www.backblaze.com/sign-up/cloud-storage): the first 10 GB is
  free and signup does not require a credit card. It is an optional candidate,
  not an account or backup already configured for this site.
- [B2 caps](https://www.backblaze.com/docs/en/cloud-storage-data-caps-and-alerts):
  free usage is not an unconditional spending lock. Verify caps, keep a private
  bucket and application byte limits, and avoid paid extras before adopting it.
- [Cloudflare R2 setup](https://developers.cloudflare.com/r2/get-started/): R2
  requires subscription checkout and bills usage beyond its free allowance.
  It is not required for this zero-new-spending implementation.

Before any future provider change, verify the live plan, limits, restore path,
and cost controls again. No account, subscription, or billing setting is changed
by this code.
