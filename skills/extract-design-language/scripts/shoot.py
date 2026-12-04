#!/usr/bin/env python3
"""shoot.py: screenshot a page you built at exact moments of its animation, so it can be measured like the reference.

  shoot.py <page.html | url> <out_dir> --size 390x844 [--scale 2] [--fps 60 --duration 3 | --times 0,250,500]

Each shot loads the page with ?t=<milliseconds> in a fresh headless Chrome and saves out_dir/f_00000.png, f_00001.png, ...
The page must freeze itself at that time. For CSS animations and transitions that start on load, add this to the page:

  <script>
  (() => { const t = new URLSearchParams(location.search).get('t'); if (t === null) return;
    addEventListener('load', () => document.getAnimations().forEach(a => { a.pause(); a.currentTime = +t; })); })();
  </script>

For animation driven by script, write it as a function of time and call it with the same parameter.
Then:  dl -w rebuild ingest <out_dir> --scale <scale> --fps <fps>   and run the same `follow` / `track` / `compare` as on the original.
Without --fps or --times it takes one shot of the page as it loads (no ?t). Needs Chrome, Chromium, Edge or Brave. Standard library only.
"""
import sys, os, argparse, subprocess, tempfile, shutil, pathlib, urllib.parse
from concurrent.futures import ThreadPoolExecutor

CANDIDATES = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium",
              "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge", "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
              "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "chrome"]


def find_browser():
    env = os.environ.get("CHROME")
    for c in ([env] if env else []) + CANDIDATES:
        p = c if os.path.isabs(c) and os.path.exists(c) else shutil.which(c)
        if p:
            return p
    sys.exit("shoot: no Chrome-family browser found. Set CHROME=/path/to/browser, or screenshot with a browser tool instead.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page"); ap.add_argument("out")
    ap.add_argument("--size", default="390x844", help="viewport in CSS px (= points), WIDTHxHEIGHT")
    ap.add_argument("--scale", type=float, default=2, help="device pixels per point; match the reference's scale")
    ap.add_argument("--fps", type=float); ap.add_argument("--duration", type=float, help="seconds, with --fps")
    ap.add_argument("--times", help="comma-separated milliseconds")
    ap.add_argument("--param", default="t"); ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--settle", type=int, default=1500, help="virtual ms Chrome may run before the shot, for fonts and layout")
    a = ap.parse_args()
    w, h = [int(v) for v in a.size.lower().split("x")]
    if a.times:
        times = [float(v) for v in a.times.split(",")]
    elif a.fps and a.duration:
        times = [1000.0 * i / a.fps for i in range(int(round(a.fps * a.duration)))]
    else:
        times = [None]
    url = a.page if "://" in a.page else pathlib.Path(a.page).resolve().as_uri()
    os.makedirs(a.out, exist_ok=True)
    chrome = find_browser()

    def shot(job):
        i, t = job
        u = url if t is None else url + ("&" if "?" in url else "?") + "%s=%s" % (a.param, urllib.parse.quote("%g" % t))
        out = os.path.abspath(os.path.join(a.out, "f_%05d.png" % i))
        prof = tempfile.mkdtemp(prefix="shoot-")          # one profile per run: parallel Chromes sharing one lose screenshots
        try:
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--user-data-dir=" + prof,
                            "--window-size=%d,%d" % (w, h), "--force-device-scale-factor=%g" % a.scale, "--virtual-time-budget=%d" % a.settle,
                            "--screenshot=" + out, u], capture_output=True, timeout=90)
        except subprocess.TimeoutExpired:
            pass
        finally:
            shutil.rmtree(prof, ignore_errors=True)
        return out if os.path.exists(out) else None

    with ThreadPoolExecutor(max(1, a.jobs)) as ex:
        done = list(ex.map(shot, enumerate(times)))
    missing = [i for i, d in enumerate(done) if not d]
    print("shoot: %d of %d screenshots in %s (%dx%d pt at %gx)%s" % (len(done) - len(missing), len(done), a.out, w, h, a.scale,
          "" if not missing else "; MISSING shots %s: run again with --jobs 1" % missing[:12]))


if __name__ == "__main__":
    main()
