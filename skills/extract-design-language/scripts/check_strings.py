#!/usr/bin/env python3
"""check_strings.py: find the source's own text, and personal data, in what you are about to hand over.

  check_strings.py <strings file> <deliverable folder> [--min 6]

The strings file is plain text, one phrase per line: everything the reference shows that must not travel with the
system (the site's visible text, e.g. document.body.innerText saved from the page; names, titles and numbers seen in a
recording). Keep that file in evidence/ or work/: it is itself source material.

Every text file in the folder is searched, except evidence/, work/ and hidden folders. Matching ignores case,
punctuation and spacing. Phrases shorter than --min letters are skipped (single common words match everything).
Exit status 1 if anything was found. Standard library only.
"""
import os, re, sys

args = [a for a in sys.argv[1:] if not a.startswith("--")]
if len(args) != 2:
    sys.exit(__doc__)
min_len = int(sys.argv[sys.argv.index("--min") + 1]) if "--min" in sys.argv else 6
norm = lambda s: re.sub(r"[^\w]+", " ", s.lower()).strip()
phrases = {}
for line in open(args[0], encoding="utf-8", errors="replace"):
    n = norm(line)
    if len(n.replace(" ", "")) >= min_len:
        phrases.setdefault(n, line.strip())
TEXT = (".html", ".htm", ".css", ".js", ".json", ".md", ".txt", ".svg", ".jsx", ".tsx", ".ts", ".vue", ".yaml", ".yml")
SKIP = ("evidence", "work", "node_modules")
hits = n_files = 0
for root, dirs, files in os.walk(args[1]):
    dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")]
    for f in sorted(files):
        if not f.lower().endswith(TEXT):
            continue
        path = os.path.join(root, f)
        if os.path.abspath(path) == os.path.abspath(args[0]):
            continue
        n_files += 1
        lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
        for i, line in enumerate(lines, 1):
            body = " " + norm(re.sub(r"<[^>]+>", " ", line)) + " "
            for n, raw in phrases.items():
                if " " + n + " " in body:
                    hits += 1
                    print("%s:%d  %r" % (os.path.relpath(path, args[1]), i, raw[:80]))
print("%d match(es) of %d phrase(s) in %d file(s)." % (hits, len(phrases), n_files))
if hits:
    print("Replace each with invented text of the same shape, or confirm it is generic (a month name, 'Next', a year).")
sys.exit(1 if hits else 0)
