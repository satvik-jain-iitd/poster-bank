// qa/simulate.js - how many days until the feed repeats a look? Monte Carlo with the real selector.
// node qa/simulate.js
const fs = require('fs'); const path = require('path');
const { selectKits, eligible } = require('../selector/selector.js');
const root = path.join(__dirname, '..');
const base = JSON.parse(fs.readFileSync(process.env.SIM_BANK || path.join(root, 'dist', 'bank.json')));
const Q = JSON.parse(fs.readFileSync(path.join(root, 'qa', 'stress_quotes.json'))).instagram;
const T = id => Q.find(q => q.id === id);
// quote-length mix measured on the 42 scraped quotes with text (Dec 2026)
const BUCKETS = [
  { name: '1-3 words', p: 0.19, q: ['q01', 'q02', 'q03', 'q04'] },
  { name: '4-8 words', p: 0.36, q: ['q05', 'q06', 'q07', 'q08', 'q09', 'q10', 'q11', 'q12'] },
  { name: '9-12 words', p: 0.12, q: ['q13', 'q14', 'q15'] },
  { name: '13-16 words', p: 0.17, q: ['q16'] },
  { name: '17+ (hero + support)', p: 0.16, q: ['q17', 'q18', 'q19', 'q20', 'q21'] },
];
const MOODS = base.vocab.moods;
let seed = 42; const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
function pickQuote() {
  let r = rnd(), b = BUCKETS[0];
  for (const x of BUCKETS) { if (r < x.p) { b = x; break; } r -= x.p; }
  return Object.assign({ mood: MOODS[Math.floor(rnd() * MOODS.length)] }, T(b.q[Math.floor(rnd() * b.q.length)]));
}
function cloneBank(bank, extra) {   // extra = {kitId: copies}
  const b = JSON.parse(JSON.stringify(bank));
  for (const [id, n] of Object.entries(extra)) for (let i = 2; i <= n + 1; i++) {
    const k = JSON.parse(JSON.stringify(bank.kits[id])); k.id = `${id}v${i}`; k.family = bank.kits[id].family; b.kits[k.id] = k;
  }
  return b;
}
function run(bank, days, noRepeat) {
  bank = JSON.parse(JSON.stringify(bank)); bank.rotation.no_repeat_kit_posts = noRepeat;
  const recent = []; const log = []; let firstRepeat = null, skipped = 0;
  for (let d = 0; d < days; d++) {
    const q = pickQuote();
    const out = selectKits(bank, q, recent.map((r, i) => Object.assign({}, r, { days_ago: i + 1 })), 'instagram', `2027-01-${String(d % 28 + 1).padStart(2, '0')}x${d}`);
    if (!out.candidates.length) { skipped++; continue; }
    const k = bank.kits[out.candidates[0].kit_id];
    const baseId = k.id.split('v')[0];
    if (firstRepeat === null && log.some(l => l.kit === k.id)) firstRepeat = d + 1;
    log.push({ day: d + 1, kit: k.id, base: baseId, bg: k.background, family: k.family, energy: k.energy });
    recent.unshift({ kit_id: k.id, background: k.background, family: k.family, fonts: Object.values(k.fonts).filter(f => f !== 'inter'), energy: k.energy, tone: k.tone });
  }
  return { firstRepeat: firstRepeat || days + 1, log, skipped };
}
function horizon(bank, runs = 100, days = 800) {
  const v = []; for (let i = 0; i < runs; i++) v.push(run(bank, days, 10000).firstRepeat);
  v.sort((a, b) => a - b);
  return { p10: v[Math.floor(runs * 0.1)], median: v[Math.floor(runs / 2)] };
}
// background once ever (owner, 16 Dec 2026): ONCE=1 node qa/simulate.js [posts a day] [used,backgrounds]
// Each post adds its background to the used list. A quote that finds no unused background waits (up to 5 tries
// per slot with other quotes). Counts repeats (must be 0) and the day the first slot stays empty.
if (process.env.ONCE) {
  const perDay = Number(process.argv[2] || 2);
  const start = (process.argv[3] || '').split(',').filter(Boolean);
  const runs = [];
  for (let r = 0; r < 20; r++) {
    seed = 1000 + r;
    const used = new Set(start); const recent = []; let repeats = 0, posts = 0, pictures = 0, day = 0, empty = 0;
    for (day = 1; day <= 400 && !empty; day++) {
      for (let s = 0; s < perDay; s++) {
        let placed = false;
        for (let t = 0; t < Number(process.env.TRIES || 5) && !placed; t++) {
          const q = pickQuote();
          const out = selectKits(base, q, recent.map((x, i) => Object.assign({}, x, { days_ago: Math.floor(i / perDay) })), 'instagram', `d${day}s${s}`, { used_backgrounds: [...used] });
          if (!out.candidates.length) continue;
          const k = base.kits[out.candidates[0].kit_id];
          if (used.has(k.background)) repeats++;
          used.add(k.background); posts++; placed = true;
          if ((base.backgrounds[k.background] || {}).kind === 'image') pictures++;
          recent.unshift({ kit_id: k.id, background: k.background, family: k.family, fonts: Object.values(k.fonts).filter(f => f !== 'inter'), energy: k.energy, tone: k.tone });
        }
        if (!placed) { empty = day; break; }
      }
    }
    runs.push({ empty, posts, repeats, pictures });
  }
  runs.sort((a, b) => a.empty - b.empty);
  const med = runs[Math.floor(runs.length / 2)];
  console.log(`once ever, ${perDay} a day, ${start.length} used at the start: first empty slot day ${med.empty} (median), ${runs[1].empty} (worst 5%), posts ${med.posts}, on pictures ${med.pictures}, repeats in all runs ${runs.reduce((a, x) => a + x.repeats, 0)}`);
  process.exit(0);
}

