#!/usr/bin/env python3
"""tokens_to_css.py: compile tokens.json into tokens.css (CSS custom properties, plus one class per type style).

  tokens_to_css.py <folder holding tokens.json> [out.css]

The first theme goes on :root; each further theme gets a [data-theme="id"] block holding what it changes, plus any
token that refers to one of those (so aliases follow the theme when themes are nested).
A value written "{other-token}" becomes var(--other-token). Standard library only.
"""
import json, sys, os, re

proj = sys.argv[1] if len(sys.argv) > 1 else "."
t = json.load(open(os.path.join(proj, "tokens.json"), encoding="utf-8"))
out_path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(proj, "tokens.css")
out = ["/* %s: generated from tokens.json by tokens_to_css.py. Edit tokens.json, not this file. */" % t.get("name", "tokens")]
for link in (t.get("meta") or {}).get("fontLinks", []):
    out.append('@import url("%s");' % link)
themes = [th["id"] for th in t.get("color", {}).get("themes", [])] or ["default"]


def val(tok, theme):
    v = tok["value"]
    if isinstance(v, dict):
        v = v.get(theme, v.get(themes[0], next(iter(v.values()))))
    if isinstance(v, (int, float)):
        return "%gpx" % v
    return re.sub(r"\{([\w-]+)\}", r"var(--\1)", str(v))


SKIP = ("name", "version", "meta", "type")
toks = [k for fam, body in t.items() if fam not in SKIP and isinstance(body, dict) for k in body.get("tokens", [])]
# A token that refers to a themed token must be declared again inside each theme block: a custom property is
# resolved where it is declared, so an alias declared only on :root would keep the first theme's value everywhere.
refs = {k["name"]: set(re.findall(r"\{([\w-]+)\}", json.dumps(k["value"]))) for k in toks}
themed = {k["name"] for k in toks if isinstance(k["value"], dict)}
grew = True
while grew:
    grew = False
    for name, r in refs.items():
        if name not in themed and r & themed:
            themed.add(name)
            grew = True


def block(sel, toks, theme, only_themed=False):
    rows = ["  --%s: %s;" % (k["name"], val(k, theme)) for k in toks if not only_themed or k["name"] in themed]
    return "%s {\n%s\n}" % (sel, "\n".join(rows)) if rows else ""

first = ':root, [data-theme="%s"]' % themes[0] if len(themes) > 1 else ":root"
out.append(block(first, toks, themes[0]))
for th in themes[1:]:
    b = block('[data-theme="%s"]' % th, toks, th, only_themed=True)
    if b:
        out.append(b)
ty = t.get("type", {})
fam_rows = ["  --font-%s: %s;" % (k, v) for k, v in ty.get("families", {}).items()]
if fam_rows:
    out.append(":root {\n%s\n}" % "\n".join(fam_rows))
CSS = (("font-size", "fontSize"), ("line-height", "lineHeight"), ("font-weight", "fontWeight"), ("letter-spacing", "letterSpacing"), ("word-spacing", "wordSpacing"),
       ("font-style", "fontStyle"), ("font-stretch", "fontStretch"), ("font-size-adjust", "fontSizeAdjust"), ("text-transform", "textTransform"), ("font-variation-settings", "fontVariationSettings"))
n = 0
for g in ty.get("groups", []):
    for s in g.get("styles", []):
        rows = ["  font-family: var(--font-%s);" % s.get("family", g.get("family"))]
        rows += ["  %s: %s;" % (css, s[key]) for css, key in CSS if key in s]
        out.append(".%s {\n%s\n}" % (s["name"], "\n".join(rows)))
        n += 1
open(out_path, "w", encoding="utf-8").write("\n".join(o for o in out if o) + "\n")
print("wrote %s: %d tokens, %d type styles, themes: %s" % (out_path, len(toks), n, ", ".join(themes)))
