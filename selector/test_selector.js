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
console.log(`selector tests: ${n} checks passed (${fixture.length} eligibility pairs compared with Python)`);
