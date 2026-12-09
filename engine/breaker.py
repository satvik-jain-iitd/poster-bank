"""breaker.py - line breaks by meaning, not by width.

One function, break_words(), picks the best way to split a list of words into lines with dynamic programming.
It prefers breaks after punctuation and at the copy editor's hints, keeps the emphasis phrase together, never ends a
line on a small word ("a", "the", "of"...), never leaves one short word alone on the last line, and keeps lines even.
"""
from __future__ import annotations

SMALL = {"a", "an", "the", "of", "to", "in", "on", "at", "for", "and", "or", "but", "with", "my", "your", "our",
         "by", "as", "its", "if", "so", "than", "that", "from", "into"}
SENT_END = (".", "!", "?")
PUNCT_END = (",", ".", ";", ":", "!", "?", "—", "-")


def clean(word: str) -> str:
    return word.strip("\"'“”‘’.,;:!?()").lower()


def break_words(words, max_chars, min_lines=1, max_lines=6, hints=frozenset(), span=None, target=None,
                own_line=False, even=0.6):
    """words: list of str. hints: indexes i meaning 'a break after word i is good'. span: (start, end) word
    indexes of the emphasis phrase (end exclusive). Returns a list of lines (each a list of words) or None."""
    n = len(words)
    if n == 0:
        return None
    lens = [len(w) for w in words]
    INF = float("inf")

    def line_cost(i, j, is_last):
        length = sum(lens[i:j]) + (j - i - 1)
        if length > max_chars and j - i > 1:
            return INF
        c = 0.0
        if length > max_chars:  # one word longer than the line: allowed, the fitter will shrink it
            c += 60
        if any(w.endswith(SENT_END) for w in words[i:j - 1]):
            c += 90  # a sentence ends inside the line: break there instead
        if not is_last:
            c += (max_chars - length) ** 2 * even
        elif j - i == 1 and lens[i] <= 3 and i > 0:
            c += 120  # orphan
        elif length < 0.35 * max_chars and i > 0:
            c += 25
        return c

    def break_cost(j):  # a break after word j-1 (between j-1 and j)
        c = 0.0
        w = words[j - 1]
        if clean(w) in SMALL or len(clean(w)) == 1:
            c += 45  # never end a line on a small word or a single letter ("I", "a")
        if w.endswith(PUNCT_END):
            c -= 35
        if (j - 1) in hints:
            c -= 22
        if span:
            s, e = span
            if s < j < e:
                c += 220  # never split the emphasis phrase
            elif own_line and j in (s, e):
                c -= 18
        return c

    # best[k][j] = min cost to set words[:j] in k lines
    best = [[INF] * (n + 1) for _ in range(max_lines + 1)]
    back = [[-1] * (n + 1) for _ in range(max_lines + 1)]
    best[0][0] = 0.0
    for k in range(1, max_lines + 1):
        for j in range(1, n + 1):
            for i in range(k - 1, j):
                if best[k - 1][i] == INF:
                    continue
                lc = line_cost(i, j, j == n)
                if lc == INF:
                    continue
                c = best[k - 1][i] + lc + (break_cost(i) if i > 0 else 0)
                if c < best[k][j]:
                    best[k][j], back[k][j] = c, i
    options = []
    for k in range(min_lines, max_lines + 1):
        if best[k][n] < INF:
            c = best[k][n] + (abs(k - target) * 30 if target else 0)
            options.append((c, k))
    if not options:
        return None
    _, k = min(options)
    lines, j = [], n
    while k > 0:
        i = back[k][j]
        lines.append(words[i:j])
        j, k = i, k - 1
    return list(reversed(lines))


def hints_from_breaks(words, breaks):
    """breaks = the copy editor's suggested lines (strings). Returns the word indexes after which it broke."""
    hints, pos = set(), 0
    for line in breaks or []:
        pos += len(line.split())
        if 0 < pos < len(words):
            hints.add(pos - 1)
    return frozenset(hints)


def find_span(words, phrase):
    """word span of phrase inside words, matching cleaned words; None if absent."""
    if not phrase:
        return None
    target = [clean(w) for w in phrase.split()]
    cw = [clean(w) for w in words]
    for i in range(len(cw) - len(target) + 1):
        if cw[i:i + len(target)] == target:
            return (i, i + len(target))
    return None
