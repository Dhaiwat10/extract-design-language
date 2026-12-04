#!/usr/bin/env python3
"""css_stats.py: read a site's stylesheets without a browser. Standard library only.

  css_stats.py fetch <url> <out_dir>      download the page and every stylesheet it links (and one level of @import)
  css_stats.py report <file|dir> ...      tally what the CSS declares: variables, colours, type, spacing, radii,
                                          shadows, durations, easings, keyframes, breakpoints, font faces

The report counts declarations, not what is on screen: a colour declared 200 times may be an unused utility.
Use it to get exact values and names, then confirm what is actually used against screenshots or site_probe.js.
"""
import sys, os, re, html, collections, urllib.request, urllib.parse

UA = "Mozilla/5.0 (compatible; design-language-probe)"
LIMIT = 6 * 1024 * 1024


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,text/css,*/*"})
    with urllib.request.urlopen(req, timeout=25) as r:
        data = r.read(LIMIT)
        return data.decode(r.headers.get_content_charset() or "utf-8", "replace")


def fetch(url, out):
    if not re.match(r"https?://", url):
        sys.exit("give a full http(s) URL")
    os.makedirs(out, exist_ok=True)
    page = get(url)
    open(os.path.join(out, "page.html"), "w", encoding="utf-8").write(page)
    sheets = []
    for tag in re.findall(r"<link\b[^>]*>", page, re.I):
        if re.search(r"rel\s*=\s*[\"']?[^\"'>]*stylesheet", tag, re.I):
            m = re.search(r"href\s*=\s*[\"']?([^\"'\s>]+)", tag, re.I)
            if m:
                sheets.append(urllib.parse.urljoin(url, html.unescape(m.group(1))))
    inline = "\n".join(re.findall(r"<style\b[^>]*>(.*?)</style>", page, re.I | re.S))
    if inline.strip():
        open(os.path.join(out, "inline.css"), "w", encoding="utf-8").write(inline)
        print("inline.css  %d bytes of <style> blocks" % len(inline))
    seen, queue, n = set(), list(dict.fromkeys(sheets)), 0
    while queue and n < 40:
        u = queue.pop(0)
        if u in seen:
            continue
        seen.add(u)
        try:
            css = get(u)
        except Exception as e:
            print("skipped %s (%s)" % (u, e))
            continue
        n += 1
        name = "css_%02d.css" % n
        open(os.path.join(out, name), "w", encoding="utf-8").write("/* %s */\n%s" % (u, css))
        print("%s  %d bytes  %s" % (name, len(css), u))
        for imp in re.findall(r"@import\s+(?:url\()?\s*[\"']?([^\"')\s;]+)", css):
            queue.append(urllib.parse.urljoin(u, imp))
    if n == 0 and not inline.strip():
        print("No CSS found in the HTML. The site probably builds its styles with JavaScript: use a browser and site_probe.js instead.")
    print("next: css_stats.py report %s" % out)


COLOR = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?|oklch|oklab|lab|lch|color)\([^()]*(?:\([^()]*\)[^()]*)*\)")
EASE = re.compile(r"cubic-bezier\([^)]*\)|steps\([^)]*\)|linear\([^)]*\)|(?<![\w-])(?:ease-in-out|ease-in|ease-out|ease|linear)(?![\w(-])")
TIME = re.compile(r"(?<![\w.#-])(\d*\.?\d+)(ms|s)\b")
LENGTH = re.compile(r"(?<![\w.#-])-?\d*\.?\d+(?:px|rem|em)\b")


def norm_color(c):
    c = c.strip()
    if c.startswith("#"):
        c = c.lower()
        if len(c) == 4:
            c = "#" + "".join(ch * 2 for ch in c[1:])
        return c
    return re.sub(r"\s+", " ", c.lower())


def show(title, counter, n=24, note=""):
    if not counter:
        return
    print("\n## %s%s" % (title, ("  (%s)" % note) if note else ""))
    for k, v in counter.most_common(n):
        print("%6d  %s" % (v, k if len(k) < 150 else k[:150] + "…"))
    if len(counter) > n:
        print("        … %d more distinct values" % (len(counter) - n))


