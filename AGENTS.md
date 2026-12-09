# Harry Potter and the Methods of Rationality (HPMOR)

German translation of HPMOR, LaTeX (XeLaTeX), built to PDF (6 volumes `hpmor-1..6.tex`, one-volume `hpmor.tex`) and EPUB (pandoc, `scripts/ebook/`).

## Chapter files `chapters/hpmor-chapter-NNN.tex`

- English original is the `%` comment line(s) above each German paragraph. Never edit `%` lines; use them to check meaning.
- Speech: „…“, inner quotes ‚…‘, dash —, names with non-breaking space `Mr~Potter`.
- Address: formal `Sie/Ihnen/Ihr` always capitalized; informal `du/dich/dein`, plural `ihr/euch` lowercase; `Du-weißt-schon-wer` keeps capital D. Quirrell, Lucius and Dumbledore duzen Harry, Harry siezt them; McGonagall, Snape and other teachers siezen students, Harry too („Mr~Potter“); children siezen adults; Minerva and Amelia duzen Albus. In `\parsel{}` everyone duzt, Harry too (`\parsel{Habe dich noch nicht hintergangen}`). Death Eaters address Voldemort archaically with capitalized `Ihr/Euch/Euer`. Letters (`writtenNote`) may keep capital `Du`.
- Children duzen each other, except in army role-play by rank (General, Captain) and ironic mock-formality with Mr~/Miss~ (Hermine „Sehen Sie, Mr~Potter“): Sie.
- Terms: `chapters/0woerterbuch.csv` (EN→DE, official German HP terms; section DE-bad→DE-good), spells that stay unchanged: `chapters/0spells.csv`. Spelling: Duden. Muggel compounds are one word (Muggelwelt); hyphen only before place names, compound second parts and foreign words (Muggel-Britannien, Muggel-Sicherheitsexperte, Muggel-Dojo); list in `MUGGEL_KEEP_HYPHEN` of `scripts/check_chapters.py`, new one-word forms need a `\hyphenation` entry in `layout/hp-header.tex`.
- Line too wide in PDF: use `"=` (hyphen that allows hyphenation) or `\-` (soft hyphen). Wrong hyphenation of a word (e.g. a spell name): add it to `\hyphenation{…}` in `layout/hp-header.tex`, not `\-` in the chapter file. No `\textls` or macros with optional `[…]` args in chapter files: pandoc drops or prints them in the EPUB.

## AI review

- Agent `hpmor-reviewer` (`.claude/agents/`): prompt `NNN` or `NNN improve`, several numbers allowed (`031 032 improve`), line range allowed (`063 684-1188 improve`); batches for all chapters: `.claude/agents/prompt-sub-agents.txt`; rules `scripts/ai_prompts.md` (errors) and `scripts/ai_prompts_improve.md` (style suggestions, not applied); fixes applied in one call via `scripts/apply_fixes.py`. Run batches in parallel, then check `git diff -U0 chapters/ | grep -E '^[-+]\s*%'` is empty (English untouched) and skim the diff: about 1 wrong fix per chapter is typical.
- Cheap diff skim (hides comma/period-only fixes, prints only changed snippets): `git diff -U0 --word-diff=plain --word-diff-regex='[^[:space:],.]+' chapters/ | perl -CS -ne 'print "$1\n" while /(.{0,30}(?:\[-.*?-\]|\{\+.*?\+\})+.{0,30})/g'`. `improve` suggestions are in `/tmp/hpmor-review-NNN.txt` under `## Suggestions`: check each against its `%` line before applying, roughly 1 in 10 misreads the English or needs rewording.
- Agent definitions load at session start: restart Claude Code after editing them.
