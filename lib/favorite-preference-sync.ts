const DEFAULT_TRACKING_ADMIN = "https://vciq-tracking-console.pages.dev";
const FAVORITE_PREFERENCE_PATH = "/api/tracking-admin/v1/preferences/favorite";
const PENDING_FAVORITE_SYNC_KEY = "vciq:favorites-cloud:pending:v1";
const SYNC_TIMEOUT_MS = 5_000;
const BOOTSTRAP_TIMEOUT_MS = 8_000;
const READ_TIMEOUT_MS = 8_000;
const BOOTSTRAP_BATCH_SIZE = 200;

export type FavoritePreferenceSyncAction = "save" | "remove";

export interface FavoritePreferenceSyncItem {
  id: string;
  href: string;
  title: string;
  summary?: string;
  channel: string;
  channelLabel: string;
  keywords?: string[];
  sectors?: string[];
  sources?: Array<{ name: string; url: string; level?: string }>;
  region?: string;
  company?: string;
  publishedAt?: string;
  importance?: number;
  eventType?: string;
  savedAt?: string;
}

export type FavoriteCloudRecord = {
  action: FavoritePreferenceSyncAction;
  updatedAt: string;
  item: FavoritePreferenceSyncItem & { savedAt?: string };
};

export type FavoriteCloudState = {
  available: boolean;
  records: FavoriteCloudRecord[];
  activeCount: number;
  tombstoneCount: number;
  updatedAt: string | null;
  authRequired: boolean;
  status: number;
};

type PendingFavoriteSync = {
  action: FavoritePreferenceSyncAction;
  item: FavoritePreferenceSyncItem;
  token: string;
};

let bootstrapInFlight: Promise<boolean> | null = null;
let pendingTokenCounter = 0;

function absolutePublicUrl(value: string, publicOrigin: string): string {
  try {
    const url = new URL(value, publicOrigin);
    return ["http:", "https:"].includes(url.protocol) ? url.href : "";
  } catch {
    return "";
  }
}

function trackingAdminBase(): string {
  return (process.env.NEXT_PUBLIC_TRACKING_ADMIN_URL || DEFAULT_TRACKING_ADMIN).replace(/\/+$/, "");
}

function browserOrigin(): string {
  return typeof window !== "undefined" && window.location?.origin
    ? window.location.origin
    : "";
}

function browserStorage(): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

export function buildFavoritePreferenceSyncPayload(
  action: FavoritePreferenceSyncAction,
  item: FavoritePreferenceSyncItem,
  publicOrigin = "https://vciq.github.io",
) {
  const href = absolutePublicUrl(item.href, publicOrigin);
  if (!href || !item.id || !item.title) return null;
  return {
    action,
    item: {
      id: item.id,
      href,
      title: item.title,
      summary: item.summary ?? "",
      channel: item.channel,
      channelLabel: item.channelLabel,
      keywords: item.keywords ?? [],
      sectors: item.sectors ?? [],
      sources: item.sources ?? [],
      region: item.region ?? "",
      company: item.company ?? "",
      publishedAt: item.publishedAt ?? "",
      importance: item.importance,
      eventType: item.eventType ?? "",
      savedAt: item.savedAt ?? "",
    },
  };
}

function validPendingFavoriteSync(value: unknown): value is PendingFavoriteSync {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const pending = value as Partial<PendingFavoriteSync>;
  if (pending.action !== "save" && pending.action !== "remove") return false;
  if (typeof pending.token !== "string" || !pending.token) return false;
  if (!pending.item || typeof pending.item !== "object") return false;
  return Boolean(buildFavoritePreferenceSyncPayload(pending.action, pending.item));
}

function readPendingFavoriteSyncs(): PendingFavoriteSync[] {
  const storage = browserStorage();
  if (!storage) return [];
  try {
    const parsed = JSON.parse(storage.getItem(PENDING_FAVORITE_SYNC_KEY) ?? "[]") as unknown;
    return Array.isArray(parsed)
      ? parsed.filter(validPendingFavoriteSync)
      : [];
  } catch {
    return [];
  }
}

