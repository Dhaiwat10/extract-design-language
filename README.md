# extract-design-language

A Claude skill that takes apart a visual reference and turns it into a design system you can build new work with.

Give Claude a screen recording, a live website, a few screenshots or a PDF, and ask what makes it look the way it does. The skill makes Claude measure instead of guess: colours sampled from flat areas, sizes in points, type by cap height, motion tracked frame by frame and fitted to a curve. The result is values plus the rules for using them.

It grew out of [a frame-by-frame study of Spotify Wrapped 2026](https://github.com/Dhaiwat10/spotify-wrapped-design-language) and packages that method so it works on any reference.

## What you get

Depending on how deep you ask it to go:

| Depth | For | Output |
|---|---|---|
| **Read** | "What's the design language of these screens?" | A short answer: the rules, palette, type, spacing, and a small `tokens.json` |
| **System** | "Give me a design system I can reuse" | `tokens.json` and `tokens.css`, a brand book that opens with the rules, rebuilt components, a specimen page, and a new page built only from the system |
| **Study** | "Every frame, every scene" | All of the above, plus a storyboard and a full motion spec |

Every token carries a usage rule: where it is used, where it is not, and what it was measured from. Estimates are marked as estimates.

## Sources it handles

- **Video and screen recordings:** every frame laid out on contact sheets, bursts of motion found automatically, entrances and fades followed at sub-pixel precision and fitted to a cubic-bezier.
- **Live websites:** computed styles harvested in the page, declared values checked against what actually renders, script-driven motion sampled frame by frame.
- **Screenshots, images, PDFs:** exact boxes, fills, corner radii and type metrics from the pixels. No motion is invented from stills.

## Install

**Claude Code:** copy the skill folder into your skills directory.

```bash
cp -R skills/extract-design-language ~/.claude/skills/
```

**Claude apps:** zip `skills/extract-design-language` (or use a packaged `.skill` file) and add it as a skill in Claude's settings.

Then share a reference and ask, for example: *"Extract the design language of this recording into a design system. The motion matters as much as the look."*

## Requirements

- [`uv`](https://docs.astral.sh/uv/), or Python 3 with `numpy` and `opencv-python-headless` (the `scripts/dl` wrapper sets up either)
- `ffmpeg` and `ffprobe`, for video
- Chrome, Chromium, Edge or Brave, for screenshots of rebuilt pages (`scripts/shoot.py`)

Everything runs on your machine. The scripts send nothing anywhere.

## What is in the skill

```
skills/extract-design-language/
  SKILL.md              the method: pick a depth, collect, measure, find rules, build, verify, hand over
  references/           one guide per source (video, website, stills), plus motion, output format, publishing
  scripts/
    dl                  frames, contact sheets, zoom, box, text, colour, events, follow, track, fit, compare
    shoot.py            headless screenshots of a rebuilt page at exact moments of its animation
    site_probe.js       computed styles of a loaded page, ranked by use
    motion_probe.js     an element's opacity, position and size on every frame, in the page
    css_stats.py        a site's stylesheets tallied, without a browser
    tokens_to_css.py    tokens.json to CSS custom properties and type classes
    build_specimen.py   tokens.json to a page that shows the whole system
    check_strings.py    finds source text or personal data that leaked into the deliverable
  assets/               token template, specimen template, brief for splitting a long video across reviewers
  evals/                three test cases, two with known answers
```

## How well it works

Tested once per case, so read these as indications, not statistics.

| Case | With the skill | Without |
|---|---|---|
| 3-second synthetic recording with known values | 13 of 13 checks | 9 of 13 |
| Three synthetic screenshots, quick read | 6 of 6 checks | not run |
| A live website | full system built, read by hand | not run |
| A 12-second real screen recording | full system built, read by hand | not run |

On the synthetic recording the skill recovered the true entrance (500 ms on `cubic-bezier(0.2, 0.9, 0.3, 1)`); without it the same model read 430 ms on a different curve. The skill run cost about 15% more tokens and time. The other baseline misses were about form: no usage rules, no rules-first brand book, no specimen.

Not yet tested: the path that splits a long video across several reviewers, and whether the skill's description triggers reliably.

## What it leaves out, on purpose

The skill extracts a language to build new work in. It does not copy the product. Logos, artwork, photos, original copy and proprietary fonts stay out of everything it writes; previews use invented content and open stand-in fonts. It credits the source by name as an unofficial study, keeps personal data from recordings in a local `evidence/` folder, and asks before anything is published. `references/publishing.md` has the detail.

## Licence

[MIT](LICENSE). The licence covers the skill itself. It gives no rights to any reference you point the skill at.
