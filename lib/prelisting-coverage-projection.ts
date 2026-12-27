import type { CollectionCount, PrelistingCollectionView } from "./prelisting-collection-summary";

// This is a small public display projection, not an alternate article or ledger input.
type CoverageInput = Pick<PrelistingCollectionView, "snapshotState" | "snapshotGeneratedAt" | "batchObservedAt" | "retainedCompanyCount"> & {
  rows: readonly { retained: CollectionCount }[];
  indexCoverage?: { counts: ReadonlyMap<string, number>; articleCount: number } | null;
};

function companyLabel(value: number | null, total: number, lowerBound = false) {
  return value === null || total === 0 ? "待核验" : `${lowerBound ? "≥ " : ""}${value} / ${total} 家`;
}

function timeLabel(value: string | null) {
  if (!value) return "待核验";
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).format(new Date(value));
}

export function projectPrelistingCoverage(report: CoverageInput) {
  const total = report.rows.length;
  // Unknown companies cannot contribute zero. With incomplete evidence, a
  // positive observed count is only a lower bound, not complete coverage.
  const exact = report.snapshotState === "matched" && report.batchObservedAt
    ? report.rows.filter(row => row.retained.kind === "exact" && row.retained.value !== null)
    : [];
  const retained = exact.filter(row => row.retained.value! > 0).length;
  const complete = total > 0 && exact.length === total;
  const runCount = complete || retained > 0 ? retained : null;
  const index = report.indexCoverage;
  return {
    currentRunLabel: companyLabel(runCount, total, !complete),
    snapshotLabel: companyLabel(report.retainedCompanyCount, total),
    indexLabel: index && total > 0 ? `${companyLabel(index.counts.size, total)} · ${index.articleCount} 篇` : "待核验",
    snapshotGeneratedAt: report.snapshotGeneratedAt,
    snapshotTimeLabel: timeLabel(report.snapshotGeneratedAt),
    batchObservedAt: report.batchObservedAt,
    batchTimeLabel: timeLabel(report.batchObservedAt),
  };
}

export type PrelistingCoverageProjection = ReturnType<typeof projectPrelistingCoverage>;
