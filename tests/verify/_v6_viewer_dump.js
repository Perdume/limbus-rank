// V6 산출물 일관성: 실제 탐색기 화면을 헤드리스 Chromium 으로 열어 사람이 누르는 순서대로 탭·순위 기준을 바꾸고,
// 화면에 그려진 순위·티어·점수·표 열을 JSON 으로 남긴다 (2026-12-18 검증, test_v6_viewer_browser.py 가 부른다).
//   node _v6_viewer_dump.js <탐색기 주소> <출력 json> [desktop|phone]
// Node 의 playwright 가 있어야 한다 (없으면 test 쪽이 건너뜀).
const { chromium } = require("playwright");

(async () => {
  const [url, out, kind = "desktop"] = process.argv.slice(2);
  const fs = require("fs");
  const browser = await chromium.launch(process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {});
  const page = await browser.newPage(kind === "phone"
    ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, isMobile: true, hasTouch: true }
    : { viewport: { width: 1400, height: 900 }, deviceScaleFactor: 1 });
  const errors = [];
  page.on("pageerror", e => errors.push("pageerror: " + String(e)));
  page.on("console", m => { if (m.type() === "error") errors.push("console: " + m.text()); });
  page.on("requestfailed", r => errors.push("requestfailed: " + r.url()));
  await page.goto(url);
  await page.waitForFunction(() => typeof S !== "undefined" && S.data && S.ranked && S.ranked.length > 0, null, { timeout: 60000 });
  const res = { kind, errors, meta: await page.textContent("#meta"), id: {}, ego: {}, deck: {}, gift: {}, craft: {} };

  // 지금 화면: 표(넓은 화면) 또는 목록(폰)에서 행 순서, 화면의 순위·티어·점수 글자, 표 열 키. S.ranked 는 탐색기 계산값.
  const snap = () => page.evaluate(() => {
    const vis = id => !document.getElementById(id).hidden;
    const o = { mode: S.mode, preset: document.getElementById("preset").value, adv: document.getElementById("preset-adv").value,
      count: document.getElementById("count").textContent,
      ranked: S.ranked.map(r => [r.id, r.grank, r.tier, r.score]), rows: [], cols: [], table: vis("tablebox"), list: vis("list") };
    if (o.table) {
      o.cols = [...document.querySelectorAll("#thead th")].map(th => th.dataset.k);
      o.rows = [...document.querySelectorAll("#tbody tr.main")].map(tr => [+tr.dataset.id, ...[...tr.children].map(td => td.textContent.trim())]);
    } else if (o.list) {
      o.rows = [...document.querySelectorAll("#list button[data-id]")].map(b => [+b.dataset.id, b.querySelector(".rk").childNodes[0].textContent.trim(),
        b.querySelector(".rk .tb").textContent.trim(), b.querySelector(".sc").textContent.trim()]);
    }
    return o;
  });
  const tierBoard = () => page.evaluate(() => Object.fromEntries([...document.querySelectorAll("#tiers .trow")].map(tr =>
    [tr.querySelector(".tl").textContent.trim(), [...tr.querySelectorAll("button[data-id]")].map(b => +b.dataset.id)])));

  const has = async sel => (await page.$(sel)) !== null;
  res.tabs = [];
  for (const t of ["id", "ego", "deck", "gift", "craft"]) if (await has("#tab-" + t)) res.tabs.push(t);
  for (const tab of ["id", "ego"]) {
    await page.click("#tab-" + tab);
    // 순위 기준 칸(두 기준)을 먼저, 그다음 고급 설정의 세부 기준 전부
    const main = await page.$$eval("#preset option:not([disabled])", os => os.map(o => o.value));
    const adv = await page.$$eval("#preset-adv option:not([disabled])", os => os.map(o => o.value));
    res[tab].main = main; res[tab].adv = adv; res[tab].by = {}; res[tab].main_by = {};
    for (const p of main) {
      await page.selectOption("#preset", p);
      res[tab].main_by[p] = await snap();
      // 인격 '순위 이유': 기준별 몫 [기준, 몫, [다시 나눈 몫]]
      if (tab === "id") res.id.main_by[p].why = await page.evaluate(() => S.ranked.filter(r => r.title && !r.pending)
        .map(r => [r.id, whyParts(r).map(x => [x.k, x.con, (x.kids || []).map(c => [c.k, c.con])])]));
      if (kind === "desktop") {   // 티어표 보기도 같은 티어인지
        await page.click("#v-tier");
        res[tab].main_by[p].board = await tierBoard();
        await page.click("#v-list");
      }
    }
    if (!(await page.evaluate(() => document.getElementById("adv").open))) await page.click("#adv > summary");   // 고급 설정 펼치기
    for (const p of adv) {
      await page.selectOption("#preset-adv", p);
      res[tab].by[p] = await snap();
      // '순위 이유' 자세히의 설명 줄 (무엇을 어떻게 더했는지)
      res[tab].by[p].why_note = await page.evaluate(() => { const d = document.createElement("div"); d.innerHTML = whyHtml(S.ranked[0]);
        return [...d.querySelectorAll("p.note")].map(x => x.textContent).find(t => t.includes("몫의 합")) || ""; });
    }
    await page.click("#adv > summary");   // 접어 두기
    await page.selectOption("#preset", main[0]);
    // 인격 '혼자 기준' 단추가 있는 판(PR #66 뒤): 눌러서 metrics_solo.json 으로 다시 매긴 순위도 남기고 되돌린다
    if (tab === "id" && await has("#t-solo")) {
      await page.click("#t-solo");
      await page.waitForFunction(() => S.team === "solo" && S.idSets && S.idSets.solo, null, { timeout: 60000 });
      res.id.solo_by = {};
      for (const p of main) { await page.selectOption("#preset", p); res.id.solo_by[p] = await snap(); }
      await page.click("#t-usable");
      await page.selectOption("#preset", main[0]);
    }
  }

  await page.click("#tab-deck");
  for (const s of ["overall", "mirror"]) {
    await page.click("#ds-" + s);
    res.deck[s] = await page.evaluate(() => [...document.querySelectorAll("#decks article.deck")].map(a => ({
      h3: a.querySelector("h3").childNodes.length ? a.querySelector("h3").textContent.trim() : "",
      tier: a.querySelector("h3 .tb").textContent.trim(),
      score: a.querySelector(".dscore b").textContent.trim(),
      team: [...a.querySelectorAll(".team:not(.bench) button[data-id]")].map(b => +b.dataset.id),
      bench: [...a.querySelectorAll(".team.bench button[data-id]")].map(b => +b.dataset.id),
    })));
  }

  if (res.tabs.includes("gift")) {
  await page.click("#tab-gift");
  res.gift = await page.evaluate(() => ({ n: document.querySelectorAll("#gifts > *").length, text: document.getElementById("gifts").textContent.length,
    data: (S.gifts?.gifts || []).length }));
  }

  await page.click("#tab-craft");
  for (const v of await page.evaluate(() => CRAFT_VIEWS)) {
    await page.click("#c-" + v);
    res.craft[v] = await page.evaluate(() => document.getElementById("craft").textContent.length);
  }

  fs.writeFileSync(out, JSON.stringify(res));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
