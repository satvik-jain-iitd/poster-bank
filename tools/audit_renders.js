// audit_renders.js - runs rendered posters through INSTA-6's own checks (a local copy of the auditor at
// $AUDITOR_DIR/audit.js, not part of this repo) and prints one JSON list: kit, quote, verdict, score, picture faults,
// picture tips. Used by qa/batch_report.py.  node tools/audit_renders.js jobs.json
const fs = require('fs');
const path = require('path');
const { audit } = require(path.join(process.env.AUDITOR_DIR || '', 'audit.js'));
const PICTURE = /^(VIS|FMT-V|ACC-V)/;
(async () => {
  const jobs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const out = [];
  for (const j of jobs) {
    const r = await audit({ jpeg: fs.readFileSync(j.jpg), caption: j.caption, quote: j.quote, emphasis_words: j.emph,
      design: JSON.parse(fs.readFileSync(j.design, 'utf8')), history: [] });
    out.push({ kit: j.kit, q: j.q, verdict: r.verdict, score: r.score,
      picture_fails: (r.failures || []).filter((f) => PICTURE.test(f.id)).map((f) => `${f.id}:${f.level}`),
      other_fails: (r.failures || []).filter((f) => !PICTURE.test(f.id)).map((f) => f.id),
      tips: (r.tips || []).map((t) => t.id || t),
      // VIS-C12 carries two different tips: letters under the phone tip line ("The letters are ... small"), or a
      // small block of big letters (a short quote). The auditor returns no evidence numbers on a tip, so read its
      // reason. qa/batch_report.py counts only the first kind as small letters.
      c12: (() => { const t = (r.tips || []).find((x) => x && x.id === 'VIS-C12'); if (!t) return null;
        return { letters_small: /^The letters are (a little )?small/.test(String(t.reason || '')),
          reason: String(t.reason || '').slice(0, 160) }; })() });
  }
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { console.error(e.stack || e); process.exit(1); });
