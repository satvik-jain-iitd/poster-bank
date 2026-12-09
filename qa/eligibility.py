"""eligibility.py - the kit's declared limits, as a function. The QA gate uses it to decide which test quotes a kit
must pass; selector.js in n8n implements the same rules (tests compare the two on every stress quote)."""
from __future__ import annotations

from engine.breaker import clean


def words(t):
    return [w for w in (t or "").split() if w]


def emphasis_ok(kind, hero, cands, kchars=(3, 13)):
    hw = [clean(w) for w in words(hero)]
    for c in cands or []:
        cw = [clean(w) for w in words(c)]
        if not cw:
            continue
        pos = [i for i in range(len(hw) - len(cw) + 1) if hw[i:i + len(cw)] == cw]
        if kind == "phrase" and pos:
            return True
        if kind == "word" and pos and len(cw) == 1 and kchars[0] <= len(cw[0]) <= kchars[1] \
                and pos[0] <= 6 and len(hw) - pos[0] - 1 <= 6:
            return True
        if kind == "suffix" and pos and pos[-1] + len(cw) == len(hw) and pos[-1] > 0 and len(cw) <= 3 \
                and len(" ".join(words(c))) <= 18:
            return True
    return False


def eligible(kit, q):
    """True when the kit promises to handle this copy. Returns (bool, reason)."""
    lim = kit["limits"]
    if kit.get("platform", "instagram") == "linkedin":
        n = len(words(q.get("hook")))
        if not (lim["hero_words"][0] <= n <= lim["hero_words"][1]):
            return False, "hook words"
        if not emphasis_ok("phrase", q.get("hook"), q.get("emphasis_candidates")):
            return False, "emphasis"
        return True, ""
    n = len(words(q.get("hero")))
    if not (lim["hero_words"][0] <= n <= lim["hero_words"][1]):
        return False, "hero words"
    sup = len(words(q.get("support")))
    if sup:
        if not lim.get("support_words") or not (lim["support_words"][0] <= sup <= lim["support_words"][1]):
            return False, "support"
    elif lim.get("support_required"):
        return False, "support required"
    if q.get("author") and not lim.get("author"):
        return False, "author"
    if "universal" not in kit["themes"] and not set(kit["themes"]) & set(q.get("themes") or []):
        return False, "theme"
    kind = lim.get("emphasis", "phrase")
    if kind == "phrase_or_support":
        ok = emphasis_ok("phrase", q.get("hero"), q.get("emphasis_candidates")) or \
            emphasis_ok("phrase", q.get("support"), q.get("emphasis_candidates"))
    else:
        ok = emphasis_ok(kind, q.get("hero"), q.get("emphasis_candidates"), tuple(lim.get("keyword_chars", (3, 13))))
    if not ok:
        return False, "emphasis"
    return True, ""
