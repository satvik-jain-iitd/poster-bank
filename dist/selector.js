/* selector.js - picks the kit for today's poster. Pure code, no AI, no network.
 *
 * Paste the whole file into an n8n Code node ("Run Once for All Items"), then add at the end:
 *   const bank = $('Get Bank').first().json;          // dist/bank.json, parsed
 *   const copy = $('Check Copy').first().json;        // output of copy_check.js
 *   const recent = $('Recent Posts').all().map(i => i.json);   // PosterLog rows, newest first
 *   return [{ json: selectKits(bank, copy, recent, 'instagram', $now.toISODate()) }];
 *
 * The eligibility rules here are the same as qa/eligibility.py (tests compare both on every test quote), so the
 * selector never offers a kit the QA gate did not prove for this kind of copy.
 */

const SMALL_PUNCT = /^["'“”‘’.,;:!?()]+|["'“”‘’.,;:!?()]+$/g;

function clean(w) { return String(w).replace(SMALL_PUNCT, '').toLowerCase(); }
function words(t) { return String(t || '').split(/\s+/).filter(Boolean); }

function emphasisOk(kind, hero, cands, kchars) {
  kchars = kchars || [3, 13];
  const hw = words(hero).map(clean);
  for (const c of cands || []) {
    const cw = words(c).map(clean);
    if (!cw.length) continue;
    const pos = [];
    for (let i = 0; i <= hw.length - cw.length; i++) {
      if (cw.every((w, k) => hw[i + k] === w)) pos.push(i);
    }
    if (kind === 'phrase' && pos.length) return true;
    if (kind === 'word' && pos.length && cw.length === 1 && cw[0].length >= kchars[0] && cw[0].length <= kchars[1]
        && pos[0] <= 6 && hw.length - pos[0] - 1 <= 6) return true;
    if (kind === 'suffix' && pos.length) {
      const last = pos[pos.length - 1];
      if (last + cw.length === hw.length && last > 0 && cw.length <= 3 && words(c).join(' ').length <= 18) return true;
    }
  }
  return false;
}

function eligible(kit, q) {
  const lim = kit.limits;
  if ((kit.platform || 'instagram') === 'linkedin') {
    const n = words(q.hook).length;
    if (n < lim.hero_words[0] || n > lim.hero_words[1]) return [false, 'hook words'];
    if (!emphasisOk('phrase', q.hook, q.emphasis_candidates)) return [false, 'emphasis'];
    return [true, ''];
  }
  const n = words(q.hero).length;
  if (n < lim.hero_words[0] || n > lim.hero_words[1]) return [false, 'hero words'];
  const sup = words(q.support).length;
  if (sup) {
    if (!lim.support_words || sup < lim.support_words[0] || sup > lim.support_words[1]) return [false, 'support'];
  } else if (lim.support_required) return [false, 'support required'];
  if (q.author && !lim.author) return [false, 'author'];
  const themes = q.themes || [];
  if (!kit.themes.includes('universal') && !kit.themes.some(t => themes.includes(t))) return [false, 'theme'];
  const kind = lim.emphasis || 'phrase';
  const emphOk = kind === 'phrase_or_support'
    ? emphasisOk('phrase', q.hero, q.emphasis_candidates) || emphasisOk('phrase', q.support, q.emphasis_candidates)
    : emphasisOk(kind, q.hero, q.emphasis_candidates, lim.keyword_chars);
  if (!emphOk) return [false, 'emphasis'];
  return [true, ''];
}

function hash(s) { let h = 2166136261; for (const ch of String(s)) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619) >>> 0; } return h; }

const MOOD_ENERGY = { defiant: 'loud', urgent: 'loud', proud: 'loud', playful: 'loud',
                      calm: 'calm', reflective: 'calm', warm: 'calm', hopeful: 'calm' };

function kitFonts(kit) { return Object.values(kit.fonts).filter(f => f !== 'inter'); }

// Rotation rules, weakest first (energy, family, font, background). Level n switches off the first n rules, so the rule a viewer notices most
// (the same background twice in a row) is the last to go. Level 4 also halves the kit window.
// (10 Dec 2026: before, level 2 dropped the background rule while the weaker energy rule stayed on, so a quote
// that only calm kits fit repeated the last post's background. Found in INSTA-3 dry run 1054599. Font is kept longer
// than family because a viewer sees the typeface first: dry run 1054738 had one font on all three posters.)
const MAX_LEVEL = 4;

