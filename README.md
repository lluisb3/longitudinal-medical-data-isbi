# Longitudinal Medical Data Analysis @ ISBI 2027

Website of the **Longitudinal Medical Data Analysis** workshop at IEEE ISBI 2027 (May 25, 2027, Lausanne). Live at **https://medgift.github.io/longitudinal-medical-data-isbi/**. It's a single static page served by GitHub Pages from the `medgift` organization, with no build step, no JavaScript and no third-party requests: fonts and images are served from the repo.

## Structure

| Path | What it is |
|---|---|
| `index.html` | The whole page: nav, banner, partners, introduction, call for papers, speakers, schedule, organizers, contact, footer |
| `css/style.css` | Styles: theme variables, dark mode (`prefers-color-scheme`), responsive rules (≤ 768 px) |
| `img/isbi2027-logo.png` | Local copy of the ISBI 2027 logo |
| `img/lausanne-banner.jpg` | Banner background: Lake Geneva and the Alps from the Lavaux vineyards |
| `img/logos/` | Partner logos |
| `img/organizers/` | Organizer photos |
| `tests/test_site.py` | Structural, content and link checks (standard library only) |
| `tests/test_followups.py` | Checks for the banner photo, self-hosted fonts and accessibility follow-ups (#3) |
| `tests/test_followups_audit.py` | Extra checks for #3: banner focus outline, font licenses per family, JPEG metadata, note scope |
| `tests/test_site_audit.py` | Extra checks: colour contrast (light/dark), layout at phone width, heading order, alt quality, README consistency |
| `fonts/` | Self-hosted Roboto and Roboto Slab (woff2, latin subset) and their licenses |
| `.nojekyll` | Tells GitHub Pages to serve the files as they are |
| `VERSION` | Site version (semantic versioning) |

Section anchors are stable and can be linked to directly: `#top`, `#intro`, `#cfp`, `#speakers`, `#schedule`, `#organizers`, `#contact`.

## Preview locally

```bash
python3 -m http.server 8000
# open http://localhost:8000
```

## Tests

```bash
python3 -m unittest discover -s tests
```

The tests check the following:

- The required content and its order.
- Nav anchors and in-page links.
- External links (`target="_blank" rel="noopener"`).
- `alt` text on every image.
- That every local `src`/`href` points to a file in the repo.
- That the page has no `<script>`.
- That the partner logos and organizer photos shown in the page match the files in `img/`.

Run the tests after every edit.

## Assets

The page has no JavaScript, so it can't detect image files on its own. When you add, rename or remove an image, edit `index.html` to match. The tests fail if the page and the files disagree.

- **Partner logos:** `img/logos/hes-so-valais.png`, `img/logos/chuv.png`, `img/logos/epfl.png`.
  - Use web formats only (PNG, SVG, JPG), cropped tight.
  - Give each `<img>` in the `.partners` row an `alt` that names the institution.
  - In dark mode, logos sit on a white backing, so dark logos stay readable.
  - If the row has no logos, remove the `.partners` row and leave `<!-- TODO: partner logos -->` in its place.
- **Organizer photos:** `img/organizers/<slug>.jpg`, square, about 300 × 300 px or larger.
  - Slugs: `adrien-depeursinge`, `dorina-thanou`.
  - Without a photo, the card shows a circle with the person's initials: `<div class="photo">AD</div>`.
- **Banner photo:** `img/lausanne-banner.jpg`, set as a CSS background of `.banner` under a dark overlay (`--banner-overlay-top` / `--banner-overlay-bottom`). It's the site owner's own photo, so no credit is needed.
  - To replace it: crop to about 3:1, resize to 1920–2560 px wide, save as a progressive JPEG of 350 KB or less, and strip all metadata (EXIF/XMP: camera, date, location).
  - Keep the full-size original out of git: the file `lac.jpg` in `img/` is listed in `.gitignore`.
  - White banner text must keep at least 4.5:1 contrast against the overlay even over a white pixel. The tests compute this; darken the overlay if they fail.

## Fonts

Roboto (400, 500, 700) and Roboto Slab (700) are self-hosted in `fonts/` and declared with `@font-face` at the top of `css/style.css`, so visitors' IP addresses are not sent to Google. Licenses: Roboto under the SIL Open Font License 1.1 (`fonts/OFL.txt`), Roboto Slab under Apache 2.0 (`fonts/LICENSE.txt`).

## Accessibility notes

- Links that open a new tab carry `aria-describedby="new-tab-note"`, which points to a hidden "Opens in a new tab" element at the end of the page. Give any new `target="_blank"` link the same attribute; the tests fail otherwise.

## Placeholders to fill

Run `grep -n TODO index.html` to list them:

- `TODO: OpenReview URL`: the submission link, in *Guidelines* (`#cfp`).
- `TODO: keynote speakers`: two keynotes (`#speakers`).
- `TODO: detailed program`: the schedule (`#schedule`).

The dates follow the ones ISBI 2027 sets for all workshops. Confirm the workshop date (May 25) with ISBI. Dates appear in the dates box, the banner subtitle and `#schedule`.

## Publishing

The site is published with GitHub Pages from the public repo `medgift/longitudinal-medical-data-isbi`: **Settings › Pages** → Deploy from a branch, branch `main`, folder `/ (root)`. On the organization's free plan, Pages only works while the repo is public.

To publish changes:

1. Work on a branch from `dev` and open a PR into `dev`.
2. When `dev` is ready to go live, open a PR from `dev` into `main` and merge it.
3. Pages redeploys automatically within a minute or two. Check https://medgift.github.io/longitudinal-medical-data-isbi/.

Changing the visibility or the Pages settings needs admin rights on the repo. The medgift owners can grant them.
