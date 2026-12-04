#!/usr/bin/env python3
"""build_specimen.py: turn tokens.json into one self-contained page that SHOWS the system.

  build_specimen.py <folder holding tokens.json> [out.html]

The page draws every colour (per theme), every type style with its sample, spacing, radii, sizes, shadows,
and plays every easing against every duration. If <folder>/components/*/preview.html exist, it frames them too.
Open the file directly; it needs no server. Standard library only.
"""
import json, sys, os, glob

proj = sys.argv[1] if len(sys.argv) > 1 else "."
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(proj, "specimen.html")
tokens = json.load(open(os.path.join(proj, "tokens.json"), encoding="utf-8"))
here = os.path.dirname(os.path.abspath(__file__))
tpl = open(os.path.join(here, "..", "assets", "specimen.html"), encoding="utf-8").read()
comps = sorted(glob.glob(os.path.join(proj, "components", "*", "preview.html")))
rel = [os.path.relpath(c, os.path.dirname(os.path.abspath(out))).replace(os.sep, "/") for c in comps]
page = tpl.replace("/*__TOKENS__*/null", json.dumps(tokens, ensure_ascii=False).replace("</", "<\\/")).replace("/*__COMPONENTS__*/[]", json.dumps(rel))
open(out, "w", encoding="utf-8").write(page)
print("wrote %s (%d component previews framed)" % (out, len(rel)))
