# Measuring motion

Motion is the part of a design language most often guessed, and guesses are usually wrong: a curve that looks like "ease-out" by eye can be three quite different curves, and the difference is what makes a rebuild feel like the original or not. The method is always the same: find the move, see it, put numbers on it, fit a curve to the numbers.

## 1. Find every move

```bash
bash <skill>/scripts/dl -w work events
bash <skill>/scripts/dl -w work events --region 20 380 362 120     # only this area, in points
```

`events` lists each burst of change with its frames, duration and where it happened. A one or two frame burst over most of the screen is a cut. If the reference has ambient motion (grain, a looping background, video), whole-frame numbers blur together: use `--region` around the text block or component you care about. The dense contact sheets remain the ground truth; `events` tells you where to look, it does not replace looking.

## 2. See it

```bash
bash <skill>/scripts/dl -w work strip work/tmp/enter.jpg 100 140 1 20 380 362 120
```

A filmstrip of one region across consecutive frames. Read it to answer: what property changes (position, opacity, scale, blur, colour, a mask, a number), in which direction, does anything move before or after it, does it overshoot.

## 3. Put numbers on it

Two commands. Use `follow` for an element that slides, fades, or both; use `track` for things that change size or shape.

```bash
bash <skill>/scripts/dl -w work follow 100 160 24 300 342 220          # region = the element's box where it comes to rest
bash <skill>/scripts/dl -w work track 68 168 20 56 350 12 --fit w      # a bar growing
```

**`follow`** compares every frame with the element's settled look (the last frame of the range, or `--rest F`) and with a frame where it is absent (the first, or `--before F`). For each frame it reports the element's offset from rest, to a fraction of a point, and its opacity. That matters because the most common entrance is a slide plus a fade from nothing, and there the first part of the move is invisible: an edge tracker starts late and reads the travel short. `follow` checks whether position and opacity share one curve; if they do, it recovers the full travel from the two together and fits the curve. Give it the box the element occupies at rest (`dl box` finds it), `--axis x` for sideways moves, and `--max` if it travels more than 80 pt.

**`track`** prints, for every frame, the region's brightness, how much of it is "ink" (pixels unlike the region's background), the ink's bounding box, centre and size, and its colour. Choose the column that carries the change:

| The element… | Region | Fit column |
|---|---|---|
| grows or shrinks (a bar, a line, a mask) | its full extent | `w` or `h` |
| is a small mark that moves (a dot, an icon) | its whole path, with margin | `cx` or `cy` |
| only changes brightness or colour | tight around it | `luma` |
| wipes or reveals | the revealed area | `ink` |

Getting a clean series:

- Make the frame range a little longer than the move at both ends.
- The region must contain the whole move. If the tool warns that the shape touches the region's edge, enlarge the region and run again; a clipped move gives a confident, wrong fit.
- The region must not be mostly the element: ink is whatever differs from the region's most common colour, so a card filling its region reads as background. For large elements use `follow`, or track a small high-contrast feature inside them.
- If the element is close in colour to its background, lower `--thr` (default 40) until `ink` picks it up; if something brighter shares the region, raise it.
- Track shapes, not text. Text snaps to whole pixels while boxes move smoothly.

## 4. Read the fit

`--fit` trims the still frames at each end, normalises the series to 0..1 and reports:

- **The move:** which frames, how many, how many milliseconds, from what value to what value. Distance is the difference of the values.
- **Best fit:** a `cubic-bezier(x1, y1, x2, y2)` and its error (rmse, on a 0..1 scale).
- **Named curves** with their errors, for comparison.
- **Round candidates:** the best curves with one-decimal control points at durations in 50 ms steps. Designers pick round numbers, so when one of these fits as well as the raw best fit, it is almost certainly the original value.
- **Linear moves:** a line giving the duration found by extending the straight middle of the move, which is more accurate than the trimmed duration for anything linear.

How to decide:

- An error under about 0.03 is within measurement noise. If a named curve or a rounder set of numbers is that close, use it: `cubic-bezier(0.3, 0.95, 0.85, 1)` fitted on one element and `(0.32, 0.94, 0.8, 1)` on another are the same curve. One curve reused everywhere is a finding; ten nearly equal curves are noise.
- **Poor fit** (the tool says so above 0.12) means the series is not one clean move. Usually the region caught something else, the range holds two moves, or the wrong column was fitted. Fix the measurement; do not keep the curve.
- **Overshoot** (the value passes its end and comes back) is a spring or a back-out. Record how far past (percent of the distance) and how many times it crosses. A bezier with y2 above 1 covers a single overshoot; more than one oscillation needs a spring, and you should say so.
- **Longer durations that fit equally well.** A decelerating move covers its last few percent very slowly, in steps smaller than a pixel, so the visible move ends before the real one does. The tool lists longer durations whose curves fit as well. Read the first duration as "at least", then choose: the value that agrees with code or with the same move elsewhere in the reference; or the one that matches a second property of the same element (a fade tracked with `luma` is continuous and shows the tail better than a position does); or, with nothing else to go on, the shortest, because it reproduces what is visible. Say which you chose.
- **Use other moves to settle it.** Evidence that picks one candidate over another: the same move fitted elsewhere in the reference; a later move that starts exactly when this one would end at one of the candidate durations; the stagger between siblings (usually a round number).
- A duration is good to about one frame either way, because the true start falls inside a frame. At 60 fps that is 17 ms: 383 ms and 400 ms are the same measurement. Durations across a system usually cluster; find the clusters and name them.
- Fit the same kind of move in three or more places before calling it a token.

