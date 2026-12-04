#!/usr/bin/env python3
"""dl.py: measure a visual reference (video frames or still images) for design-language extraction.

Run it through the wrapper so dependencies are handled:   bash <skill>/scripts/dl -w <work> <command> ...

Every position and size is in POINTS (source pixels / scale). `ingest` writes the scale to
<work>/meta.json, so the other commands need only -w.

  ingest <video | images... | folder> [--scale N] [--fps F]   explode the reference into <work>
                                                     (--fps: the images are a frame sequence, e.g. shots of a rebuild)
  sheet  <start> <end> <step> [--cols C --rows R --thumb PX --out PREFIX]   contact sheets
  zoom   <out.jpg> <f>[,<f>...] [x y w h] [--bare]   full-resolution frame(s), optional crop
  strip  <out.jpg> <start> <end> <step> <x> <y> <w> <h> [--cols C]   one region across frames
  track  <start> <end> <x> <y> <w> <h> [--thr T] [--fit COL]   per-frame numbers for a region
  follow <start> <end> <x> <y> <w> <h> [--rest F --before F --axis x|y --max PT]
                                                     an element that slides and/or fades: sub-pixel offset and opacity per
                                                     frame against its settled look, the full travel, and a fitted curve
  fit    <v0> <v1> ... [--fps F]                     fit a cubic-bezier to a list of values
  px     <frame> <x> <y> [<x> <y> ...]               colour at points: the pixel itself and its 3x3 mean
  box    <frame> <x> <y> [--tol T]                   the flat shape under a point: exact box, fill, corner radius
  text   <frame> <x> <y> <w> <h>                     one line of text: ink box, baseline, cap height, x-height, colour
  pal    <frame> [x y w h] [--k K]                   palette of a frame or region
  motion <start> <end> [--region x y w h]            per-frame change numbers (video)
  events [--thr T] [--region x y w h]                every burst of motion in the video, with frames and ms
  compare <out.jpg> <a> <b>                          rebuilt vs original, side by side with a difference panel
                                                     (<a>/<b>: f:<frame>[:x,y,w,h] from the work folder, or an image path,
                                                     optionally cropped as path.png:x,y,w,h[@px-per-pt])
"""
import sys, os, json, glob, argparse, subprocess, re, shutil
import numpy as np, cv2
from concurrent.futures import ProcessPoolExecutor

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".gif"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
BG = 30


def die(msg):
    sys.exit("dl: " + msg)


def save(path, img, q=90):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    cv2.imwrite(path, img, [cv2.IMWRITE_JPEG_QUALITY, q] if path.lower().endswith((".jpg", ".jpeg")) else [])


class Work:
    def __init__(self, path):
        self.path = path
        mp = os.path.join(path, "meta.json")
        if not os.path.exists(mp):
            die("no meta.json in '%s'. Run `ingest` first, or pass -w <work dir>." % path)
        self.meta = json.load(open(mp))
        self.sc = float(self.meta["scale"])
        self.n = int(self.meta["frames"])
        self.pts = [float(t) for t in open(os.path.join(path, "pts.txt"))]
        self.video = self.meta["kind"] == "video"

    def full(self, f):
        for ext in ("png", "jpg"):
            p = os.path.join(self.path, "full", "f_%05d.%s" % (f, ext))
            if os.path.exists(p):
                return p
        die("frame %d does not exist (0..%d)" % (f, self.n - 1))

    def img(self, f, box=None):
        im = cv2.imread(self.full(f), cv2.IMREAD_COLOR)
        if box:
            x, y, w, h = [int(round(v * self.sc)) for v in box]
            im = im[max(0, y):max(0, y) + h, max(0, x):max(0, x) + w]
            if im.size == 0:
                die("crop %s is outside frame %d" % (box, f))
        return im

    def thumb(self, f):
        return cv2.imread(os.path.join(self.path, "frames", "f_%05d.jpg" % f))

    def label(self, f):
        if self.video:
            return "%d %.2fs" % (f, self.pts[f])
        names = self.meta.get("names") or []
        return "%d %s" % (f, names[f][:22] if f < len(names) else "")

    def tmp(self, name):
        d = os.path.join(self.path, "tmp")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, name)


# ---------------------------------------------------------------- ingest

def guess_scale(w, h):
    """Pixels per point. A guess: confirm it against something of known size before trusting it."""
    if h > w:  # portrait: phones and tablets
        if 1000 <= w < 1400:
            return 3
        if w >= 700:
            return 2
        return 1
    return 2 if w >= 2400 else 1


def natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def quant_hist(img):
    small = img[::2, ::2]
    q = (small >> 4).astype(np.int32)
    idx = (q[..., 2] << 8) | (q[..., 1] << 4) | q[..., 0]
    cnt = np.bincount(idx.ravel(), minlength=4096)
    top = np.argsort(cnt)[::-1][:6]
    tot = cnt.sum()
    out = []
    for t in top:
        if cnt[t] == 0:
            break
        mean = small[idx == t].mean(axis=0)
        out.append(["#%02x%02x%02x" % (int(round(mean[2])), int(round(mean[1])), int(round(mean[0]))), round(float(cnt[t] / tot), 4)])
    return out


def metrics_chunk(args):
    paths, prev_path = args
    res = []
    prev = cv2.imread(prev_path) if prev_path else None
    for p in paths:
        img = cv2.imread(p)
        rec = {"f": int(os.path.basename(p)[2:7])}
        if prev is not None and prev.shape == img.shape:
            d = cv2.absdiff(img, prev).max(axis=2)
            rec["mad"] = round(float(d.mean()), 3)
            ch = d > 12
            rec["chg"] = round(float(ch.mean()), 4)
            if ch.any():
                ys, xs = np.where(ch)
                rec["bbox"] = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
        else:
            rec["mad"] = 0.0
            rec["chg"] = 0.0
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        rec["sat"] = round(float(hsv[..., 1].mean()), 1)
        rec["val"] = round(float(hsv[..., 2].mean()), 1)
        rec["pal"] = quant_hist(img)
        res.append(rec)
        prev = img
    return res


