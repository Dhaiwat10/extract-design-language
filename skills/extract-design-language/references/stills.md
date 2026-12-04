# Screenshots, images, PDFs, decks

Stills give you layout, colour, type and imagery, and nothing about motion or states you were not shown. Say that in the hand-over instead of inventing motion values.

## Ingest

```bash
bash <skill>/scripts/dl -w work ingest shot1.png shot2.png      # or a folder
```

Each image becomes a numbered frame (the command prints which is which), so `zoom`, `px`, `pal` and `compare` work the same as for video. One overview sheet shows them all.

- **PDF or slides:** render pages to PNG first (`pdftoppm -r 144 -png file.pdf page`, or the session's PDF tooling), then ingest the PNGs. At 144 dpi the scale is 2 (a point is 1/72 inch).
- **HEIC, or anything OpenCV cannot read:** convert to PNG first (`sips -s format png in.heic --out out.png` on macOS).
- **Scale:** a phone screenshot is usually 3, a Retina desktop screenshot 2, a standard one 1. A photo of a screen, a cropped image or a marketing render has no reliable scale: use 1, measure in proportions (the heading is 1.6 times the body size, the gutter is a twelfth of the width), and say the absolute values are relative.
- **Mixed sizes:** ingest each device or size class into its own work folder so one scale applies to all its frames.

## Read everything first

Look at the overview, then `zoom` each image whole. With a small set, the risk is over-reading one screen: a value seen once is an observation, a value seen on every screen is a token. Sort what you see into:

- **Templates:** which screens share a layout.
- **Constants:** what is the same everywhere (background, margins, the button).
- **Roles:** where each colour and type size appears, and where it never does.

## Measure

| What | How |
|---|---|
| Layout | `box <frame> x y` on each filled shape gives its exact x, y, width, height, fill and corner radius from one point inside it. For things without a fill (a text block, an icon), `zoom` and read positions, or `text`. Then work out margins, gutters and the gaps between elements, and look for the base unit they share. |
| Colour | `pal <frame>` for the palette by share of area; `px <frame> x y` for a point. `px` prints the pixel itself and the mean of the 3x3 around it: on a lossless PNG use the pixel, and if the two differ you are on an edge or a thin stroke, so move the point. `text` reports a text colour from the core of the strokes, which is more reliable than sampling a letter by hand. |
| Gradients | `px` along the gradient at even steps; record the stops and the direction. |
| Type | `text <frame> x y w h` around ONE line gives baseline, cap height, x-height, ratio, colour and a size estimate. Size is roughly cap height divided by 0.70 for most sans faces. Confirm it by setting the same words in your candidate font (a small HTML page, shot with `scripts/shoot.py`) and comparing the width of the line. |
| Radii, strokes, shadows | `box` reports the radius, and whether a shape is a full pill. For strokes and shadows, zoom to a corner at full resolution and sample with `px` across the edge: offset, blur extent, colour at its darkest. No change across the edge means no border and no shadow, which is itself a finding. |
| Texture | Zoom to 100% on a background. Grain, noise, blur and banding only show at full size. |

Then compare the screens with each other. What is in exactly the same place on every screen? What is present on some and missing on others (a progress bar that disappears on the last step)? Does anything repeat that looks unintended (a label that is left-anchored and only looks centred at one length)? These differences are often the most informative findings; report them as observations.

## One screenshot

A single image supports a **Read**, not a system. Deliver the rules you can see, the palette, the type description with a stand-in, the proportions, and a short token file, and be clear about how much is inferred from one example. Offer to go further if they can share more screens or the live thing.

## Motion and states

If the user wants motion from stills, the honest answer is that there is none to measure. Offer one of: a screen recording of the same thing, the live URL, or motion values proposed by you and labelled as your suggestion, chosen to suit the visual language (a crisp, flat interface suggests short, non-bouncy curves), not as measurements.