`dl fit v0 v1 v2 … --fps 60` fits a list of numbers you already have (for example a count-up's displayed values, read off the frames). If the samples are not evenly spaced (dropped frames, samples taken in a browser), give each one's time in ms with `--times`. `follow` and `track` already use each frame's real timestamp from `pts.txt`.

Cases the two commands do not cover directly:

- **An element entering on a page that is itself moving.** Two moves are added together. Measure the page's move first (`follow` or `track` on something that only rides the page: an edge, a fixed header). Then measure the element from the frame the page lands, or subtract the page's offset frame by frame. Report them as two moves with their own curves and the delay between them.
- **A rise that starts invisible.** When an element fades in as it moves, its first frames cannot be seen, so the visible travel is shorter than the real one. `follow` prints the full travel when offset divided by (1 − opacity) holds steady; use that, and say it was solved, not seen.
- **A change in place** (a colour morph, a cross-fade, a highlight). `follow --max 0 --fit opacity` on the region: ignore the offset column and read opacity as progress from the `--before` look to the `--rest` look.
- **A counting number.** There is no reader for digits. Make an enlarged `strip` of the number across the frames, read the value on each frame, and give the list to `dl fit`. Look for legs and rests: a count that pauses at milestones is several moves, each fitted on its own range.

## 5. What to record besides curves

- **Authored or user-driven.** A drag follows the finger and has no curve; the settle after release does. A page that advances on a tap: the transition is authored, the moment is not.
- **Order and stagger.** Which element enters first, the delay between siblings (frames between their start frames, times the frame time), and whether exits mirror entrances or are faster.
- **What each property does.** "Text rises 24 pt and fades in over 650 ms; the fade finishes first" is a rule. Record from and to values, not only the duration.
- **Transitions between screens.** What the outgoing and incoming screens each do, the direction, the duration, whether anything is shared across the change.
- **Loops and idle motion.** Period, amplitude, whether it is smooth or stepped (grain that re-rolls every 5 frames is 12 per second).
- **Counting numbers.** Start, end, duration, how the increments are spread (fit the displayed values), and anything that changes at thresholds.
- **What never happens.** Nothing bounces; nothing rotates; nothing moves sideways. These absences define the feel as much as the curves do.

## 6. Turn it into tokens and rules

- `duration` tokens: one per cluster, named for its job (`dur-enter`, `dur-push`), with the usage rule saying what uses it.
- `easing` tokens: one per distinct curve, with the evidence in its usage ("fitted on 6 entrances; 82% of the way at 333 ms").
- `distance` tokens if travel distances repeat (entrance rise, stagger offset).
- Rules in the brand book: the entrance recipe, the stagger, what leaves how, what loops, and the nevers.

## 7. Verify

Build the animation with your tokens, then measure your build the same way you measured the reference:

```bash
python3 <skill>/scripts/shoot.py rebuild.html shots/ --size 390x844 --scale 2 --fps 60 --duration 3
bash <skill>/scripts/dl -w rebuild ingest shots/ --scale 2 --fps 60
bash <skill>/scripts/dl -w rebuild follow 25 75 24 300 342 220        # same command, same region as on the original
```

`shoot.py` loads the page once per frame with `?t=<ms>` in a headless browser; the page freezes itself at that time using the few lines of script that `shoot.py --help` prints. Then put the two per-frame series next to each other: at each frame the rebuilt element's offset should be within about half a point of the original's, its opacity within a few percent, a width within a point. Compare those numbers, not the fitted curves: two fits of the same motion can come out as different beziers. Report the largest difference you found.

A curve that matches the numbers but feels different on screen usually has a missed second property (a fade under the slide, a scale) or the wrong start time relative to its siblings.

## Websites

CSS transitions and keyframe animations are declared in code, so they are exact: `site_probe.js` returns them under `motion` and `css_stats.py report` lists durations, easings and keyframes. Use those values directly and note which components use which. What code does not show is motion driven by JavaScript (scroll-linked effects, animation libraries, counters) and the choreography between elements. Sample those in the page with `scripts/motion_probe.js`, then test the curve you expect with `dl fit <values> --times <times> --declared "…" --dur <ms>`, which searches the start time for you; `references/website.md` has the steps. A free fit of in-page samples can be thrown off by a start that falls between frames, so when code gives you a candidate, test it before trusting a fitted one. Canvas and WebGL need a screen recording, measured as above.

## Stills

There is no motion in stills. Do not invent measurements; see `references/stills.md`.
