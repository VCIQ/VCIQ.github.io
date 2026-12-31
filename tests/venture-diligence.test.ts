import test from "node:test";
import assert from "node:assert/strict";
import { diligenceBrief } from "../lib/venture-diligence";
import { ventureActivity } from "../lib/venture-activity";
import { investorContacts } from "../lib/venture-contacts";
import { ventureDirectory } from "../lib/venture-directory";
import { emptyPool, venturePool } from "../lib/venture-pool";
import { priorityList } from "../lib/venture-priority";

const data = ventureDirectory();
const { profiles } = ventureActivity(data, [], new Map(), "");
const contacts = investorContacts(profiles, data.contactSources);
const now = Date.parse("2026-12-30T10:00:00+08:00");
const { rows } = venturePool(profiles, contacts, now, emptyPool(), new Set());
const { items } = priorityList(rows, [], now);
const item = (name: string) => items.find(row => row.name === name)!;

test("diligence pack uses the selected firm's published deal as a comparison lens, not a personal attribution", () => {
  const result = diligenceBrief(item("凯泰资本"), contacts.find(p => p.firm === "凯泰资本" && p.name === "沈好雨"));
  assert.equal(result.questions.length, 8);
  assert.match(result.caseLine, /机构公开投资案例/u);
  assert.match(result.caseLine, /不证明当前联系人亲自经办/u);
  assert.ok(result.questions.some(q => q.id === "incrementality"));
  assert.ok(result.questions.some(q => q.id === "economics"));
  assert.ok(result.questions[0].question.includes(item("凯泰资本").row.best!.title));
});

test("growth-stage samples prioritize revenue quality and retention without claiming the institution only invests at that stage", () => {
  const source = item("凯泰资本");
  const growth = { ...source, row: { ...source.row, best: source.row.best ? { ...source.row.best, round: "B轮" } : undefined } };
  const result = diligenceBrief(growth);
  assert.match(result.stageLine, /不能据此推断该机构本轮只投成长阶段/u);
  assert.equal(result.questions[1].id, "economics");
  assert.equal(result.questions[2].id, "unit-economics");
});

test("all answer frames request evidence and do not invent company metrics", () => {
  for (const row of items.slice(0, 12)) {
    const result = diligenceBrief(row);
    for (const q of result.questions) {
      assert.ok(q.answerFrame.length > 20);
      assert.ok(q.evidence.length >= 2);
      assert.doesNotMatch(q.answerFrame, /提升\s*\d+%|收入\s*\d+万|客户\s*\d+家/u);
    }
    assert.match(result.caution, /尚未验证/u);
  }
});
