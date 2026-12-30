# The look of the screens

A reviewer compares two documents and signs their name to the answer. So the pages are quiet, the evidence is the
brightest thing on them, and only the outcome looks like a stamp. The values are in `web/src/styles/base.css`, and
`web/src/styles/scale.test.ts` fails when a style leaves the scale.

**Color.** Each color has one job. Blue is for links and what is selected. Red, amber and green are for not met, can't
verify and met, always with a word and a shape beside them. Yellow marks quoted words and nothing else. Dark mode changes
the values, not the jobs. Document pages stay white.

**Type.** The serif is for names, headings and the spec's own words. Everything else uses the system's plain face.
Weights are 400, 600 and 700.

| Size | For |
| --- | --- |
| `--t-xs` | Notes under a number, keyboard hints |
| `--t-sm` | Secondary text, small buttons, field labels |
| `--t-base` | Body text |
| `--t-md` | The quoted requirement, opening text, card titles |
| `--t-lg` | The title of a finding or a project |
| `--t-xl` | The product under review, section headings, big numbers |
| `--t-2xl` | A page's title |
| `--t-hero` | The first line of the demo's start page |

**Space.** 2, 4, 8, 12, 16, 24, 32, 48 or 64 px. Corners are 4, 6 (buttons and fields) or 8 px (panels).

**Width.** Above 1200 px both documents are side by side. Below that there is one at a time, with a switch, and the data
sheet comes first because the spec's words are already quoted above it. Below 900 px the page is one column. Below 640 px,
or with a finger, every button and field is at least 44 px tall.

**Left out on purpose.** Shadows, decorative gradients, colored stripes on boxes, capitals as decoration, and movement
that no one asked for. The one line down the left side belongs to quotes.

**Words.** Plain ones. A button says what happens. The trade's terms, like "approved as noted", get their meaning beside
them. A number says how many cases it rests on.