function writePendingFavoriteSyncs(items: PendingFavoriteSync[]) {
  const storage = browserStorage();
  if (!storage) return;
  try {
    storage.setItem(PENDING_FAVORITE_SYNC_KEY, JSON.stringify(items));
  } catch {}
}

function nextPendingToken() {
  pendingTokenCounter += 1;
  return `${Date.now().toString(36)}-${pendingTokenCounter.toString(36)}`;
}

function queuePendingFavoriteSync(
  action: FavoritePreferenceSyncAction,
  item: FavoritePreferenceSyncItem,
): PendingFavoriteSync {
  const pending: PendingFavoriteSync = { action, item, token: nextPendingToken() };
  const current = readPendingFavoriteSyncs().filter((entry) => entry.item.id !== item.id);
  writePendingFavoriteSyncs([pending, ...current]);
  return pending;
}

function clearPendingFavoriteSyncIfCurrent(pending: PendingFavoriteSync) {
  const current = readPendingFavoriteSyncs();
  const next = current.filter(
    (entry) => !(entry.item.id === pending.item.id && entry.token === pending.token),
  );
  if (next.length !== current.length) writePendingFavoriteSyncs(next);
}

async function postPreferencePayload(
  payload: unknown,
  timeoutMs: number,
  keepalive: boolean,
): Promise<boolean> {
  if (typeof fetch !== "function" || !browserOrigin()) return false;
  const controller = new AbortController();
  const timeout = globalThis.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`${trackingAdminBase()}${FAVORITE_PREFERENCE_PATH}`, {
      method: "POST",
      credentials: "include",
      mode: "cors",
      keepalive,
      headers: {
        accept: "application/json",
        // text/plain is CORS-safelisted and lets the private endpoint parse the
        // JSON body without requiring a browser preflight in the common path.
        "content-type": "text/plain;charset=UTF-8",
      },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });
    return response.ok;
  } catch {
    return false;
  } finally {
    globalThis.clearTimeout(timeout);
  }
}

function validCloudRecord(value: unknown): value is FavoriteCloudRecord {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const record = value as Partial<FavoriteCloudRecord>;
  if (record.action !== "save" && record.action !== "remove") return false;
  if (typeof record.updatedAt !== "string") return false;
  if (!record.item || typeof record.item !== "object") return false;
  return (
    typeof record.item.id === "string" &&
    typeof record.item.href === "string" &&
    typeof record.item.title === "string"
  );
}

export async function fetchFavoritePreferenceCloudState(): Promise<FavoriteCloudState> {
  const empty = (status = 0, authRequired = false): FavoriteCloudState => ({
    available: false,
    records: [],
    activeCount: 0,
    tombstoneCount: 0,
    updatedAt: null,
    authRequired,
    status,
  });
  if (typeof fetch !== "function" || !browserOrigin()) return empty();

  const controller = new AbortController();
  const timeout = globalThis.setTimeout(() => controller.abort(), READ_TIMEOUT_MS);
  try {
    const response = await fetch(`${trackingAdminBase()}${FAVORITE_PREFERENCE_PATH}`, {
      method: "GET",
      credentials: "include",
      mode: "cors",
      cache: "no-store",
      headers: { accept: "application/json" },
      signal: controller.signal,
    });
    if (response.status === 401 || response.status === 403) {
      return empty(response.status, true);
    }
    if (!response.ok) return empty(response.status);

    const body = await response.json() as Record<string, unknown>;
    const records = Array.isArray(body.records)
      ? body.records.filter(validCloudRecord)
      : [];
    return {
      available: body.available === true,
      records,
      activeCount: Number.isFinite(Number(body.activeCount))
        ? Math.max(0, Math.trunc(Number(body.activeCount)))
        : records.filter((record) => record.action === "save").length,
      tombstoneCount: Number.isFinite(Number(body.tombstoneCount))
        ? Math.max(0, Math.trunc(Number(body.tombstoneCount)))
        : records.filter((record) => record.action === "remove").length,
      updatedAt: typeof body.updatedAt === "string" ? body.updatedAt : null,
      authRequired: false,
      status: response.status,
    };
  } catch {
    return empty();
  } finally {
    globalThis.clearTimeout(timeout);
  }
}

