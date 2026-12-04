# Video, screen recordings, GIFs

A recording shows what code cannot: what is actually on screen, in what order, and how it moves. It is also large. The method is to make every frame visible cheaply (contact sheets), then spend effort only where measuring is needed.

## 1. Ingest

```bash
bash <skill>/scripts/dl -w work ingest /path/to/recording.mp4
```

Use the original file at its native resolution and frame rate; do not re-encode it first. This writes:

| Path | What |
|---|---|
| `work/meta.json` | Size, scale, frame count, fps |
| `work/full/f_00000.jpg …` | Every frame at full resolution. Read these through `zoom`, not directly: they are too big |
| `work/frames/` | Every frame at point size, used for sheets and motion numbers |
| `work/pts.txt` | Timestamp of each frame |
| `work/overview/` | Contact sheets at one frame per second |
| `work/dense/` | Contact sheets holding **every** frame, about 60 per sheet, each labelled `frame time` |
| `work/metrics.json` | Per-frame change numbers, read by `events` and `motion` |

Check the reported scale (see SKILL.md); with no status bar to measure, check that box edges land on whole points and the frame is a real device size. Disk use is roughly 250 KB per frame at phone resolution; a four-minute 60 fps recording is about 3 GB.

## 2. Survey

1. Read every overview sheet. List the scenes: a scene is one screen or one distinct state. Note what recurs (the same layout with different content is one template).
2. Run `dl -w work events`. It lists every burst of motion with start and end frames, duration and where on screen it happened. If the reference never sits still (grain, looping backgrounds, video), it says so; then use `events --region x y w h` on the text band or a specific element to find entrances inside the ambient motion.
3. Note what is not part of the design: status bar, recording indicator, browser chrome, a visible cursor or finger.

Now you know the size of the job. Tell the user the scene count and frame count if a full study is going to be long.

## 3. Read every frame

The dense sheets are the frame-by-frame pass. Read them in order. On each sheet you are looking for: where a scene starts and ends, every range where something animates, and anything that appears for only a few frames (flashes, intermediate states, one-frame cuts).

- **System depth:** read every dense sheet that covers a burst from `events` and at least one settled stretch of each scene. Read the rest at a coarser step (`dl sheet <start> <end> 4`).
- **Study depth:** read every dense sheet, no exceptions. When the user said every frame, this is what they asked for.

For a recording longer than about 2,000 frames, split the work (next section).

Then for each scene:

1. Pick one to three fully settled frames and `zoom` them. Measure layout: every element's x, y, width, height, the margins, the gaps.
2. Measure each filled shape with `box` (exact box, fill, corner radius) and each line of type with `text` (baseline, cap height, x-height, colour); line pitch is the difference between two baselines. Sample other colours with `px` on flat areas of a full-opacity frame.
3. For each animation, follow `references/motion.md`.
4. Zoom into backgrounds and textures at full resolution. Grain, blur, gradients and glows are invisible at thumbnail size and are often the most distinctive part.

## 4. Splitting a long recording

One reviewer cannot hold 14,000 frames. Cut the recording into segments of 1,000 to 1,500 frames, on scene boundaries where you can, with 10 to 20 frames of overlap so no transition falls in a gap. Give each segment to a subagent:

1. Copy `assets/reviewer-brief.md` and fill in the bracketed parts once for this recording (what it is, frame size, frame count, what is not part of the design, the path to the skill and the work folder).
2. Give each reviewer its segment name, its frame range, and the list of its dense sheets.
3. Each writes `work/scenes/<SEG>.md` in the brief's format and replies only with the path, its scene list and what it could not determine.

Run them in parallel. Their reports are measurements made by someone who did not see the whole thing, so:

- **Merge by consensus.** Collect every value for the same thing across segments (the body text size, the entrance duration). Where they agree, that is the token. Where they differ by more than measurement noise, go back to the frames yourself and re-measure; do not average.
- **Look for what no single segment could see:** a template that recurs across segments, a colour theme that changes by chapter, a timing constant that appears everywhere.
- **Distrust curves.** Reviewers describe easing in words. Fit the important ones yourself with `track --fit`.

Write the merged values, with their sources and the disagreements you resolved, to `evidence/merge-notes.md`. That file is what the tokens are built from.

## 5. What to carry forward

Besides tokens and components, a recording gives you two things other sources do not:

- **A storyboard**: every scene in order with its frame range and template. It lets anyone trace a number back to the frames it came from. Describe personal content generically.
- **A motion spec**: the entrance order, staggers, durations and fitted curves, written as rules (see `references/motion.md`).
