// Read-only acceptance against the public deployment, never against a mocked DOM.
// Isolated ephemeral Chrome profile; no authenticated user or preference data.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

const origin = "https://vciq.github.io";
const microsoft = "professional-media-computerworld-6a1f5c3a804c7a85";
const hbr = "rss-261e248fd9f6238716ecf8ea";
const nvidia = "professional-media-wired-4466085ff41904d3";
const profile = await mkdtemp(join(tmpdir(), "vciq-public-business-"));
const child = spawn(process.env.CHROME_BIN || "google-chrome", [
  "--headless", "--no-sandbox", "--disable-dev-shm-usage", "--no-first-run",
  "--disable-background-networking", "--remote-debugging-address=127.0.0.1",
  "--remote-debugging-port=0", "--user-data-dir=" + profile, "about:blank"
], { stdio: "ignore" });
let socket;
let childError;
child.on("error", error => { childError = error; });
async function until(fn, description, timeout = 60000) {
  const deadline = Date.now() + timeout;
  let last;
  while (Date.now() < deadline) {
    if (childError) throw childError;
    try { last = await fn(); if (last) return last; } catch (error) { last = String(error); }
    await sleep(500);
  }
  throw new Error(description + " timed out; last=" + JSON.stringify(last));
}
try {
  const port = await until(async () => {
    const value = await readFile(join(profile, "DevToolsActivePort"), "utf8");
    const n = Number(value.split("\n")[0]);
    return Number.isInteger(n) && n > 0 ? n : null;
  }, "Chrome debugging port", 15000);
  const target = await until(async () => {
    const result = await fetch("http://127.0.0.1:" + port + "/json/list", {signal: AbortSignal.timeout(4000)});
    return (await result.json()).find(x => x.type === "page");
  }, "Chrome page target", 15000);
  socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, {once:true});
    socket.addEventListener("error", reject, {once:true});
    setTimeout(() => reject(new Error("CDP open timeout")), 10000).unref();
  });
  let seq = 0;
  const pending = new Map();
  socket.addEventListener("message", event => {
    const msg = JSON.parse(String(event.data));
    if (!pending.has(msg.id)) return;
    const {resolve, reject, timer} = pending.get(msg.id);
    pending.delete(msg.id);
    clearTimeout(timer);
    if (msg.error) reject(new Error(JSON.stringify(msg.error)));
    else resolve(msg.result);
  });
  function call(method, params = {}) {
    return new Promise((resolve, reject) => {
      const id = ++seq;
      const timer = setTimeout(() => { pending.delete(id); reject(new Error("CDP timeout: " + method)); }, 15000);
      pending.set(id, {resolve,reject,timer});
      socket.send(JSON.stringify({id,method,params}));
    });
  }
  async function evaluate(expression) {
    const result = await call("Runtime.evaluate", {expression, returnByValue:true, awaitPromise:true});
    if (result.exceptionDetails) throw new Error("DOM evaluation failed");
    return result.result.value;
  }
  await call("Page.enable");
  await call("Network.enable");
  await call("Network.setCacheDisabled", {cacheDisabled:true});
  async function navigate(channel) {
    const targetUrl = origin + "/?channel=" + channel;
    const result = await call("Page.navigate", {url:targetUrl});
    assert.equal(result.errorText, undefined);
    await until(() => evaluate("location.href === " + JSON.stringify(targetUrl) + " && document.readyState === 'complete'"), channel + " document");
  }
  const snapshot = () => evaluate("(" + function() {
    const visible = el => !!(el.getClientRects().length && getComputedStyle(el).visibility !== "hidden");
    return {
      href: location.href,
      status: Array.from(document.querySelectorAll('[role="status"]')).filter(visible).map(x => x.innerText),
      cards: Array.from(document.querySelectorAll("article[data-id]")).filter(visible).map(x => ({
        id:x.getAttribute("data-id"), title:x.querySelector("h2")?.innerText || "",
        href:x.querySelector("h2 a")?.href || "", text:x.innerText
      })),
      loading:document.body.innerText.includes("正在读取最新收录列表"),
      readError:document.body.innerText.includes("最新列表暂时读取失败"),
      more:Array.from(document.querySelectorAll("button")).some(x => visible(x) && x.innerText.includes("继续加载下一批情报"))
    };
  }.toString() + ")()");
  async function fullList(channel) {
    await navigate(channel);
    const ready = await until(async () => {
      const view = await snapshot();
      const marker = channel === "business" ? "商业 RSS · 已加载" : "微信自动筛选";
      return !view.loading && !view.readError && view.cards.length && view.status.some(x => x.includes(marker)) ? view : null;
    }, channel + " hydrated channel");
    let view = ready;
    for (let i = 0; view.more && i < 10; i++) {
      const previous = view.cards.length;
      await evaluate("Array.from(document.querySelectorAll('button')).find(x => x.innerText.includes('继续加载下一批情报'))?.click()");
      view = await until(async () => {
        const next = await snapshot();
        return next.cards.length > previous ? next : null;
      }, channel + " expand all cards", 15000);
    }
    assert.equal(view.more, false, "not all cards inspected");
    assert.equal(new Set(view.cards.map(x => x.id)).size, view.cards.length, "duplicate rendered ID");
    return view;
  }
  const business = await fullList("business");
  const ms = business.cards.find(x => x.id === microsoft);
  assert.ok(ms, "Microsoft archive article is not rendered in the live Business channel");
  assert.match(ms.text, /计费模式分析（计划）/u);
  assert.equal(ms.href, "https://www.computerworld.com/article/4259212/ai-agents-are-breaking-the-software-pricing-model-microsoft-is-adjusting-its-meter-2.html");
  assert.ok(business.cards.some(x => x.id === hbr), "baseline commercial RSS article missing");
  assert.ok(business.status.some(x => /正式档案经营分析 · 1 篇/u.test(x)), "expected currently deployed #859 archive count");
  assert.ok(!business.cards.some(x => x.id === nvidia), "unmerged NVIDIA candidate appeared");
  const rss = await fullList("rss");
  assert.ok(rss.cards.some(x => x.id === hbr), "baseline RSS article missing in RSS");
  assert.ok(!rss.cards.some(x => x.id === microsoft || x.id === nvidia), "archive candidates leaked into RSS");
  console.log(JSON.stringify({ observedAt:new Date().toISOString(), browser:"isolated headless Chrome", businessCount:business.cards.length, businessIds:business.cards.map(x => x.id), businessStatus:business.status, microsoftVisible:true, microsoftLink:ms.href, rssCount:rss.cards.length, archiveLeakedIntoRss:false, nvidiaNotYetDeployed:true, passed:true }));
} finally {
  if (socket) socket.close();
  child.kill();
  await sleep(1000);
  await rm(profile, {recursive:true,force:true,maxRetries:3}).catch(()=>{});
}
