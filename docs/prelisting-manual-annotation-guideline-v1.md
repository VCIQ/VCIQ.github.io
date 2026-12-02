# VCIQ Pre-listing Financing News Manual Annotation Guideline v1

Status: draft for reviewer use; not a production policy until approved.

## 1. Scope and unit of annotation

Annotate one publisher article at a time. The primary unit is an **article-level financing/investment claim**, not a company name, search result, RSS row, or inferred transaction.

For every article, record:

- whether the article is accessible and whether the visible text is sufficient;
- whether it reports a financing/investment event involving the tracked company;
- the tracked company's role in that event;
- round, amount, currency, event date and their exact evidence;
- every explicitly disclosed investor and its role;
- whether the article is an original report, company/investor announcement, syndicated copy, or uncertain;
- unresolved contradictions and reviewer decision.

Do not infer event date from publication date. Do not infer an investor from co-mention, portfolio relationship, logo, author affiliation, or a previous round.

## 2. Article relevance labels

Use exactly one:

- `financing_event`: article explicitly reports a financing/investment event involving the tracked company.
- `investment_by_tracked_company`: tracked company is the investor, not the recipient.
- `non_financing`: article is about a partnership, product, hiring, conference, market commentary, or another non-financing topic.
- `historical_financing_mention`: financing is mentioned as background, not the article's reported event.
- `ambiguous`: available source does not support a reliable decision.
- `unavailable`: publisher page cannot be accessed or inspected sufficiently.

An article with no investor names may still be a valid financing event. An article with investor names is not automatically a financing event.

## 3. Company role

Use one of:

- `funding_subject`: tracked company receives financing.
- `investor`: tracked company provides capital to another entity.
- `investee`: tracked company is the recipient in an investment by another entity.
- `partner`: partnership or strategic cooperation without an explicitly reported financing.
- `mentioned`: company is only mentioned.
- `unknown`: role cannot be established.

Keep article relevance and company role as separate fields.

## 4. Investor role

Use one of:

- `lead`: source explicitly says lead investor / lead / 领投.
- `co_lead`: source explicitly says joint lead / 联合领投. If the article names multiple joint leads, each receives this role.
- `follow`: source explicitly says follow-on / 跟投.
- `participant`: source explicitly says participated / 参与投资 / 参投 without a lead/follow designation.
- `investor_unspecified`: source gives a list of investors but does not allocate individual roles.
- `not_disclosed`: financing is confirmed but the source does not disclose investors.
- `unclear`: wording is insufficient to allocate a role.

Do not upgrade `investor_unspecified` to lead or participant based on sentence order. Preserve the exact source wording in `evidenceText`.

## 5. Investor names and entity resolution

Store the disclosed name exactly as printed, after only harmless whitespace normalization. Separately store:

- `canonicalEntityId` (nullable);
- `canonicalName` (nullable);
- `aliasEvidenceUrl` (nullable);
- `identityResolutionStatus`: `resolved_exact`, `pending_review`, `ambiguous`, or `unresolved`.

Do not merge a fund, fund manager, parent company, government platform, subsidiary, or co-investment vehicle unless an authoritative source establishes the relationship and the relationship type is recorded. Similar names are not sufficient.

## 6. Event fields and evidence

For each field, store the value, evidence sentence, and evidence URL separately.

- `round`: only the round explicitly attributed to the target event.
- `roundAmount`: financing round amount; do not confuse with valuation or an investor's own contribution.
- `currency`: retain the source currency; do not perform FX conversion in the annotation layer.
- `eventDate`: only a date explicitly stated as the financing/closing date. Otherwise null.
- `publishedAt`: publisher publication date; never copy this into eventDate.
- `investorAmount`: only if the source explicitly discloses that investor's own contribution.

If a field is absent, use null plus `not_disclosed`; do not guess.

## 7. Cross-media event identity

Two articles may be proposed as the same event only when company identity, round, event timing, amount/currency and transaction context are compatible. Investor-list overlap is supporting evidence, not proof.

Record separately:

- `sameEventDecision`: `same_event`, `different_event`, or `undetermined`;
- `sourceIndependence`: `independent_reporting`, `press_release_syndication`, `same_source_republication`, or `unknown`;
- `canonicalEventId`: only after human approval;
- source-to-source evidence and contradictions.

A company announcement and media copy of that announcement may support the event's existence but are not two independent reports. Never merge automatically solely because headlines, amounts, or investor names match.

## 8. Reviewer workflow

1. Open the original publisher URL and inspect the full article, not only the search snippet.
2. Verify that the article concerns the tracked company and identify its role.
3. Identify the exact transaction described; separate current financing from prior rounds and peer-company examples.
4. Transcribe each investor name and role with the exact evidence sentence.
5. Record missing fields as null/not disclosed.
6. Compare candidate cross-media articles and determine whether they are independent sources.
7. Set decision, reviewer, review timestamp, and a concise rationale.
8. A second reviewer adjudicates any disagreement before Gold promotion.

## 9. Gold promotion gate

A record is eligible for Gold only after human review confirms:

- accessible source evidence;
- article relevance and company role;
- event identity, round and amount where disclosed;
- investor names and roles, including explicit absence/non-disclosure;
- event date only where explicitly supported;
- entity resolution or an explicit unresolved state;
- cross-media relation or an explicit undetermined state.

Gold is not synonymous with high model confidence, CI success, a source count, or a populated field. Unresolved records remain out of Gold.

## 10. Evaluation

Evaluate at article level and investor-mention level separately.

Report at minimum:

- article relevance precision/recall/F1;
- company-role accuracy;
- investor-name precision/recall/F1;
- investor-role accuracy on correctly matched names;
- entity-resolution exact-match accuracy, with unresolved/ambiguous reported separately;
- event-clustering pairwise precision/recall and false-merge count;
- coverage: accessible articles / attempted articles.

Do not calculate recall from only articles where the extractor returned investors. Include zero-mention articles and manually inspect them. Do not count inaccessible pages as negative examples. Report denominators and confidence intervals where sample size permits.

## 11. Required provenance

Every annotation must preserve source URL, publisher, publication timestamp if available, fetch method/status, exact evidence text, annotator, review timestamp, decision and rationale. Corrections must be append-only or versioned; do not silently overwrite the machine proposal.
