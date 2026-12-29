import assert from "node:assert/strict";
import test from "node:test";
import { ventureDirectory } from "../lib/venture-directory";
import { ventureActivity } from "../lib/venture-activity";
import { investorContacts, findContacts } from "../lib/venture-contacts";

const data = ventureDirectory();
const profiles = ventureActivity(data, [], new Map(), "").profiles;
const contacts = investorContacts(profiles, data.contactSources);

test("professionals have source links, exact institution matches and one card per firm and name", () => {
  const identities = new Set();
  for (const row of data.contactSources) {
    assert.ok(contacts.some(c => c.firm === row.firm && c.name === row.name && c.url === row.url));
    assert.match(row.url, /^https:\/\//u);
    const key = JSON.stringify([row.firm, row.name]);
    assert.ok(!identities.has(key), key);
    identities.add(key);
  }
  assert.ok(findContacts(contacts, "", "director").length);
  assert.ok(findContacts(contacts, "启明创投 人工智能", "partner").some(c => c.name === "周志峰"));
  assert.equal(findContacts(contacts, "启明创投 周志峰").length, 1);
});

test("a byline does not imply a partner or personal mandate and cannot attach across firms", () => {
  const bylines = findContacts(contacts, "", "author");
  assert.ok(bylines.length);
  assert.ok(bylines.every(p => !p.sectors.length));
  const person = contacts.find(c => c.name === "Sonya Huang")!;
  assert.ok(person.mentions.some(m => m.project === "TypeSafe AI"));
  assert.deepEqual(person.sectors, []);
  assert.ok(!findContacts(contacts, "Sonya Huang", "focus").length);
  const source = data.contactSources[0];
  assert.deepEqual(investorContacts(profiles, [{ ...source, firm: "未知机构" },
    { ...source, url: "javascript:void(0)" }]), investorContacts(profiles));
});