export async function syncFavoritePreference(
  action: FavoritePreferenceSyncAction,
  item: FavoritePreferenceSyncItem,
): Promise<boolean> {
  const origin = browserOrigin();
  if (!origin) return false;
  const payload = buildFavoritePreferenceSyncPayload(action, item, origin);
  if (!payload) return false;

  // Queue before the network call so a newer local action cannot be erased by
  // an older request that happens to finish later.
  const pending = queuePendingFavoriteSync(action, item);
  const synced = await postPreferencePayload(payload, SYNC_TIMEOUT_MS, true);
  if (synced) clearPendingFavoriteSyncIfCurrent(pending);
  return synced;
}

export async function flushPendingFavoritePreferences(): Promise<number> {
  const pending = readPendingFavoriteSyncs();
  if (!pending.length) return 0;

  let synced = 0;
  for (const entry of pending) {
    const payload = buildFavoritePreferenceSyncPayload(entry.action, entry.item, browserOrigin());
    if (!payload) continue;
    if (await postPreferencePayload(payload, SYNC_TIMEOUT_MS, false)) {
      clearPendingFavoriteSyncIfCurrent(entry);
      synced += 1;
    }
  }
  return synced;
}

export async function bootstrapFavoritePreferenceHistory(
  items: FavoritePreferenceSyncItem[],
): Promise<boolean> {
  if (bootstrapInFlight) return bootstrapInFlight;

  const origin = browserOrigin();
  if (!origin || !Array.isArray(items) || items.length === 0) return false;
  const normalizedItems = items
    .map((item) => buildFavoritePreferenceSyncPayload("save", item, origin)?.item ?? null)
    .filter((item): item is NonNullable<typeof item> => Boolean(item));
  if (!normalizedItems.length) return false;

  // The private API intentionally bounds each bootstrap request. Send the full
  // historical collection in sequential batches while retaining one shared
  // in-flight promise for concurrent page bootstraps.
  const request = (async () => {
    for (
      let index = 0;
      index < normalizedItems.length;
      index += BOOTSTRAP_BATCH_SIZE
    ) {
      const batch = normalizedItems.slice(index, index + BOOTSTRAP_BATCH_SIZE);
      if (
        !(await postPreferencePayload(
          { bootstrap: true, items: batch },
          BOOTSTRAP_TIMEOUT_MS,
          false,
        ))
      ) {
        return false;
      }
    }
    return true;
  })();
  bootstrapInFlight = request;
  try {
    return await request;
  } finally {
    if (bootstrapInFlight === request) bootstrapInFlight = null;
  }
}


export async function submitFavoriteTagSuggestion(input: {
  favoriteId: string;
  href: string;
  title: string;
  tags: string[];
}): Promise<{ submitted: number }> {
  const tags = [...new Set(input.tags.map((tag) => tag.normalize("NFKC").replace(/\\s+/g, " ").trim()).filter(Boolean))].slice(0, 20);
  const href = absolutePublicUrl(input.href, "https://vciq.github.io");
  if (!tags.length || !href || !input.favoriteId || !input.title.trim()) {
    throw new Error("请先添加有效标签，再提交公共标签建议。");
  }
  const response = await fetch(`${trackingAdminBase()}/api/tracking-admin/v1/preferences/tag-suggestion`, {
    method: "POST",
    credentials: "include",
    mode: "cors",
    headers: { accept: "application/json", "content-type": "text/plain;charset=UTF-8" },
    body: JSON.stringify({
      favoriteId: input.favoriteId,
      href,
      title: input.title.slice(0, 240),
      tags,
    }),
    signal: AbortSignal.timeout(8_000),
  });
  if (!response.ok) {
    if (response.status === 401 || response.status === 403) {
      throw new Error("提交公共标签建议需要有效的 VCIQ 管理端登录状态。个人标签仍已保存在本地。");
    }
    throw new Error("公共标签建议提交失败，请稍后重试。个人标签仍已保存在本地。");
  }
  const result = await response.json() as { submitted?: number };
  return { submitted: Math.max(0, Number(result.submitted) || 0) };
}
