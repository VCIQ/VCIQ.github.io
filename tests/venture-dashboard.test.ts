import assert from "node:assert/strict";
import test from "node:test";
import { dashboardData, dashboardNames } from "../lib/venture-dashboard";
import type { Entry, Step } from "../lib/venture-pipeline";

const now = Date.parse("2026-12-30T16:01:58Z"); // 00:01 Beijing, December 31.
const week = 7 * 86_400_000;
const entry = (name: string, next = "", step: Step = "跟进中", updated = now): Entry =>
  ({ name, next, step, updated, notes: "", contact: "" });
const fresh = new Set(["当日", "搁置", "复核", "暂停", "已完成", "清单外"]);
const blocked = new Set(["复核", "停止", "已完成", "清单外"]);

test("dashboard uses the exact Beijing calendar window and never counts expired appointments twice", () => {
  const all = [entry("昨天", "2026-12-30T23:57"), entry("刚过期", "2026-12-31T00:00"),
    entry("当日", "2026-12-31T00:01"), entry("明天", "2027-01-01T11:30"),
    entry("最后一天", "2027-01-06T23:59"), entry("下周", "2027-01-07T00:00")];
  const { groups, dates } = dashboardData(all, now, fresh, blocked);
  assert.equal(dates.length, 7);
  assert.deepEqual(dates[0], { id: "2026-12-31", weekday: "四" });
  assert.deepEqual(dates[6], { id: "2027-01-06", weekday: "三" });
  assert.deepEqual(groups.get("overdue"), new Set(["昨天", "刚过期"]));
  assert.deepEqual(groups.get("week"), new Set(["当日", "明天", "最后一天"]));
  assert.deepEqual(groups.get(dates[0].id), new Set(["当日"]));
  assert.deepEqual(groups.get("fresh"), new Set(["当日"]));
  assert.equal(groups.get("active")!.size, 6);
  assert.equal(dates.reduce((n, d) => n + groups.get(d.id)!.size, 0), groups.get("week")!.size);
});

test("dashboard keeps risks separate, suppresses paused and closed leads, and clears back to the entire list", () => {
  const all = [entry("复核", "2026-12-31T14:00"), entry("暂停", "2026-12-01T13:00", "暂缓"),
    entry("已完成", "", "已完成"), entry("停止", "", "不再跟进")];
  const names = (id: string) => dashboardNames(all, now, fresh, blocked, id);
  assert.deepEqual(names(""), new Set(all.map(e => e.name)));
  assert.deepEqual(names("blocked"), new Set(["复核"]));
  for (const id of ["active", "fresh", "overdue", "stalled", "week", "unknown"]) assert.equal(names(id).size, 0);
  assert.equal(dashboardNames([], now, fresh, blocked, "fresh").size, 0);
});

test("stalled is a seven-day subset of unscheduled even when a recent announcement also matches", () => {
  const all = [entry("搁置", "", "已联系", now - week), entry("新加入", "", "待联系", now - week + 1),
    entry("已排", "2027-02-01T10:00", "尽调中", now - week * 2)];
  const { groups } = dashboardData(all, now, fresh, blocked);
  assert.deepEqual(groups.get("unscheduled"), new Set(["搁置", "新加入"]));
  assert.deepEqual(groups.get("stalled"), new Set(["搁置"]));
  assert.deepEqual(groups.get("fresh"), new Set(["搁置"]));
  assert.equal(groups.get("week")!.size, 0);
});
