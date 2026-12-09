/* copy_check.js - checks the copy tagger's answer before any kit is chosen. Pure code.
 *
 * The tagger (one small model call) returns {hero, support, author, breaks, emphasis_candidates, themes, mood}.
 * This proves that hero + support use exactly the words of the quote, in order (nothing added, dropped or changed),
 * keeps only emphasis candidates that really appear in the hero or support, and keeps themes and mood inside the bank's
 * vocabulary. If the tagger's answer is unusable, it builds a safe fallback from the quote itself.
 *
 * In n8n, paste into a Code node after the tagger and add:
 *   const bank = $('Get Bank').first().json;
 *   const q = $('Pick Quote').first().json;            // {quote, author}
 *   const tag = $input.first().json;                   // parsed tagger JSON
 *   return [{ json: checkCopy(q.quote, q.author, tag, bank.vocab) }];
 */

function norm(t) {
  return String(t || '').replace(/[‘’]/g, "'").replace(/—/g, ' ')
    .split(/\s+/).map(w => w.replace(/^["'“”.,;:!?()]+|["'“”.,;:!?()]+$/g, '').toLowerCase()).filter(Boolean);
}

function sameWords(a, b) {
  const x = norm(a), y = norm(b);
  return x.length === y.length && x.every((w, i) => w === y[i]);
}

function fallbackSplit(quote) {
  const ws = String(quote).trim().split(/\s+/);
  if (ws.length <= 10) return { hero: ws.join(' '), support: '' };
  // hero = first sentence when it is 3 to 10 words, the rest becomes support
  const m = String(quote).match(/^(.+?[.!?])\s+(.+)$/);
  if (m && norm(m[1]).length >= 3 && norm(m[1]).length <= 10) return { hero: m[1], support: m[2] };
  return { hero: ws.join(' '), support: '' };
}

function checkCopy(quote, author, tag, vocab) {
  tag = tag || {};
  const notes = [];
  let hero = String(tag.hero || '').trim(), support = String(tag.support || '').trim();
  if (!hero || !sameWords(quote, (hero + ' ' + support).trim())) {
    notes.push('tagger changed or dropped words: using a safe split of the original quote');
    ({ hero, support } = fallbackSplit(quote));
  }
  const contains = (text, c) => {
    const tw = norm(text), cw = norm(c);
    if (!cw.length) return false;
    for (let i = 0; i <= tw.length - cw.length; i++) if (cw.every((w, k) => tw[i + k] === w)) return true;
    return false;
  };
  const inHero = c => contains(hero, c);
  // a candidate may sit in the hero or in the support line (hero + support kits colour words in either)
  let cands = (tag.emphasis_candidates || []).filter(c => inHero(c) || contains(support, c)).slice(0, 3);
  if (!cands.length) {
    const ws = hero.split(/\s+/);
    cands = [ws[ws.length - 1], ws.slice(-2).join(' ')].filter(inHero);
    notes.push('no usable emphasis: using the last words of the hero');
  }
  const themes = (tag.themes || []).filter(t => vocab.themes.includes(t));
  const mood = vocab.moods.includes(tag.mood) ? tag.mood : 'reflective';
  const breaks = (tag.breaks || []).filter(b => typeof b === 'string');
  const breaksOk = breaks.length && sameWords(hero, breaks.join(' '));
  return {
    quote, hero, support, author: author || tag.author || '',
    breaks: breaksOk ? breaks : [], emphasis_candidates: cands,
    themes: themes.length ? themes : ['universal'], mood, notes
  };
}

if (typeof module !== 'undefined') module.exports = { checkCopy, sameWords, norm };
