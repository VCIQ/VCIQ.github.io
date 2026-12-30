import assert from "node:assert/strict";
import test from "node:test";
import { ventureActivity } from "../lib/venture-activity";
import { investorContacts } from "../lib/venture-contacts";
import { ventureDirectory } from "../lib/venture-directory";
import { materialPlan } from "../lib/venture-materials";
import { steps, type Entry, type Step } from "../lib/venture-pipeline";
import { emptyPool, venturePool, type PoolRow } from "../lib/venture-pool";
import { priorityList } from "../lib/venture-priority";

const now = Date.parse("2026-12-30T10:00:00+08:00");
const data = ventureDirectory();
const { profiles } = ventureActivity(data, [], new Map(), "");
const contacts = investorContacts(profiles, data.contactSources);
const pool = (rivals: string[]) => venturePool(profiles, contacts, now, { ...emptyPool(), rivals }, new Set());
const { rows, byFirm } = pool([]);
const kaitai = byFirm.get("凯泰资本")!;
const entry = (row: PoolRow, step: Step = "尽调中", contact = "已核实的接收人"): Entry =>
  ({ name: row.firm.name, step, contact, next: "", notes: "内部跟进备注", updated: now });

test("an official pitch route supports a redacted first approach, not full disclosure", () => {
  const consult = byFirm.get("华控基金")!;
  assert.equal(materialPlan(kaitai, undefined, [], true).version, "脱敏版");
  assert.equal(materialPlan(consult, undefined, [], true).version, "公开版");
  assert.equal(materialPlan(consult, entry(consult, "已联系"), [], true).version, "公开版");
  assert.equal(materialPlan(consult, entry(consult, "已约谈"), [], true).version, "脱敏版");
  assert.equal(materialPlan(consult, entry(consult, "已约谈", " "), [], false).version, "公开版");
  const directionOnly = { ...kaitai, best: undefined, relevant: [] };
  assert.equal(materialPlan(directionOnly, entry(directionOnly), [], true).version, "公开版");
});

test("only an explicitly reviewed current diligence record with a named recipient can use full BP", () => {
  for (const step of steps) {
    const row = entry(kaitai, step);
    const plan = materialPlan(kaitai, row, [], true);
    assert.equal(plan.canApprove, step === "尽调中");
    assert.equal(plan.version === "完整版", step === "尽调中");
    assert.ok(!JSON.stringify(plan).includes(row.notes));
    assert.ok(!JSON.stringify(plan).includes(row.contact));
    if (["已完成", "暂缓", "不再跟进"].includes(step)) assert.equal(plan.version, "暂缓发送");
  }
  for (const contact of ["", "  "]) assert.equal(materialPlan(kaitai, entry(kaitai, "尽调中", contact), [], true).canApprove, false);
  const pending = materialPlan(kaitai, entry(kaitai), [], false);
  assert.ok(pending.canApprove && pending.version === "脱敏版");
  assert.equal(materialPlan(undefined, entry(kaitai), [], true).version, "暂缓发送");
  assert.equal(materialPlan({ ...kaitai, level: "C" }, entry(kaitai), [], true).version, "暂缓发送");
  assert.equal(materialPlan(kaitai, entry(byFirm.get("华控基金")!), [], true).version, "暂缓发送");
});

test("explicit rivals supersede earlier confirmation, including aliases and stale rows", () => {
  const rivals = ["Ｍoras"];
  const next = pool(rivals);
  for (const name of ["凯泰资本", "华控基金", "云时资本"]) {
    const row = next.byFirm.get(name)!;
    assert.ok(row.paused);
    for (const current of [row, byFirm.get(name)!]) {
      const plan = materialPlan(current, entry(current), rivals, true);
      assert.equal(plan.version, "暂缓发送");
      assert.equal(plan.canApprove, false);
    }
  }
});

test("career history, similar business and indirect exposure cap materials even during diligence", () => {
  const rivals = ["Fancy Tech"];
  const priority = priorityList(rows, [], now, { rivals });
  assert.ok(priority.items.some(p => p.resumeHit));
  assert.ok(priority.items.some(p => p.name === "CMC资本" && p.review));
  for (const { row, review } of priority.items) {
    const plan = materialPlan(row, entry(row), rivals, true);
    if (review) assert.ok(plan.review && plan.version === "公开版" && !plan.canApprove);
  }
  const linked = { ...kaitai, exposure: ["LeapMind Growth"] };
  assert.equal(materialPlan(linked, entry(linked), [], true).version, "公开版");
  const related = { ...kaitai, team: [{ ...kaitai.team[0], project: {
    name: "GrowthGPT", evidence: "portfolio" as const, relation: "团队列名", url: kaitai.team[0].url,
  } }] };
  assert.equal(materialPlan(related, entry(related), [], true).version, "公开版");
});

test("unresolved rivals require review without overriding a stricter hold", () => {
  const rivals = ["尚未匹配的项目名"];
  const { pending } = pool(rivals);
  const plan = materialPlan(kaitai, entry(kaitai), rivals, true, pending);
  assert.ok(plan.review && plan.version === "公开版" && !plan.canApprove);
  assert.equal(materialPlan(kaitai, entry(kaitai, "暂缓"), rivals, true, pending).version, "暂缓发送");
  assert.equal(materialPlan(kaitai, entry(kaitai), [...rivals, "Moras"], true, pending).version, "暂缓发送");
  assert.ok(!materialPlan(byFirm.get("华控基金"), undefined, [], false).review);
});
