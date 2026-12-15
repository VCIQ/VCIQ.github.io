# Research Agent v1

Research Agent v1 turns the repository's structured entity snapshots into a daily, evidence-linked research brief. It does not crawl new sources itself and does not replace the existing refresh pipeline.

## Pipeline

1. Build stable snapshots for venture companies, institutions, listed-company profiles, people, capital events, and regulatory disclosures.
2. Remove execution-only timestamps and normalize unordered arrays.
3. Compare with the previous persisted snapshot. On the first run, bootstrap from `HEAD^` so the current entity library is not misclassified as entirely new.
4. Rank material changes with deterministic rules.
5. Build an evidence package from official pages, regulatory documents, and the repository's graded sources.
6. Group and summarize supported changes using local rules. Preserve evidence IDs and separate unverified leads from verified changes.
7. Validate the report and publish static JSON for the Next.js export.

## Personal deployment

External inference is disabled in code, including the HTTP transport. No model key is required. Legacy settings cannot re-enable requests. Single-event requests retain evidence without generating a model draft. Company profiles that lack sufficient verified source material remain pending review.

## Outputs

- `public/data/research_agent_daily.json`: current brief, evidence, change log, and a rolling 30-run history.
- `public/data/research_agent_snapshot.json`: normalized comparison baseline for the next run.
- `/research-agent/`: static research interface.

## Failure policy

New material briefs use `rules-only` and `model.used=false`. A run without material changes keeps the existing no-change and same-day retention rules. Historical model failures remain visible in their original reports. Only validated inference can establish model recovery. Evidence quality and publication checks still apply.

## Local validation

```bash
python -m py_compile tools/research_agent.py
python -m unittest tests.test_research_agent
python tools/research_agent.py --offline
python tools/research_agent.py --check
```

The output is research material only and is not investment advice.
