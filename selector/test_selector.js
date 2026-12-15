// node selector/test_selector.js - proves the n8n code matches the QA gate's rules
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { selectKits, eligible } = require('./selector.js');
const { checkCopy } = require('./copy_check.js');
const root = path.join(__dirname, '..');
const bank = JSON.parse(fs.readFileSync(path.join(root, 'dist', 'bank.json')));
const quotes = JSON.parse(fs.readFileSync(path.join(root, 'qa', 'stress_quotes.json')));
const fixture = JSON.parse(fs.readFileSync(path.join(__dirname, 'eligibility_fixture.json')));
let n = 0;
const byId = {}; for (const q of quotes.instagram.concat(quotes.linkedin)) byId[q.id] = q;
// 1 eligibility in JS == eligibility in Python, for every kit and test quote
for (const row of fixture) {
  const kit = bank.kits[row.kit]; if (!kit) continue;
  const [ok] = eligible(kit, byId[row.quote]);
  assert.strictEqual(ok, row.eligible, `eligibility differs for ${row.kit} x ${row.quote}`); n++;
}
// 2 the selector only offers eligible kits, never the last 14, and rotates families
const q = byId.q09;
const recent = [{ kit_id: 'B01', family: 'B', fonts: ['anton'], energy: 'loud', tone: 'dark', days_ago: 1 }];
const out = selectKits(bank, Object.assign({ mood: 'defiant' }, q), recent, 'instagram', '2026-12-10');
assert.ok(out.candidates.length >= 2, 'expected candidates');
for (const c of out.candidates) {
  assert.ok(eligible(bank.kits[c.kit_id], q)[0], `offered an ineligible kit ${c.kit_id}`);
  assert.notStrictEqual(c.kit_id, 'B01', 'offered the kit used yesterday');
}
assert.ok(out.candidates.filter(c => !c.why.includes('safe kit')).every(c => bank.kits[c.kit_id].family !== 'B'), 'same family as yesterday');
n += 3;
// 3 same inputs, same answer (stable per day)
assert.deepStrictEqual(selectKits(bank, q, recent, 'instagram', '2026-12-10'), selectKits(bank, q, recent, 'instagram', '2026-12-10')); n++;
// 4 a quote no kit can take is reported, not forced
const huge = { hero: 'word '.repeat(40).trim(), emphasis_candidates: ['word'], themes: [] };
const none = selectKits(bank, huge, [], 'instagram', '2026-12-10');
assert.strictEqual(none.eligible, 0); assert.ok(none.note); n++;
// 5 copy_check: changed words are refused and replaced by a safe split of the original
const vocab = bank.vocab;
const bad = checkCopy('Discipline is a form of self-respect.', '', { hero: 'Discipline is self-respect.', emphasis_candidates: ['self-respect.'], themes: ['discipline'], mood: 'calm' }, vocab);
assert.strictEqual(bad.hero, 'Discipline is a form of self-respect.'); assert.ok(bad.notes.length); n++;
const good = checkCopy('Choosing what matters over what is easy. The quiet repetition of small actions that eventually creates extraordinary results.', '',
  { hero: 'Choosing what matters over what is easy.', support: 'The quiet repetition of small actions that eventually creates extraordinary results.', emphasis_candidates: ['quiet repetition', 'what is easy.'], themes: ['repetition', 'made_up'], mood: 'calm' }, vocab);
assert.deepStrictEqual(good.emphasis_candidates, ['quiet repetition', 'what is easy.'], 'emphasis must be inside the copy');
const outside = checkCopy('Small steps every day.', '', { hero: 'Small steps every day.', emphasis_candidates: ['giant leaps'], themes: [], mood: 'nope' }, vocab);
assert.deepStrictEqual(outside.emphasis_candidates, ['day.', 'every day.'], 'invented emphasis replaced by the last words');
assert.strictEqual(outside.mood, 'reflective');
assert.deepStrictEqual(good.themes, ['repetition'], 'themes outside the vocabulary are dropped'); n += 2;
// 6 when only calm kits fit, the weak energy rule gives way first: the background of the last posts is still
//    never repeated (INSTA-3 dry run 1054599: C11 on tally_wall, then C08 on tally_wall again)
const memo = (k) => ({ kit_id: k.id, background: k.background, family: k.family,
  fonts: Object.values(k.fonts).filter((f) => f !== 'inter'), energy: k.energy, tone: k.tone, days_ago: 0 });