function rotationOk(kit, recent, rot, level) {
  const last = recent[0];
  const window = recent.slice(0, level >= 4 ? Math.ceil(rot.no_repeat_kit_posts / 2) : rot.no_repeat_kit_posts);
  if (window.some(r => r.kit_id === kit.id)) return 'kit used recently';
  if (level < 1) {
    const energies = recent.slice(0, 2).map(r => r.energy);
    if (kit.energy === 'calm' && energies[0] === 'calm') return 'two calm in a row';
    if (kit.energy === 'loud' && energies.length === 2 && energies.every(e => e === 'loud')) return 'three loud in a row';
  }
  if (level < 2) {
    if (last && last.family === kit.family) return 'same family as the last post';
    const week = recent.filter(r => r.days_ago === undefined || r.days_ago < 7);
    if (week.filter(r => r.family === kit.family).length >= rot.max_family_in_7_days) return 'family used 3 times this week';
  }
  if (level < 3) {
    const used = new Set(recent.slice(0, rot.no_font_in_last_posts).flatMap(r => r.fonts || []));
    if (kitFonts(kit).some(f => used.has(f))) return 'font used in the last 3 posts';
  }
  if (level < 4 && recent.slice(0, rot.no_background_in_last_posts || 0).some(r => r.background === kit.background))
    return 'background used in the last posts';
  return '';
}

// opts.used_backgrounds (owner, 16 Dec 2026: a background is posted once, ever): the backgrounds of every posted
// poster and every poster still waiting. When it is given, a kit on one of them is never offered, at any rotation
// level, safe kit included; kits on stored pictures come before code-drawn backgrounds; and when no unused
// background fits, nothing is offered and the quote waits. Without it the picker works as before.
function selectKits(bank, copy, recent, platform, today, opts) {
  platform = platform || 'instagram';
  recent = recent || [];
  opts = opts || {};
  const used = Array.isArray(opts.used_backgrounds) ? new Set(opts.used_backgrounds) : null;
  const isPicture = (k) => ((bank.backgrounds || {})[k.background] || {}).kind === 'image';
  const rot = bank.rotation;
  const kits = Object.values(bank.kits).filter(k => (k.platform || 'instagram') === platform);
  const fit = [], rejected = {};
  for (const k of kits) {
    const [ok, why] = eligible(k, copy);
    if (ok) fit.push(k); else rejected[k.id] = why;
  }
  let open = fit, source = '';
  if (used) {
    open = fit.filter(k => !used.has(k.background));
    const pics = open.filter(isPicture);
    if (pics.length) { open = pics; source = 'picture'; } else if (open.length) source = 'code';
  }
  let level = 0, pool = [];
  for (; level <= MAX_LEVEL; level++) {
    pool = open.filter(k => !rotationOk(k, recent, rot, level));
    if (pool.length) break;
  }
  const last = recent[0];
  const moodEnergy = MOOD_ENERGY[copy.mood] || null;
  const scored = pool.map(k => {
    let s = 0; const why = [];
    if (!k.themes.includes('universal')) { s += 3; why.push('theme match'); }
    if (moodEnergy && k.energy === moodEnergy) { s += 1; why.push('mood fits energy'); }
    if (last && last.tone && last.tone !== k.tone) { s += 1; why.push('tone differs from last post'); }
    const lastUse = recent.findIndex(r => r.kit_id === k.id);
    s += lastUse === -1 ? 2 : Math.min(2, lastUse / 7);
    s += (hash(today + k.id) % 1000) / 1e4;  // stable tie-break per day
    return { kit_id: k.id, score: Math.round(s * 1000) / 1000, why, seed: k.seeds[hash(today + k.id + 's') % k.seeds.length] };
  }).sort((a, b) => b.score - a.score);
  const safe = (bank.safe_kits[platform] || []).filter(id => fit.some(k => k.id === id) && !scored.slice(0, 3).some(c => c.kit_id === id))
    .filter(id => !used || !used.has(bank.kits[id].background))
    .map(id => ({ kit_id: id, score: 0, why: ['safe kit'], seed: bank.kits[id].seeds[0] }));
  return {
    bank_version: bank.version, platform, today, rotation_level: level,
    candidates: open.length ? scored.slice(0, 3).concat(safe.slice(0, 1)) : [],
    eligible: fit.length, rejected_count: Object.keys(rejected).length,
    note: !fit.length ? 'no kit fits this copy: skip this quote or split it into a carousel'
      : !open.length ? 'no unused background fits this copy: the quote waits' : '',
    ...(used ? { once_ever: true, source, unused_fit: open.length } : {})
  };
}

if (typeof module !== 'undefined') module.exports = { selectKits, eligible, emphasisOk, clean, words };