def sheet_layout(tw_src, th_src):
    """Thumb size and grid for sheets that stay readable: about 1900 px on the long side."""
    tw = 160 if th_src > tw_src else 320
    th = max(1, int(round(tw * th_src / tw_src)))
    cols = max(2, 1920 // tw)
    rows = max(1, min(8, 1880 // (th + 16)))
    return tw, th, cols, rows


def make_sheets(wk, idx, prefix, cols, rows, tw, th):
    per = cols * rows
    lab = 16
    outs = []
    for s in range(0, len(idx), per):
        part = idx[s:s + per]
        sheet = np.full((rows * (th + lab), cols * tw, 3), BG, np.uint8)
        for k, f in enumerate(part):
            img = wk.thumb(f)
            if img is None:
                continue
            h, w = img.shape[:2]
            r = min(tw / w, th / h)
            nw, nh = max(1, int(w * r)), max(1, int(h * r))
            img = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
            row, col = divmod(k, cols)
            y = row * (th + lab) + lab + (th - nh) // 2
            x = col * tw + (tw - nw) // 2
            sheet[y:y + nh, x:x + nw] = img
            cv2.putText(sheet, wk.label(f), (col * tw + 2, row * (th + lab) + 12), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 255, 255), 1, cv2.LINE_AA)
        p = "%s_%05d_%05d.jpg" % (prefix, part[0], part[-1])
        cv2.imwrite(p, sheet, [cv2.IMWRITE_JPEG_QUALITY, 82])
        outs.append(p)
    return outs


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        die("%s failed: %s" % (cmd[0], r.stderr.strip()[-400:]))
    return r.stdout


def cmd_ingest(a):
    W = a.work
    for d in ("frames", "full", "dense", "overview", "scenes", "tmp"):
        os.makedirs(os.path.join(W, d), exist_ok=True)
    if glob.glob(os.path.join(W, "full", "f_*")):
        die("'%s' already holds frames. Use a new work folder, or delete this one first." % W)
    srcs = a.source
    is_video = len(srcs) == 1 and os.path.isfile(srcs[0]) and os.path.splitext(srcs[0])[1].lower() in VIDEO_EXT
    meta = {"source": [os.path.basename(s) for s in srcs]}
    if is_video:
        for tool in ("ffmpeg", "ffprobe"):
            if not shutil.which(tool):
                die("%s is needed for video (macOS: brew install ffmpeg)" % tool)
        v = srcs[0]
        run(["ffmpeg", "-v", "error", "-i", v, "-fps_mode", "passthrough", "-q:v", "2", "-start_number", "0", os.path.join(W, "full", "f_%05d.jpg")])
        n = len(glob.glob(os.path.join(W, "full", "f_*.jpg")))
        if n == 0:
            die("no frames decoded from " + v)
        h, w = cv2.imread(os.path.join(W, "full", "f_00000.jpg")).shape[:2]
        sc = a.scale or guess_scale(w, h)
        pw, ph = w / sc, h / sc
        tw = int(min(pw, 480))
        th = int(round(tw * h / w))
        run(["ffmpeg", "-v", "error", "-i", v, "-fps_mode", "passthrough", "-vf", "scale=%d:%d:flags=area" % (tw, th), "-q:v", "3", "-start_number", "0", os.path.join(W, "frames", "f_%05d.jpg")])
        pts = sorted(float(x) for x in run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", v]).split() if x.replace(".", "", 1).replace("-", "", 1).isdigit())
        if len(pts) < n:  # containers without per-packet times
            fps_guess = 30.0
            pts = pts + [(pts[-1] if pts else 0) + (i + 1) / fps_guess for i in range(n - len(pts))]
        pts = pts[:n]
        fps = (n - 1) / (pts[-1] - pts[0]) if n > 1 and pts[-1] > pts[0] else 0
        meta.update(kind="video", width=w, height=h, scale=sc, frames=n, fps=round(fps, 3), thumb_pt=round(pw / tw, 4), duration=round(pts[-1] - pts[0], 3))
        open(os.path.join(W, "pts.txt"), "w").write("\n".join("%.6f" % t for t in pts) + "\n")
        json.dump(meta, open(os.path.join(W, "meta.json"), "w"), indent=1)
        paths = sorted(glob.glob(os.path.join(W, "frames", "f_*.jpg")))
        jobs_n = min(12, os.cpu_count() or 4)
        size = (len(paths) + jobs_n - 1) // jobs_n
        jobs = [(paths[i:i + size], paths[i - 1] if i > 0 else None) for i in range(0, len(paths), size)]
        with ProcessPoolExecutor(jobs_n) as ex:
            recs = [r for part in ex.map(metrics_chunk, jobs) for r in part]
        json.dump(recs, open(os.path.join(W, "metrics.json"), "w"))
        wk = Work(W)
        stw, sth, cols, rows = sheet_layout(tw, th)
        step = max(1, int(round(fps))) if fps else 30
        ov = make_sheets(wk, list(range(0, n, step)), os.path.join(W, "overview", "ov"), cols, rows, stw, sth)
        dn = make_sheets(wk, list(range(n)), os.path.join(W, "dense", "s"), cols, rows, stw, sth)
        print("video: %d frames, %.2f fps, %.1f s, %dx%d px = %gx%g pt at scale %g%s" % (n, fps, meta["duration"], w, h, pw, ph, sc, "" if a.scale else " (scale GUESSED: check it, re-ingest with --scale if wrong)"))
        print("overview: %d sheets (1 frame per second) in %s/overview" % (len(ov), W))
        print("dense:    %d sheets (EVERY frame, %d per sheet) in %s/dense" % (len(dn), cols * rows, W))
        print("next: read the overview sheets, run `events`, then follow references/video.md")
        return
    files = []
    for s in srcs:
        if os.path.isdir(s):
            files += sorted((os.path.join(s, f) for f in os.listdir(s) if os.path.splitext(f)[1].lower() in IMAGE_EXT), key=natural)
        elif os.path.splitext(s)[1].lower() in IMAGE_EXT:
            files.append(s)
        else:
            die("cannot read '%s'. Give one video, or images, or a folder of images. Convert PDF pages and HEIC to PNG first." % s)
    if not files:
        die("no images found")
    names, first = [], None
    for i, f in enumerate(files):
        im = cv2.imread(f, cv2.IMREAD_COLOR)
        if im is None:
            die("cannot decode " + f)
        if first is None:
            first = im.shape[:2]
        cv2.imwrite(os.path.join(W, "full", "f_%05d.png" % i), im)
        names.append(os.path.basename(f))
    h, w = first
    sc = a.scale or guess_scale(w, h)
    for i in range(len(files)):
        im = cv2.imread(os.path.join(W, "full", "f_%05d.png" % i))
        ih, iw = im.shape[:2]
        tw = int(min(iw / sc, 480))
        cv2.imwrite(os.path.join(W, "frames", "f_%05d.jpg" % i), cv2.resize(im, (tw, max(1, int(round(tw * ih / iw)))), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 90])
    if a.fps:   # an image sequence (for example screenshots of a rebuild at fixed times): treat it as video
        tw0 = cv2.imread(os.path.join(W, "frames", "f_00000.jpg")).shape[1]
        meta.update(kind="video", width=w, height=h, scale=sc, frames=len(files), fps=a.fps, thumb_pt=round(w / sc / tw0, 4), duration=round((len(files) - 1) / a.fps, 3))
        open(os.path.join(W, "pts.txt"), "w").write("\n".join("%.6f" % (i / a.fps) for i in range(len(files))) + "\n")
        json.dump(meta, open(os.path.join(W, "meta.json"), "w"), indent=1)
        paths = sorted(glob.glob(os.path.join(W, "frames", "f_*.jpg")))
        json.dump(metrics_chunk((paths, None)), open(os.path.join(W, "metrics.json"), "w"))
        print("sequence: %d frames at %g fps, %dx%d px = %gx%g pt at scale %g. Frames are numbered in name order." % (len(files), a.fps, w, h, w / sc, h / sc, sc))
        return
    meta.update(kind="stills", width=w, height=h, scale=sc, frames=len(files), fps=0, names=names)
    open(os.path.join(W, "pts.txt"), "w").write("\n".join(str(i) for i in range(len(files))) + "\n")
    json.dump(meta, open(os.path.join(W, "meta.json"), "w"), indent=1)
    wk = Work(W)
    t0 = wk.thumb(0)
    stw, sth, cols, rows = sheet_layout(t0.shape[1], t0.shape[0])
    ov = make_sheets(wk, list(range(len(files))), os.path.join(W, "overview", "ov"), cols, rows, stw, sth)
    print("stills: %d images, first is %dx%d px = %gx%g pt at scale %g%s" % (len(files), w, h, w / sc, h / sc, sc, "" if a.scale else " (scale GUESSED: check it, re-ingest with --scale if wrong)"))
    for i, nm in enumerate(names):
        print("  frame %d = %s" % (i, nm))
    print("overview: %s" % ", ".join(ov))
    print("next: follow references/stills.md")


# ---------------------------------------------------------------- looking

def cmd_sheet(a):
    wk = Work(a.work)
    t0 = wk.thumb(a.start)
    stw, sth, cols, rows = sheet_layout(t0.shape[1], t0.shape[0])
    if a.thumb:
        sth = int(round(a.thumb * sth / stw))
        stw = a.thumb
    prefix = a.out or wk.tmp("sheet")
    for p in make_sheets(wk, list(range(a.start, min(a.end, wk.n - 1) + 1, a.step)), prefix, a.cols or cols, a.rows or rows, stw, sth):
        print(p)


def parse_frames(spec, wk):
    out = []
    for part in spec.split(","):
        if "-" in part:
            lo, hi = part.split("-")
            out += list(range(int(lo), int(hi) + 1))
        else:
            out.append(int(part))
    return out


def cmd_zoom(a):
    wk = Work(a.work)
    tiles = []
    for f in parse_frames(a.frames, wk):
        img = wk.img(f, a.box or None)
        if not a.bare:
            img = cv2.copyMakeBorder(img, 28, 0, 0, 6, cv2.BORDER_CONSTANT, value=(BG, BG, BG))
            cv2.putText(img, "f%d" % f, (4, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
        tiles.append(img)
    mh = max(t.shape[0] for t in tiles)
    tiles = [cv2.copyMakeBorder(t, 0, mh - t.shape[0], 0, 0, cv2.BORDER_CONSTANT, value=(BG, BG, BG)) for t in tiles]
    sheet = np.hstack(tiles)
    m = max(sheet.shape[:2])
    if m > 4000 and not a.bare:
        s = 4000 / m
        sheet = cv2.resize(sheet, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    save(a.out, sheet, 92)
    print(a.out, "%dx%d px" % (sheet.shape[1], sheet.shape[0]))


def cmd_strip(a):
    wk = Work(a.work)
    fr = list(range(a.start, a.end + 1, a.step))
    w = int(round(a.w * wk.sc))
    tw = max(60, min(w, 1900 // a.cols))
    tiles = []
    for f in fr:
        img = wk.img(f, (a.x, a.y, a.w, a.h))
        img = cv2.resize(img, (tw, max(1, int(img.shape[0] * tw / img.shape[1]))), interpolation=cv2.INTER_AREA)
        img = cv2.copyMakeBorder(img, 14, 0, 0, 2, cv2.BORDER_CONSTANT, value=(BG, BG, BG))
        cv2.putText(img, str(f), (2, 11), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(img)
    rows = []
    for i in range(0, len(tiles), a.cols):
        r = tiles[i:i + a.cols]
        while len(r) < a.cols:
            r.append(np.full_like(tiles[0], BG))
        rows.append(np.hstack(r))
    sheet = np.vstack(rows)
    save(a.out, sheet, 88)
    print(a.out, "%dx%d px" % (sheet.shape[1], sheet.shape[0]), len(fr), "frames")


# ---------------------------------------------------------------- colour

def hx(b, g, r):
    return "#%02X%02X%02X" % (int(round(r)), int(round(g)), int(round(b)))


def cmd_px(a):
    wk = Work(a.work)
    img = wk.img(a.frame)
    v = a.xy
    if len(v) % 2:
        die("px needs x y pairs")
    print("point  pixel  3x3-mean   (use the pixel on lossless stills; the mean on video, where compression moves single pixels)")
    for i in range(0, len(v), 2):
        x, y = int(v[i] * wk.sc), int(v[i + 1] * wk.sc)
        if not (0 <= y < img.shape[0] and 0 <= x < img.shape[1]):
            die("(%g,%g) is outside the frame" % (v[i], v[i + 1]))
        p = img[max(0, y - 1):y + 2, max(0, x - 1):x + 2].reshape(-1, 3).mean(0)
        note = "" if np.abs(img[y, x].astype(float) - p).max() < 6 else "   <- differ: on an edge or thin stroke, move the point"
        print("(%g,%g) %s %s%s" % (v[i], v[i + 1], hx(*img[y, x]), hx(*p), note))


def cmd_box(a):
    """Exact box, fill and corner radius of the flat shape under a point."""
    wk = Work(a.work)
    img = wk.img(a.frame)
    sc = wk.sc
    x, y = int(a.x * sc), int(a.y * sc)
    if not (0 <= y < img.shape[0] and 0 <= x < img.shape[1]):
        die("point is outside the frame")
    mask = np.zeros((img.shape[0] + 2, img.shape[1] + 2), np.uint8)
    cv2.floodFill(img.copy(), mask, (x, y), 0, (a.tol,) * 3, (a.tol,) * 3, 4 | cv2.FLOODFILL_FIXED_RANGE | cv2.FLOODFILL_MASK_ONLY | (255 << 8))
    m = mask[1:-1, 1:-1] > 0
    ys, xs = np.where(m)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    w, h = x1 - x0 + 1, y1 - y0 + 1
    fill = img[m].reshape(-1, 3)
    med = np.median(fill, axis=0)
    # corner radius: walk each corner's diagonal until it meets the shape. A round corner of radius r starts 0.293 r in.
    radii = []
    for cx, cy, dx, dy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        k = 0
        while k < min(w, h) // 2 and not m[cy + dy * k, cx + dx * k]:
            k += 1
        radii.append(k / 0.2929)
    half = min(w, h) / 2
    r = min(float(np.median(radii)), half) / sc
    shape = "square corners" if r < 0.75 else ("full pill / circle" if half - r * sc <= max(0.12 * half, 2.0) else "radius ~%.0f pt (good to about 1 pt)" % r)
    cover = m.sum() / float(w * h)
    print("box  x %.1f  y %.1f  w %.1f  h %.1f pt   fill %s   %s" % (x0 / sc, y0 / sc, w / sc, h / sc, hx(*med), shape))
    print("corner radius tl,tr,bl,br: %s pt; the fill covers %.0f%% of the box%s" % (", ".join("%.1f" % (min(q, half) / sc) for q in radii), 100 * cover, " (text or other content sits inside it)" if cover < 0.93 else ""))
    if x0 == 0 or y0 == 0 or x1 == img.shape[1] - 1 or y1 == img.shape[0] - 1:
        print("note: the fill reaches the frame edge. This is probably the background, or --tol %g is letting the fill leak; lower it." % a.tol)


def cmd_text(a):
    """Metrics of ONE line of text inside a region: ink box, cap height, x-height, colour, estimated size."""
    wk = Work(a.work)
    sc = wk.sc
    im = wk.img(a.frame, (a.x, a.y, a.w, a.h)).astype(np.float32)
    bg = np.median(im.reshape(-1, 3), axis=0)
    d = np.abs(im - bg).max(axis=2)
    if d.max() < 12:
        die("nothing but background in that region")
    ink = d > (a.thr if a.thr else 0.5 * d.max())
    rows = ink.sum(axis=1).astype(float)
    cols = ink.sum(axis=0)
    ys = np.where(rows > 0)[0]
    xs = np.where(cols > 0)[0]
    top, bottom = ys[0], ys[-1]
    body = np.sort(rows[top:bottom + 1])[::-1]
    level = float(np.median(body[:max(1, len(body) // 2)]))       # typical ink per row inside the x-height band
    strong = np.where(rows >= 0.45 * level)[0]
    base = strong[-1]                                             # last dense row: the baseline (descenders hang below)
    xrows = np.where(rows >= 0.8 * level)[0]
    xtop = xrows[0]
    cap = (base - top + 1 - 1) / sc                               # minus about one source pixel of anti-aliasing
    xh = (base - xtop + 1 - 1) / sc
    core = im[d >= 0.92 * d.max()].reshape(-1, 3).mean(0)
    runs = np.split(xs, np.where(np.diff(xs) > max(1, int(0.12 * (base - top + 1))))[0] + 1)
    print("ink box   x %.1f  y %.1f  w %.1f  h %.1f pt   (%d glyph runs)" % (a.x + xs[0] / sc, a.y + top / sc, (xs[-1] - xs[0] + 1) / sc, (bottom - top + 1) / sc, len(runs)))
    print("baseline  y %.1f pt%s" % (a.y + (base + 1) / sc, "   descender %.1f pt" % ((bottom - base) / sc) if bottom - base > 1 else ""))
    print("tallest letters (cap or ascender height)  %.1f pt" % cap)
    if xh < cap * 0.93:
        print("x-height  %.1f pt   ratio %.2f" % (xh, xh / cap))
    else:
        print("x-height  not separable (all capitals or figures, or too few lowercase letters)")
    print("colour    %s (core of the strokes)   on %s" % (hx(*core), hx(*bg)))
    print("font size ~%.0f pt if the tallest letters are capitals (cap height / 0.70; 0.66 to 0.74 across common sans faces)" % (cap / 0.70))
    print("These are estimates from one line. Confirm the size by setting the same words in the candidate font and comparing widths.")


def cmd_pal(a):
    wk = Work(a.work)
    img = wk.img(a.frame, a.box or None)
    px = img.reshape(-1, 3).astype(np.float32)
    px = px[np.random.RandomState(0).choice(len(px), min(len(px), 60000), replace=False)]
    k = min(a.k, len(np.unique(px, axis=0)))
    _, lab, cen = cv2.kmeans(px, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5), 3, cv2.KMEANS_PP_CENTERS)
    cnt = np.bincount(lab.ravel(), minlength=k)
    for i in np.argsort(cnt)[::-1]:
        print("%s %5.1f%%" % (hx(*cen[i]), 100 * cnt[i] / len(px)))


# ---------------------------------------------------------------- motion

def need_video(wk):
    if not wk.video:
        die("this command needs a video; the work folder holds stills")


def change_series(wk, region):
    """Per-frame change numbers: the whole frame (precomputed) or one region (computed now from the thumbnails)."""
    if not region:
        return json.load(open(os.path.join(wk.path, "metrics.json")))
    k = wk.meta.get("thumb_pt", 1)
    x, y, w, h = [int(round(v / k)) for v in region]
    out, prev = [], None
    for f in range(wk.n):
        img = wk.thumb(f)[y:y + h, x:x + w]
        rec = {"f": f, "mad": 0.0, "chg": 0.0}
        if prev is not None:
            d = cv2.absdiff(img, prev).max(axis=2)
            ch = d > 12
            rec["mad"] = round(float(d.mean()), 3)
            rec["chg"] = round(float(ch.mean()), 4)
            if ch.any():
                ys, xs = np.where(ch)
                rec["bbox"] = [x + int(xs.min()), y + int(ys.min()), x + int(xs.max()), y + int(ys.max())]
        out.append(rec)
        prev = img
    return out


def cmd_motion(a):
    wk = Work(a.work)
    need_video(wk)
    k = wk.meta.get("thumb_pt", 1)
    m = change_series(wk, a.region)
    print("frame time mad chg% bbox_pt(x0,y0,x1,y1)   (mad near 0 = still; a one-frame spike = cut)")
    for r in m[a.start:a.end + 1]:
        bb = ",".join("%g" % round(v * k, 1) for v in r["bbox"]) if "bbox" in r else "-"
        print(r["f"], "%.3f" % wk.pts[r["f"]], r["mad"], "%.1f%%" % (100 * r["chg"]), bb)


def cmd_events(a):
    wk = Work(a.work)
    need_video(wk)
    k = wk.meta.get("thumb_pt", 1)
    m = change_series(wk, a.region)
    mads = sorted(r["mad"] for r in m)
    floor = mads[len(mads) // 5]
    thr = a.thr if a.thr is not None else max(0.008, 2.5 * floor)
    bursts, cur = [], None
    for r in m:
        if r["mad"] > thr:
            if cur and r["f"] - cur["b"] <= a.gap + 1:
                cur["b"] = r["f"]
            else:
                cur = {"a": r["f"], "b": r["f"], "peak": 0, "chg": 0, "bb": None}
                bursts.append(cur)
            cur["peak"] = max(cur["peak"], r["mad"])
            cur["chg"] = max(cur["chg"], r["chg"])
            if "bbox" in r:
                b = r["bbox"]
                cur["bb"] = b if cur["bb"] is None else [min(cur["bb"][0], b[0]), min(cur["bb"][1], b[1]), max(cur["bb"][2], b[2]), max(cur["bb"][3], b[3])]
    flick = [b for b in bursts if b["a"] == b["b"] and b["chg"] < 0.5]
    bursts = [b for b in bursts if not (b["a"] == b["b"] and b["chg"] < 0.5)]
    moving = sum(b["b"] - b["a"] + 1 for b in bursts)
    print("threshold %.2f (%s; quietest fifth of frames changes by %.2f)%s" % (thr, "given" if a.thr is not None else "auto", floor, " in region %s" % a.region if a.region else ""))
    print("%d bursts of motion covering %d of %d frames (%.0f%%)." % (len(bursts), moving, wk.n, 100 * moving / max(1, wk.n)))
    if flick:
        gaps = sorted(q["a"] - p["a"] for p, q in zip(flick, flick[1:]))
        every = (", about every %d frames: a stepped loop such as grain or a sprite" % gaps[len(gaps) // 2]) if gaps else ""
        print("%d one-frame flickers left out of the list%s." % (len(flick), every))
    if floor > 0.25:
        print("The reference never sits fully still (ambient motion: grain, looping art, video). Bursts are relative to that floor;\nuse --region x y w h to isolate an element, and rely on the dense sheets for what the numbers blur together.")
    print("frames        time_s          n    ms     peak  area%  bbox_pt            note")
    for b in bursts:
        n = b["b"] - b["a"] + 1
        ms = 1000 * (wk.pts[b["b"]] - wk.pts[max(0, b["a"] - 1)])
        note = "cut?" if n <= 2 and b["chg"] > 0.5 else ("whole screen" if b["chg"] > 0.6 else "")
        bb = ",".join("%g" % round(v * k) for v in b["bb"]) if b["bb"] else "-"
        print("%5d-%-5d  %7.2f-%-7.2f %4d %6.0f %6.1f %5.0f  %-18s %s" % (b["a"], b["b"], wk.pts[b["a"]], wk.pts[b["b"]], n, ms, b["peak"], 100 * b["chg"], bb, note))


PRESETS = [
    ("linear", (0, 0, 1, 1)), ("ease", (0.25, 0.1, 0.25, 1)), ("ease-in", (0.42, 0, 1, 1)),
    ("ease-out", (0, 0, 0.58, 1)), ("ease-in-out", (0.42, 0, 0.58, 1)),
    ("standard (0.4,0,0.2,1)", (0.4, 0, 0.2, 1)), ("emphasized (0.2,0,0,1)", (0.2, 0, 0, 1)),
    ("expo-out (0.16,1,0.3,1)", (0.16, 1, 0.3, 1)), ("back-out (0.34,1.56,0.64,1)", (0.34, 1.56, 0.64, 1)),
]
_S = np.linspace(0, 1, 201)


def bez(c, t):
    x1, y1, x2, y2 = c
    x = 3 * (1 - _S) ** 2 * _S * x1 + 3 * (1 - _S) * _S ** 2 * x2 + _S ** 3
    y = 3 * (1 - _S) ** 2 * _S * y1 + 3 * (1 - _S) * _S ** 2 * y2 + _S ** 3
    return np.interp(t, x, y)


def rmse(c, t, p):
    return float(np.sqrt(np.mean((bez(c, t) - p) ** 2)))


def coarse(t, p):
    """Best cubic-bezier on a 0.1 grid, all control points at once."""
    g1 = np.round(np.arange(0, 1.0001, 0.1), 2)
    g2 = np.round(np.arange(-0.5, 1.6001, 0.1), 2)
    Y1, Y2 = [m.ravel() for m in np.meshgrid(g2, g2, indexing="ij")]
    best, be = None, 9
    for x1 in g1:
        for x2 in g1:
            x = 3 * (1 - _S) ** 2 * _S * x1 + 3 * (1 - _S) * _S ** 2 * x2 + _S ** 3
            sv = np.interp(t, x, _S)
            y = np.outer(Y1, 3 * (1 - sv) ** 2 * sv) + np.outer(Y2, 3 * (1 - sv) * sv ** 2) + sv ** 3
            e = np.sqrt(((y - p) ** 2).mean(axis=1))
            i = int(e.argmin())
            if e[i] < be:
                best, be = [float(x1), float(Y1[i]), float(x2), float(Y2[i])], float(e[i])
    return best, be


def search(t, p):
    """Best cubic-bezier for progress p at normalised times t: coarse grid, then refine."""
    best, be = coarse(t, p)
    for step in (0.05, 0.02, 0.01):
        improved = True
        while improved:
            improved = False
            for i in range(4):
                for d in (-step, step):
                    c = list(best)
                    c[i] = round(c[i] + d, 3)
                    if i in (0, 2) and not 0 <= c[i] <= 1:
                        continue
                    e = rmse(c, t, p)
                    if e < be - 1e-6:
                        best, be, improved = c, e, True
    return best, be


def fit_curve(vals, times):
    """vals: one value per frame across a move. Trims the still ends, normalises, fits a cubic-bezier."""
    v = np.asarray(vals, float)
    tt = np.asarray(times, float)
    rough = v[-1] - v[0]
    v0 = v[0] if abs(v[1] - v[0]) > 0.02 * abs(rough) else float(np.mean(v[:2]))   # average the ends only where they are still
    v1 = v[-1] if abs(v[-1] - v[-2]) > 0.02 * abs(rough) else float(np.mean(v[-2:]))
    span = v1 - v0
    if abs(span) < 1e-6:
        print("fit: the value does not change between the first and last frames (%.2f). Pick a range that covers the whole move." % v0)
        return
    full = (v - v0) / span
    k = max(2, len(full) // 10)
    noise = float(min(np.std(full[:k]), np.std(full[-k:])))  # the quieter end: the other may already be moving
    tol = min(0.03, max(0.004, 3 * noise))
    moving = np.where(np.abs(full) > tol)[0]
    a = max(0, moving[0] - 1) if len(moving) else 0
    settled = np.where(np.abs(full - 1) > tol)[0]
    b = min(len(full) - 1, settled[-1] + 1) if len(settled) else len(full) - 1
    if b - a < 2:
        print("fit: the move takes %d frame(s); too short to fit. Treat it as a cut or a 1-2 frame snap." % (b - a))
        return
    p, t_abs = full[a:b + 1], tt[a:b + 1]
    dur = t_abs[-1] - t_abs[0]
    t = (t_abs - t_abs[0]) / dur
    best, be = search(t, p)
    if rmse((0, 0, 1, 1), t, p) <= be + 0.003:
        best, be = [0, 0, 1, 1], rmse((0, 0, 1, 1), t, p)  # indistinguishable from linear: say linear
    best = [c + 0.0 for c in best]
    over = float(p.max() - 1)
    print("move: frames +%d..+%d of the range, %d frames, %.0f ms, value %.2f -> %.2f (travel %.2f)" % (a, b, b - a, 1000 * dur, v0, v1, v1 - v0))
    print("best fit: %s   rmse %.3f   (settle tolerance %.1f%% of the travel)" % ("linear" if best == [0, 0, 1, 1] else "cubic-bezier(%g, %g, %g, %g)" % tuple(best), be, 100 * tol))
    if be > 0.12:
        print("POOR FIT: this series is not one clean move (noise, two moves in the range, or the wrong column). Narrow the frame range,\n  tighten the region, or track a different column before trusting any curve from it.")
    if over > 0.03:
        print("overshoot: %.0f%% past the end value, then settles. This is a spring or back-out; a bezier only approximates it." % (100 * over))
    print("named curves at this duration (rmse; under ~0.03 is within measurement noise, so prefer the simpler curve):")
    for name, c in sorted(PRESETS, key=lambda q: rmse(q[1], t, p))[:6]:
        print("  %-28s %.3f" % (name, rmse(c, t, p)))
    # A decelerating curve's last stretch moves less than the measurement can see, so longer durations can fit as well.
    alts = []
    for mult in (1.25, 1.5, 2.0):
        d2 = dur * mult
        keep = (tt >= t_abs[0]) & (tt <= t_abs[0] + d2 + 1e-9)
        if tt[-1] < t_abs[0] + d2 - 1e-9 or keep.sum() < 4:
            continue
        c2, e2 = search((tt[keep] - t_abs[0]) / d2, full[keep])
        if e2 <= max(be * 1.5, be + 0.004):
            alts.append((d2, c2, e2))
    if alts:
        print("equally good fits with a longer duration (the slow end of a move is smaller than the measurement can see):")
        for d2, c2, e2 in alts:
            print("  %.0f ms  cubic-bezier(%g, %g, %g, %g)   rmse %.3f" % (1000 * d2, *c2, e2))
        print("  So read the duration as 'at least %.0f ms'. Prefer the value that agrees with other moves in the reference or with code;\n  failing that, use the shortest, since it reproduces what is visible." % (1000 * dur))
    if rmse((0, 0, 1, 1), t, p) < 0.03:
        mid = (full > 0.1) & (full < 0.9)
        if mid.sum() >= 3:
            k1, k0 = np.polyfit(tt[mid], full[mid], 1)
            print("linear move: extending the straight middle gives %.0f ms, starting %.0f ms into the range (the trim above cuts a little off each end of a linear move)" % (1000 / k1, 1000 * (-k0 / k1 - tt[0])))
    else:
        cands = []
        d0 = np.ceil(dur / 0.05 - 1e-6) * 0.05
        for d2 in np.arange(d0, 2 * dur + 0.051, 0.05)[:10]:
            keep = (tt >= t_abs[0]) & (tt <= t_abs[0] + d2 + 1e-9)
            if keep.sum() >= 4:
                c2, e2 = coarse(np.clip((tt[keep] - t_abs[0]) / d2, 0, 1), full[keep])
                cands.append((e2, d2, c2))
        cands = [c for c in sorted(cands)[:3] if c[0] <= be + 0.015]
        if cands:
            print("round candidates (curves on a 0.1 grid at durations in 50 ms steps), best first:")
            for e2, d2, c2 in cands:
                print("  %.0f ms  cubic-bezier(%g, %g, %g, %g)   rmse %.3f" % (1000 * d2, *[q + 0.0 for q in c2], e2))
    print("progress by frame: " + " ".join("%.2f" % q for q in p))
    print("note: the true start falls somewhere inside one frame, so a duration is good to about one frame either way.")


NAMED = {"linear": (0, 0, 1, 1), "ease": (0.25, 0.1, 0.25, 1), "ease-in": (0.42, 0, 1, 1), "ease-out": (0, 0, 0.58, 1), "ease-in-out": (0.42, 0, 0.58, 1)}


def test_declared(a):
    """Does a curve and duration you already know (from code) explain these samples? The start time is searched, since it falls inside a frame."""
    nums = re.findall(r"-?\d*\.?\d+", a.declared)
    c = NAMED.get(a.declared.strip()) or (tuple(float(n) for n in nums) if len(nums) == 4 else None)
    if c is None or not a.dur:
        die('--declared takes "cubic-bezier(x1, y1, x2, y2)" or linear/ease/ease-in/ease-out/ease-in-out, together with --dur <ms>')
    v = np.asarray(a.values, float)
    if a.times and len(a.times) != len(v):
        die("--times needs one time (ms) per value: got %d times for %d values" % (len(a.times), len(v)))
    t = np.asarray(a.times, float) if a.times else np.arange(len(v)) * 1000.0 / (a.fps or 60.0)
    v0 = v[0] if a.frm is None else a.frm
    v1 = v[-1] if a.to is None else a.to
    if abs(v1 - v0) < 1e-9:
        die("the first and last values are equal; pass --from and --to (the resting values before and after the move)")
    p = (v - v0) / (v1 - v0)

    def best(curve, dur):
        starts = np.arange(t[0] - dur, t[-1], 1.0)
        errs = [float(np.sqrt(np.mean((bez(curve, np.clip((t - s) / dur, 0, 1)) - p) ** 2))) for s in starts]
        i = int(np.argmin(errs))
        return errs[i], float(starts[i])
    e, s = best(c, a.dur)
    print("declared: %s over %g ms   best start %+.0f ms from the first sample   rmse %.4f on a 0..1 scale (%d samples)" % (a.declared.strip(), a.dur, s - t[0], e, len(v)))
    print("  under ~0.01 the samples follow the declared curve; above ~0.03 something else is driving this value.")
    print("for scale, the same samples against other curves at this duration:")
    for name in ("linear", "ease-out", "ease-in-out"):
        if NAMED[name] != c:
            print("  %-12s rmse %.4f" % (name, best(NAMED[name], a.dur)[0]))
    for mult in (0.8, 1.25):
        print("  same curve at %g ms: rmse %.4f" % (a.dur * mult, best(c, a.dur * mult)[0]))


def cmd_fit(a):
    if a.declared:
        return test_declared(a)
    fps = a.fps or 60.0
    if a.times and len(a.times) != len(a.values):
        die("--times needs one time (ms) per value: got %d times for %d values" % (len(a.times), len(a.values)))
    times = [t / 1000.0 for t in a.times] if a.times else [i / fps for i in range(len(a.values))]
    step = (times[-1] - times[0]) / max(1, len(times) - 1)
    vals = list(a.values) + [a.values[-1]] * len(a.values)   # assume it stays at its end value afterwards
    fit_curve(vals, times + [times[-1] + step * (i + 1) for i in range(len(a.values))])


def cmd_track(a):
    wk = Work(a.work)
    cols = {"luma": [], "ink": [], "x0": [], "y0": [], "x1": [], "y1": [], "cx": [], "cy": [], "w": [], "h": []}
    print("frame time luma ink% bbox(x0,y0,x1,y1) centroid(cx,cy) size(w,h) inkcolour     (points; ink = pixels unlike the region's median colour)")
    x, y, sc = a.x, a.y, wk.sc
    for f in range(a.start, a.end + 1):
        im = wk.img(f, (a.x, a.y, a.w, a.h)).astype(np.float32)
        med = np.median(im.reshape(-1, 3), axis=0)
        m = np.abs(im - med).max(axis=2) > a.thr
        luma = float((0.114 * im[..., 0] + 0.587 * im[..., 1] + 0.299 * im[..., 2]).mean())
        cols["luma"].append(luma)
        cols["ink"].append(100 * float(m.mean()))
        if m.sum() > 4:
            ys, xs = np.where(m)
            c = im[m].mean(0)
            vals = dict(x0=x + xs.min() / sc, y0=y + ys.min() / sc, x1=x + xs.max() / sc, y1=y + ys.max() / sc, cx=x + xs.mean() / sc, cy=y + ys.mean() / sc)
            vals["w"], vals["h"] = vals["x1"] - vals["x0"], vals["y1"] - vals["y0"]
            s = "%.1f,%.1f,%.1f,%.1f  %.1f,%.1f  %.1f,%.1f  %s" % (vals["x0"], vals["y0"], vals["x1"], vals["y1"], vals["cx"], vals["cy"], vals["w"], vals["h"], hx(*c))
        else:
            vals = {k: None for k in ("x0", "y0", "x1", "y1", "cx", "cy", "w", "h")}
            s = "-"
        for k2, v2 in vals.items():
            cols[k2].append(v2)
        print("%d %.3f %.1f %.2f %s" % (f, wk.pts[f], luma, cols["ink"][-1], s))
    if a.fit:
        series = cols[a.fit]
        known = [v for v in series if v is not None]
        if len(known) < 3:
            die("not enough frames with a value for '%s' to fit" % a.fit)
        filled, last = [], (0.0 if a.fit in ("w", "h") else known[0])
        for v in series:
            last = (0.0 if a.fit in ("w", "h") else last) if v is None else v
            filled.append(last)
        if a.fit in ("x0", "y0", "x1", "y1", "cx", "cy", "w", "h"):
            lo = {"x0": a.x, "x1": a.x, "cx": a.x, "w": a.x, "y0": a.y, "y1": a.y, "cy": a.y, "h": a.y}[a.fit]
            hi = lo + (a.w if a.fit in ("x0", "x1", "cx", "w") else a.h)
            edge = "x" if a.fit in ("x0", "x1", "cx", "w") else "y"
            touch = [f for f, (p0, p1) in zip(range(a.start, a.end + 1), zip(cols[edge + "0"], cols[edge + "1"])) if p0 is not None and (p0 - lo < 1.0 / sc + 1e-6 or hi - p1 < 1.5 / sc + 1e-6)]
            if len(touch) > 2 and len(touch) < 0.9 * len(series):
                print("\nWARNING: on %d frames (first %d) the tracked shape touches the edge of the region, so part of the move is probably outside it.\n  Enlarge the region along the direction of travel and run again; the fit below is not trustworthy until then." % (len(touch), touch[0]))
        print("\nfit of '%s':" % a.fit)
        fit_curve(filled, wk.pts[a.start:a.end + 1])


def cmd_follow(a):
    """Offset and opacity of an element on every frame, by matching its settled look. Handles slide + fade from nothing."""
    wk = Work(a.work)
    sc = wk.sc
    rest = a.end if a.rest is None else a.rest
    before = a.start if a.before is None else a.before
    X, Y, Wd, Hd = [int(round(v * sc)) for v in (a.x, a.y, a.w, a.h)]
    ds = 2 if Wd * Hd > 200000 else 1

    def gray(f):
        return cv2.imread(wk.full(f), cv2.IMREAD_COLOR).astype(np.float32).sum(axis=2)

    def crop(img, s):
        dx, dy = (s, 0) if a.axis == "x" else (0, s)
        x0, y0 = X + dx, Y + dy
        if x0 < 0 or y0 < 0 or x0 + Wd > img.shape[1] or y0 + Hd > img.shape[0]:
            return None
        return img[y0:y0 + Hd:ds, x0:x0 + Wd:ds]

    R, B = gray(rest), gray(before)
    D = crop(R, 0) - crop(B, 0)                       # what the element adds to the picture when settled
    DD = float((D * D).sum())
    if np.abs(D).mean() < 1.0:
        die("frames %d (settled) and %d (before) look the same in that region. Pass --rest and --before: a frame with the element at rest, and one without it." % (rest, before))
    mx = int(round(a.max * sc))

    def score(F, s):
        Fs, Bs = crop(F, s), crop(B, s)
        if Fs is None:
            return None
        E = Fs - Bs
        al = float((E * D).sum()) / DD
        return float(((E - al * D) ** 2).sum()), al

    offs, alphas = [], []
    print("frame time offset_pt opacity      (offset along %s from the settled position; '-' where the element is too faint to place)" % a.axis)
    for f in range(a.start, a.end + 1):
        F = gray(f)
        cand = {s: score(F, s) for s in range(-mx, mx + 1, 4)}
        cand = {s: v for s, v in cand.items() if v}
        s0 = min(cand, key=lambda q: cand[q][0])
        fine = {s: score(F, s) for s in range(s0 - 4, s0 + 5)}
        fine = {s: v for s, v in fine.items() if v}
        s1 = min(fine, key=lambda q: fine[q][0])
        al = fine[s1][1]
        sub = 0.0
        if s1 - 1 in fine and s1 + 1 in fine:
            l, c, r = fine[s1 - 1][0], fine[s1][0], fine[s1 + 1][0]
            if l - 2 * c + r > 1e-9:
                sub = 0.5 * (l - r) / (l - 2 * c + r)
        off = (s1 + sub) / sc if al > 0.04 else None
        offs.append(off)
        alphas.append(min(1.0, max(0.0, al)))
        print("%d %.3f %s %.3f" % (f, wk.pts[f], "-" if off is None else "%.2f" % off, alphas[-1]))
    pairs = [(o, al) for o, al in zip(offs, alphas) if o is not None and 0.08 < al < 0.9 and abs(o) > 0.3]
    travel = None
    if len(pairs) >= 4:
        ratio = np.array([o / (1 - al) for o, al in pairs])
        if np.std(ratio) < 0.12 * abs(np.median(ratio)):
            travel = float(np.median(ratio))
            print("\noffset / (1 - opacity) holds at about %.0f pt across %d frames: position and fade share one curve, and the full travel is about %.0f pt\n  (the first part of the move is invisible because the element is still transparent; this estimate tends to read a few percent short)." % (travel, len(pairs), abs(travel)))
        else:
            print("\nposition and opacity do not share one curve (offset / (1 - opacity) varies from %.1f to %.1f): fit them separately." % (ratio.min(), ratio.max()))
    known = [o for o in offs if o is not None]
    moved = max(known) - min(known) if known else 0
    if a.fit == "opacity" or (a.fit is None and moved < 1.0):
        print("\nfit of opacity:")
        fit_curve(alphas, wk.pts[a.start:a.end + 1])
    if a.fit == "offset" or (a.fit is None and moved >= 1.0):
        first = travel if travel is not None else (known[0] if known else 0)
        filled, last = [], first
        for o, al in zip(offs, alphas):
            last = (travel * (1 - al) if travel is not None else last) if o is None else o
            filled.append(last)
        print("\nfit of offset%s:" % (" (invisible frames filled from the opacity)" if travel is not None else ""))
        fit_curve(filled, wk.pts[a.start:a.end + 1])


# ---------------------------------------------------------------- verify

def load_spec(spec, wk_path):
    """f:<frame>[:x,y,w,h] from the work folder, or an image path, optionally path:x,y,w,h[@scale] (points, scale = px per pt)."""
    m = re.fullmatch(r"f:(\d+)(?::([\d.,\s]+))?", spec)
    if m:
        wk = Work(wk_path)
        box = [float(v) for v in m.group(2).split(",")] if m.group(2) else None
        return wk.img(int(m.group(1)), box)
    m = re.fullmatch(r"(.+\.(?:png|jpe?g|webp)):([\d.,\s]+)(?:@([\d.]+))?", spec, re.I)
    path = m.group(1) if m else spec
    im = cv2.imread(path, cv2.IMREAD_COLOR)
    if im is None:
        die("cannot read " + path)
    if m:
        mp = os.path.join(wk_path, "meta.json")
        sc = float(m.group(3)) if m.group(3) else (float(json.load(open(mp))["scale"]) if os.path.exists(mp) else 1.0)
        x, y, w, h = [int(round(float(v) * sc)) for v in m.group(2).split(",")]
        im = im[y:y + h, x:x + w]
        if im.size == 0:
            die("crop is outside " + path)
    return im


def cmd_compare(a):
    A, B = load_spec(a.a, a.work), load_spec(a.b, a.work)
    ra, rb = A.shape[1] / A.shape[0], B.shape[1] / B.shape[0]
    if abs(ra - rb) / ra > 0.03:
        print("warning: aspect ratios differ (%.3f vs %.3f); crop both to the same region for a fair comparison" % (ra, rb))
    B = cv2.resize(B, (A.shape[1], A.shape[0]), interpolation=cv2.INTER_AREA)
    diff = cv2.absdiff(A, B)
    blend = cv2.addWeighted(A, 0.5, B, 0.5, 0)
    panels = []
    for name, im in (("A", A), ("B", B), ("50/50", blend), ("difference x3", np.clip(diff.astype(np.int32) * 3, 0, 255).astype(np.uint8))):
        im = cv2.copyMakeBorder(im, 26, 0, 0, 6, cv2.BORDER_CONSTANT, value=(BG, BG, BG))
        cv2.putText(im, name, (4, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
        panels.append(im)
    sheet = np.hstack(panels)
    m = max(sheet.shape[:2])
    if m > 4000:
        sheet = cv2.resize(sheet, None, fx=4000 / m, fy=4000 / m, interpolation=cv2.INTER_AREA)
    save(a.out, sheet, 90)
    print(a.out, "mean difference %.1f of 255 (edges and text never match exactly; look at the picture, not only the number)" % float(diff.mean()))


def main():
    ap = argparse.ArgumentParser(prog="dl", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-w", "--work", default=os.environ.get("DL_WORK", "./work"), help="work folder (default ./work or $DL_WORK)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ingest"); p.add_argument("source", nargs="+"); p.add_argument("--scale", type=float); p.add_argument("--fps", type=float, help="images are a frame sequence at this rate"); p.set_defaults(fn=cmd_ingest)
    p = sub.add_parser("sheet"); p.add_argument("start", type=int); p.add_argument("end", type=int); p.add_argument("step", type=int)
    p.add_argument("--cols", type=int); p.add_argument("--rows", type=int); p.add_argument("--thumb", type=int); p.add_argument("--out"); p.set_defaults(fn=cmd_sheet)
    p = sub.add_parser("zoom"); p.add_argument("out"); p.add_argument("frames"); p.add_argument("box", nargs="*", type=float); p.add_argument("--bare", action="store_true"); p.set_defaults(fn=cmd_zoom)
    p = sub.add_parser("strip"); p.add_argument("out")
    for n in ("start", "end", "step"):
        p.add_argument(n, type=int)
    for n in ("x", "y", "w", "h"):
        p.add_argument(n, type=float)
    p.add_argument("--cols", type=int, default=12); p.set_defaults(fn=cmd_strip)
    p = sub.add_parser("track"); p.add_argument("start", type=int); p.add_argument("end", type=int)
    for n in ("x", "y", "w", "h"):
        p.add_argument(n, type=float)
    p.add_argument("--thr", type=float, default=40); p.add_argument("--fit", choices=["luma", "ink", "x0", "y0", "x1", "y1", "cx", "cy", "w", "h"]); p.set_defaults(fn=cmd_track)
    p = sub.add_parser("follow"); p.add_argument("start", type=int); p.add_argument("end", type=int)
    for n in ("x", "y", "w", "h"):
        p.add_argument(n, type=float)
    p.add_argument("--rest", type=int); p.add_argument("--before", type=int); p.add_argument("--axis", choices=["x", "y"], default="y")
    p.add_argument("--max", type=float, default=80); p.add_argument("--fit", choices=["offset", "opacity"]); p.set_defaults(fn=cmd_follow)
    p = sub.add_parser("fit"); p.add_argument("values", nargs="+", type=float); p.add_argument("--fps", type=float)
    p.add_argument("--declared", help='test a known curve instead of fitting one: "cubic-bezier(0.2, 0.9, 0.3, 1)" or a CSS keyword; needs --dur')
    p.add_argument("--dur", type=float, help="declared duration in ms"); p.add_argument("--times", nargs="+", type=float, help="time of each value in ms (default: evenly spaced at --fps)")
    p.add_argument("--from", dest="frm", type=float, help="resting value before the move"); p.add_argument("--to", type=float, help="resting value after it"); p.set_defaults(fn=cmd_fit)
    p = sub.add_parser("px"); p.add_argument("frame", type=int); p.add_argument("xy", nargs="+", type=float); p.set_defaults(fn=cmd_px)
    p = sub.add_parser("box"); p.add_argument("frame", type=int); p.add_argument("x", type=float); p.add_argument("y", type=float); p.add_argument("--tol", type=float, default=6); p.set_defaults(fn=cmd_box)
    p = sub.add_parser("text"); p.add_argument("frame", type=int)
    for n in ("x", "y", "w", "h"):
        p.add_argument(n, type=float)
    p.add_argument("--thr", type=float); p.set_defaults(fn=cmd_text)
    p = sub.add_parser("pal"); p.add_argument("frame", type=int); p.add_argument("box", nargs="*", type=float); p.add_argument("--k", type=int, default=8); p.set_defaults(fn=cmd_pal)
    p = sub.add_parser("motion"); p.add_argument("start", type=int); p.add_argument("end", type=int); p.add_argument("--region", nargs=4, type=float); p.set_defaults(fn=cmd_motion)
    p = sub.add_parser("events"); p.add_argument("--thr", type=float); p.add_argument("--gap", type=int, default=2); p.add_argument("--region", nargs=4, type=float); p.set_defaults(fn=cmd_events)
    p = sub.add_parser("compare"); p.add_argument("out"); p.add_argument("a"); p.add_argument("b"); p.set_defaults(fn=cmd_compare)
    a = ap.parse_args()
    if getattr(a, "box", None) and len(a.box) != 4:
        die("a crop is four numbers: x y w h (points)")
    a.fn(a)


if __name__ == "__main__":
    main()