def report(paths):
    files = []
    for p in paths:
        if os.path.isdir(p):
            files += sorted(os.path.join(p, f) for f in os.listdir(p) if f.endswith(".css"))
        else:
            files.append(p)
    if not files:
        sys.exit("no .css files given")
    css = "\n".join(open(f, encoding="utf-8", errors="replace").read() for f in files)
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    C = collections.Counter
    tallies = {k: C() for k in ("color", "font-family", "font-size", "font-weight", "line-height", "letter-spacing", "border-radius", "box-shadow",
                                "duration", "easing", "space", "max-width", "text-transform", "backdrop-filter", "transition", "animation")}
    variables = collections.OrderedDict()
    for prop, val in re.findall(r"(?<![\w-])(--[\w-]+|[a-z-]+)\s*:\s*([^;{}]+)", css):
        val = val.strip()
        if prop.startswith("--"):
            variables.setdefault(prop, C())[val] += 1
            for c in COLOR.findall(val):
                tallies["color"][norm_color(c)] += 1
            for e in re.findall(r"cubic-bezier\([^)]*\)|steps\([^)]*\)|linear\([^)]*\)", val):
                tallies["easing"][re.sub(r"\s+", "", e)] += 1
            m = re.fullmatch(r"(\d*\.?\d+)(ms|s)", val)
            if m and float(m.group(1)) > 0:
                tallies["duration"]["%gms" % (float(m.group(1)) * (1000 if m.group(2) == "s" else 1))] += 1
            continue
        if prop in ("color", "background", "background-color", "border", "border-color", "fill", "stroke", "outline", "outline-color", "box-shadow", "text-shadow", "background-image", "border-top", "border-bottom", "border-left", "border-right", "caret-color", "accent-color", "text-decoration-color"):
            for c in COLOR.findall(val):
                tallies["color"][norm_color(c)] += 1
        if prop in tallies and prop not in ("transition", "animation"):
            tallies[prop][re.sub(r"\s+", " ", val)] += 1
        if prop in ("transition", "animation", "transition-duration", "animation-duration", "transition-delay", "animation-delay"):
            for num, unit in TIME.findall(val):
                ms = float(num) * (1000 if unit == "s" else 1)
                if ms > 0:
                    tallies["duration"]["%gms" % ms] += 1
        if prop in ("transition", "animation", "transition-timing-function", "animation-timing-function"):
            for e in EASE.findall(val):
                tallies["easing"][re.sub(r"\s+", "", e)] += 1
        if prop in ("transition", "animation"):
            tallies[prop][re.sub(r"\s+", " ", val)] += 1
        if prop in ("padding", "margin", "gap", "row-gap", "column-gap") or re.match(r"(padding|margin)-", prop):
            for l in LENGTH.findall(val):
                if not l.startswith("-") and not re.match(r"0(px|rem|em)$", l):
                    tallies["space"][l] += 1
    print("# CSS report: %d file(s), %d KB, %d custom properties" % (len(files), len(css) // 1024, len(variables)))
    if variables:
        print("\n## custom properties  (name: value; a name with several values is themed or overridden)")
        for i, (k, vals) in enumerate(variables.items()):
            if i >= 260:
                print("  … %d more" % (len(variables) - 260))
                break
            vs = list(vals)
            print("  %s: %s" % (k, " | ".join(v if len(v) < 90 else v[:90] + "…" for v in vs[:4]) + (" | …%d more" % (len(vs) - 4) if len(vs) > 4 else "")))
    show("colours", tallies["color"], 40, "declared count, not screen area")
    show("font families", tallies["font-family"], 12)
    show("font sizes", tallies["font-size"], 30)
    show("font weights", tallies["font-weight"], 12)
    show("line heights", tallies["line-height"], 16)
    show("letter spacing", tallies["letter-spacing"], 12)
    show("text transform", tallies["text-transform"], 6)
    show("spacing values (padding, margin, gap)", tallies["space"], 30)
    show("max widths", tallies["max-width"], 12)
    show("radii", tallies["border-radius"], 16)
    show("shadows", tallies["box-shadow"], 12)
    show("backdrop filters", tallies["backdrop-filter"], 6)
    show("durations", tallies["duration"], 16)
    show("easings", tallies["easing"], 16)
    show("transition shorthands", tallies["transition"], 14)
    show("animation shorthands", tallies["animation"], 14)
    kf = re.findall(r"@(?:-webkit-)?keyframes\s+([\w-]+)\s*\{((?:[^{}]*\{[^{}]*\})*)", css)
    if kf:
        names = list(dict.fromkeys(n for n, _ in kf))
        print("\n## keyframes (%d): %s" % (len(names), ", ".join(names[:60])))
        done = set()
        for n, body in kf:
            if n in done or len(done) >= 12:
                continue
            done.add(n)
            print("  %s { %s }" % (n, re.sub(r"\s+", " ", body)[:300]))
    bp = C()
    for cond in re.findall(r"@media([^{]+)\{", css):
        for kind, val in re.findall(r"(min-width|max-width|min-height|max-height)\s*:\s*([\d.]+(?:px|em|rem))", cond):
            bp["%s: %s" % (kind, val)] += 1
        for extra in re.findall(r"prefers-[\w-]+\s*:\s*[\w-]+|hover\s*:\s*\w+|pointer\s*:\s*\w+", cond):
            bp[re.sub(r"\s+", "", extra)] += 1
    show("breakpoints and media features", bp, 20)
    faces = re.findall(r"@font-face\s*\{([^}]*)\}", css)
    if faces:
        fams = collections.OrderedDict()
        for f in faces:
            d = dict((k.strip(), v.strip()) for k, v in re.findall(r"([\w-]+)\s*:\s*([^;]+)", f))
            e = fams.setdefault(d.get("font-family", "?").strip("\"'"), {"w": set(), "s": set(), "st": set(), "n": 0, "ext": set()})
            e["w"].add(d.get("font-weight", "400")); e["s"].add(d.get("font-style", "normal")); e["n"] += 1
            if "font-stretch" in d:
                e["st"].add(d["font-stretch"])
            e["ext"].update(os.path.splitext(u.split("?")[0])[1] for u in re.findall(r"url\(\s*[\"']?([^\"')]+)", d.get("src", "")))
        print("\n## font faces  (the real typefaces: check each one's licence before reusing it)")
        for name, e in fams.items():
            print("  %s | weights %s | %s%s | %d files %s" % (name, ", ".join(sorted(e["w"])), ", ".join(sorted(e["s"])), (" | stretch " + ", ".join(sorted(e["st"]))) if e["st"] else "", e["n"], " ".join(sorted(x for x in e["ext"] if x))))

if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "fetch":
        fetch(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 3 and sys.argv[1] == "report":
        report(sys.argv[2:])
    else:
        sys.exit(__doc__)