const ig = Object.values(base.kits).filter(k => (k.platform || 'instagram') === 'instagram');
console.log('Instagram kits now:', ig.length, '| backgrounds:', new Set(ig.map(k => k.background)).size);
// eligible pool per bucket
for (const b of BUCKETS) {
  const pools = b.q.map(id => ig.filter(k => eligible(k, T(id))[0]).length);
  console.log(`  pool for ${b.name.padEnd(22)} ${Math.min(...pools)} to ${Math.max(...pools)} kits`);
}
const h0 = horizon(base);
console.log(`\nToday: first forced repeat of a look after ${h0.median} days (median), ${h0.p10} days in the worst 10% of months`);
// background repetition with the normal 14-post rule over 60 days
const r = run(base, 60, base.rotation.no_repeat_kit_posts);
const gaps = []; const lastBg = {};
r.log.forEach(l => { if (lastBg[l.bg] !== undefined) gaps.push(l.day - lastBg[l.bg]); lastBg[l.bg] = l.day; });
gaps.sort((a, b) => a - b);
console.log(`Same background seen again after: min ${gaps[0]} days, median ${gaps[Math.floor(gaps.length / 2)]} days (60-day run)`);
// scaling: same mix, more kits
for (const f of [1.5, 2, 2.5, 3]) {
  const extra = {}; ig.forEach((k, i) => { const n = Math.floor(f - 1) + ((f % 1) && i % 2 === 0 ? 1 : 0); if (n) extra[k.id] = n; });
  const b = cloneBank(base, extra); const n = Object.values(b.kits).filter(k => (k.platform || 'instagram') === 'instagram').length;
  const h = horizon(b, 200);
  console.log(`Same mix x${f}: ${n} kits -> median ${h.median} days, worst 10% ${h.p10} days`);
}

// balanced growth: add kits where the quote mix needs them, not evenly
if (process.env.SCEN) {
  const S1 = { C01: 1, C02: 1, C03: 1, C04: 1, C07: 1, C09: 1, M05: 1, C05: 3, C10: 3, C08: 1 };
  const loud = ['B01', 'B02', 'B03', 'B04', 'B05', 'B07', 'B08', 'D01', 'D02', 'D03', 'D04', 'D05', 'M01', 'M02', 'M03', 'M04'];
  const S2 = Object.assign({}, S1);
  for (const k of ['C01', 'C02', 'C03', 'C04', 'C07', 'C09', 'M05']) S2[k] = 2;
  S2.C05 = 5; S2.C10 = 5; S2.C08 = 2;
  for (const k of loud) S2[k] = 1;
  const S3 = Object.assign({}, S2); for (const k of ['C01', 'C02', 'C03', 'C04', 'C07', 'C09', 'M05']) S3[k] = 3; S3.C05 = 6; S3.C10 = 6;
  for (const [name, extra] of [['balanced A', S1], ['balanced B', S2], ['balanced C', S3]]) {
    const b = cloneBank(base, extra); const n = Object.values(b.kits).filter(k => (k.platform || 'instagram') === 'instagram').length;
    const h = horizon(b, 300);
    const igk = Object.values(b.kits).filter(k => (k.platform || 'instagram') === 'instagram');
    const pools = BUCKETS.map(x => Math.min(...x.q.map(id => igk.filter(k => eligible(k, T(id))[0]).length)));
    console.log(`${name}: ${n} kits (smallest pool per bucket ${pools.join(' / ')}) -> median ${h.median} days, worst 10% ${h.p10} days`);
  }
}

