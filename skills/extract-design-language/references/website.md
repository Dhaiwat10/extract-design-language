# Live websites and URLs

A website gives you its values exactly, in its CSS. What the CSS does not tell you is which of its thousand declarations make up the look, how the page moves when used, and what the rules are. So read the code for numbers and look at the rendered page for everything else.

Use whichever of these you have, best first.

## A. With a browser tool (preferred)

Any tool that can load a page, run JavaScript in it and take screenshots works: a built-in browser pane, a browser extension, Playwright.

1. **Load and look.** Open the URL at a desktop width (about 1440) and take screenshots top to bottom. Then a phone width (about 390). Dismiss cookie banners by declining. Note what the page is made of: sections, repeated blocks, the components that carry the look.
2. **Probe.** Paste the whole of `scripts/site_probe.js` into the tool's JavaScript runner. It returns what the page computes, ranked by how often each value is used:

   | Section | Gives you |
   |---|---|
   | `colour` | Text colours, backgrounds by count and by area, borders, gradients |
   | `type` | Families, every distinct size/line-height/weight/tracking combination with a sample, headings, loaded font faces |
   | `space` | Padding and margin values, gaps, max widths, grid templates |
   | `shape` | Radii, shadows, border widths, blur and blend effects |
   | `motion` | Transitions, durations, easings, animations, keyframes, what is running now |
   | `components` | Distinct button, input and link styles with counts |
   | `states` | Hover, focus, active and disabled rules from the stylesheets |
   | `breakpoints`, `variables` | Media queries and every custom property |

   If the tool truncates the result, read one section at a time: `JSON.stringify(window.__dl.type)`. The page cannot write to your disk, so save what the tool returns into `work/` yourself (`work/probe-1440.json`) before moving on. Probe again at the phone width, and on one or two other page types (a listing, a detail page, a form), since a home page alone overstates marketing styles.
3. **Use the page.** Hover the buttons and links, focus an input, open the menu, a dropdown, a dialog, scroll past sticky elements and scroll-triggered sections. Screenshot each state.
4. **Motion.** The probe's `motion` section gives declared durations and curves, which are exact for CSS transitions and keyframes. For everything else, paste `scripts/motion_probe.js` and measure the running page:
   - `__dlAnimations('.selector')` lists the CSS and Web Animations on an element with their real keyframes, duration, delay and easing.
   - `await __dlSample('.selector', 1500, () => trigger())` records the element's opacity, translate, scale, box and (for counters) its number on every frame, starting before the trigger. This catches motion driven by JavaScript and animation libraries, which no stylesheet declares.
   - Then test what you think the curve is against the samples: `dl fit <values> --times <times> --declared "cubic-bezier(…)" --dur 650`. It searches the start time and prints the error; under about 0.01 the declaration is what runs. With no candidate, `dl fit <values>` fits one. Do this even for declared curves on the moves that matter: it proves which declaration wins.

   Canvas and WebGL have no element to sample: record the screen (or ask the user to) and treat that with `references/video.md`.
5. **Measure what is rendered.** Element sizes and positions come from the page (`getBoundingClientRect`), in CSS pixels, which are already points. To measure from screenshots instead, `dl ingest` them (see `references/stills.md`), one work folder per batch (`-w work/ref-390`), since a work folder holds one set of frames at one scale.
6. **Check declared against rendered.** A value in a stylesheet is a claim; the computed style is the fact. For each value you take from code, read it back from an element that should carry it. Rules lose the cascade (declared before the rule they meant to override, lower specificity, a media query that never matches), and the page then shows something its authors did not intend. Where the two disagree, record both, say which one the system follows and why; these are often the most useful findings.

### Browser tool habits

- **Check the screenshot's real size.** Some tools return a wide viewport scaled down and a narrow one at 2x. Scale is image width divided by viewport width; work it out for every batch and do not assume.
- **A hidden or background page is throttled.** Timers slow down and animation frames stop, so a screenshot after a fixed wait can land mid-entrance. Wait inside the page (`await new Promise(r => setTimeout(r, 1200))` in the JavaScript runner), keep the page visible while sampling motion, and use `scripts/shoot.py` for anything that must be exact.
- **Loading a script from your machine into an https page is blocked.** Paste the probe's text instead.

## B. Without a browser

```bash
python3 <skill>/scripts/css_stats.py fetch https://example.com css/
python3 <skill>/scripts/css_stats.py report css/ > css/report.txt
```

`fetch` downloads the page and every stylesheet it links; `report` tallies custom properties, colours, type, spacing, radii, shadows, durations, easings, keyframes, breakpoints and font faces. Custom properties are the best find: a site that defines `--color-…`, `--space-…`, `--radius-…` has already written half its token file, with names.

The report counts declarations, not use. A framework's stylesheet declares hundreds of values the page never shows. Without a rendering you cannot tell which matter, so say so, mark the system as unverified against the rendered page, and ask the user for screenshots if the result will be built on. If `fetch` finds no CSS, the site styles itself with JavaScript and needs a browser.

## What to look for on a site

- **The token layer that already exists.** Prefer the site's own variable names and scale steps to ones you invent; note where the page breaks its own scale.
- **The type system.** Real font names are in `fontFaces` / the font-face list. Record them, with the weights and widths actually loaded. A commercial font is not yours to redistribute: name it, and specify an open stand-in for anything you build.
- **Spacing rhythm.** The probe's spacing tally usually collapses to a base unit (4 or 8) and a short scale. Section padding and container max-width define the page's proportions more than any colour.
- **States.** Hover, focus, pressed, disabled, selected. A design language includes how things respond; many extractions capture only the resting state.
- **Responsive behaviour.** What changes at each breakpoint: columns, type sizes, what disappears.
- **Dark and light.** Check `prefers-color-scheme` rules and any theme attribute; probe each theme.

## Access and limits

- **Verifying a rebuild of a site:** render your component at the same width, then compare element rectangles and computed styles between the reference and the rebuild, value by value. That works even when your content is invented, where a picture comparison would not. Use `dl compare` on crops for what has no text: fields, gradients, shapes.
- Only read pages the user can legitimately see. Do not sign in on their behalf or work around a paywall or bot check; if a page needs their login, ask them to open it or to send screenshots.
- A logged-in page shows personal data. The probe returns short text samples; keep them in `evidence/`, and use invented content in anything you build.
- Fetch politely: the page and its stylesheets once. This is a study of one site's design, not a crawl.
