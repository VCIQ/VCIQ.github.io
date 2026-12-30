import assert from "node:assert/strict";
import test from "node:test";
import { ventureDirectory } from "../lib/venture-directory";
import { ventureActivity } from "../lib/venture-activity";
import { investorContacts, findContacts } from "../lib/venture-contacts";
import { acceptsPitch, outreachFor, publicRoutes } from "../lib/venture-outreach";
import { matchProject } from "../lib/venture-project";
import type { VentureDisclosure } from "../lib/venture-disclosures";

const data = ventureDirectory();
const { profiles } = ventureActivity(data, [], new Map(), "");
const contacts = investorContacts(profiles, data.contactSources);
const now = Date.parse("2026-12-30T00:00:00+08:00");
const invest = {
  kind: "investment", institutionId: "示例", title: "项目", role: "跟投", publisher: "官网",
  round: "天使轮", sector: "AI 对话广告", date: "2026-03-28", url: "https://example.org/deal",
} as const;
const closed = { kind: "fund", stage: "终关", institutionId: "示例", title: "基金",
  date: "2026-12-10", publisher: "官网", url: "https://example.org/close" } as const;
const firm = (name: string, disclosures: VentureDisclosure[]) => ({ ...profiles[0], name, disclosures });
const goal = { brief: "AI 对话广告，天使轮", round: "", track: "" };

test("a strong joint case beats unrelated signals; completed fundraising and leadership break ties", () => {
  const a = firm("甲", [invest, closed, { ...closed, date: "2026-12-28", title: "第二期" }]);
  const b = firm("乙", [invest, { ...closed, stage: "首关" }, { ...closed, date: "2026-01-01" },
    { ...closed, date: "2026-12-31" }, { ...closed, date: "2026-10-32" }]);
  const c = firm("丙", [{ ...invest, role: "联合领投" }, closed]);
  const d = firm("丁", [{ ...invest, round: "天使+轮", role: "领投", date: "2026-12-15" }, closed]);
  const e = firm("戊", [{ ...invest, sector: "AI 机器人", role: "领投" }, closed]);
  const result = matchProject([d, b, c, a, e], goal, now);
  assert.deepEqual(result.rows.map(row => row.firm.name), ["丙", "甲", "乙", "丁", "戊"]);
  assert.deepEqual(result.precise.map(row => row.signals.length), [2, 1, 0]);
  assert.equal(result.precise[1].close?.title, "第二期");
  assert.equal(result.precise[2].close, undefined);
});

test("a new unrelated lead cannot boost a candidate's older matching round", () => {
  const example = firm("甲", [invest, { ...invest, title: "另一个", date: "2026-12-22", role: "领投", sector: "AI 大模型" },
    { ...invest, title: "其他轮", date: "2026-12-23", role: "领投", round: "天使+轮" },
    { ...invest, title: "线索", date: "2026-12-01", role: "领投", automatic: true }]);
  const result = matchProject([example], goal, now);
  for (const list of [result.rows, result.detail, result.precise, result.exact]) {
    assert.deepEqual(list[0].signals, []);
    assert.equal(list[0].evidence.projects, 1);
  }
  assert.equal(result.precise[0].cases.length, 1);
});

test("official routes have an exact firm, a public source and accurate contact purpose", () => {
  assert.equal(new Set(publicRoutes.map(r => r.firm)).size, publicRoutes.length);
  for (const r of publicRoutes) {
    assert.ok(profiles.some(p => p.name === r.firm), r.firm);
    assert.equal(new URL(r.url).protocol, "https:");
    if (r.email) assert.match(r.email, /^[\w.+-]+@[\w.-]+\.[a-z]+$/iu);
  }
  assert.equal(outreachFor("CMC资本")?.email, "contactus@cmccap.com");
  assert.ok(acceptsPitch("联想创投") && !outreachFor("联想创投")?.email);
  assert.ok(acceptsPitch("金沙江联合资本"));
  for (const name of ["金沙江创投", "华控基金", "Cloud9 Capital", "Y Combinator", "未知机构"])
    assert.equal(acceptsPitch(name), false);
});

test("named project links remain separate from general coverage and public professional email", () => {
  const byProject = findContacts(contacts, "", "case");
  for (const p of byProject) {
    assert.ok(p.profile.disclosures.some(d => d.kind === "investment" && !d.automatic && d.title === p.project?.name));
    assert.match(p.project!.url, /^https:\/\//u);
  }
  assert.equal(findContacts(contacts, "Gravity", "case").length, 3);
  assert.equal(findContacts(contacts, "Bluefish", "case")[0].name, "Ann Bordetsky");
  assert.equal(findContacts(contacts, "CMC资本", "case").length, 0);
  assert.ok(findContacts(contacts, "CMC资本 人工智能", "focus").some(p => p.name === "王鹤宇" && p.focusSource));
  const mail = findContacts(contacts, "金沙江创投", "email");
  assert.equal(mail.length, 9);
  assert.ok(mail.every(c => c.workEmail?.endsWith("@gsrventures.com") && c.url.startsWith("https://gsrventureschina.com/")));
  assert.deepEqual(findContacts(contacts, "金沙江联合资本", "email"), []);
});