const calmOnly = { hero: 'Discipline is a form of self-respect.', support: "Stay focused. Even when it's hard.", author: '',
  emphasis_candidates: ['Discipline', 'self-respect', 'Stay focused'], themes: ['discipline', 'focus'], mood: 'calm' };
for (const day of ['2026-12-10', '2026-12-11', '2026-12-12', '2026-12-13']) {
  const pick = selectKits(bank, calmOnly, [memo(bank.kits.C11)], 'instagram', day);
  for (const c of pick.candidates.filter((c) => c.why[0] !== 'safe kit')) {
    assert.notStrictEqual(bank.kits[c.kit_id].background, bank.kits.C11.background, `${day}: ${c.kit_id} repeats the last background`);
  }
  assert.ok(pick.rotation_level < 4, `${day}: background rule must hold while other kits fit`); n++;
  // and the next post does not reuse the last post's typeface while a kit with another one fits (dry run 1054738)
  const top = bank.kits[pick.candidates[0].kit_id];
  assert.notStrictEqual(top.fonts.hero, bank.kits.C11.fonts.hero, `${day}: ${top.id} reuses the last hero font`); n++;
}
// 7 background once ever (owner, 16 Dec 2026): with used_backgrounds, no candidate (safe kit included) sits on a
//   used background, at any rotation level; pictures come first; a quote with no unused fitting background waits
const isPic = (id) => (bank.backgrounds[bank.kits[id].background] || {}).kind === 'image';
const short = byId.q09;
const free = selectKits(bank, short, [], 'instagram', '2026-12-16', { used_backgrounds: [] });
assert.ok(free.candidates.length >= 2, 'once-ever: expected candidates with nothing used');
assert.ok(free.candidates.filter((c) => c.why[0] !== 'safe kit').every((c) => isPic(c.kit_id)), 'once-ever: pictures come first');
n++;
const usedNow = free.candidates.map((c) => bank.kits[c.kit_id].background);
const next = selectKits(bank, short, [], 'instagram', '2026-12-16', { used_backgrounds: usedNow });
for (const c of next.candidates) assert.ok(!usedNow.includes(bank.kits[c.kit_id].background), `once-ever: ${c.kit_id} reuses a used background`);
n++;
// every background but one used: only that one may come back, never a used one, whatever the level
const fitAll = Object.values(bank.kits).filter((k) => (k.platform || 'instagram') === 'instagram' && eligible(k, short)[0]);
const bgs = [...new Set(fitAll.map((k) => k.background))];
const keep = bgs[0];
const one = selectKits(bank, short, [memo(fitAll[0])], 'instagram', '2026-12-16', { used_backgrounds: bgs.filter((b) => b !== keep) });
assert.ok(one.candidates.length >= 1, 'once-ever: the one unused background must be offered');
for (const c of one.candidates) assert.strictEqual(bank.kits[c.kit_id].background, keep, `once-ever: ${c.kit_id} is on a used background`);
n++;
const all = selectKits(bank, short, [], 'instagram', '2026-12-16', { used_backgrounds: bgs });
assert.strictEqual(all.candidates.length, 0, 'once-ever: nothing may be offered when every fitting background is used');
assert.ok(/waits/.test(all.note), 'once-ever: the note says the quote waits');
n++;
// a quote no picture takes still gets a code background
const longQ = byId.q13;   // 11 words, hero only: no picture kit takes it
const lng = selectKits(bank, longQ, [], 'instagram', '2026-12-16', { used_backgrounds: [] });
assert.ok(lng.candidates.length >= 1 && lng.candidates.every((c) => !isPic(c.kit_id)), 'once-ever: a long quote goes to a code background');
n++;
// without the option nothing changes
assert.deepStrictEqual(selectKits(bank, q, recent, 'instagram', '2026-12-10', {}), selectKits(bank, q, recent, 'instagram', '2026-12-10'));
n++;
console.log(`selector tests: ${n} checks passed (${fixture.length} eligibility pairs compared with Python)`);
