/** Keep every explicitly configured company visible; limit only event-derived additions. */
function uniqueNames(values: readonly string[]): string[] {
  const result: string[] = [];
  const seen = new Set<string>();
  for (const raw of values) {
    const value = raw.replace(/\s+/g, " ").trim();
    const key = value.toLocaleLowerCase("zh-CN");
    if (!value || seen.has(key)) continue;
    result.push(value);
    seen.add(key);
  }
  return result;
}

export function selectTrackCompanyDisplayNames(
  configuredCompanies: readonly string[],
  observedCompanies: readonly string[],
  catalogCompanyNames: ReadonlySet<string>,
): string[] {
  const configured = uniqueNames(configuredCompanies);
  const limit = Math.max(20, configured.length);
  return uniqueNames([...configured, ...observedCompanies])
    .slice(0, limit)
    .filter((name) => !catalogCompanyNames.has(name.toLocaleLowerCase("zh-CN")));
}
