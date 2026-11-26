# Longitudinal Medical Data Analysis @ ISBI 2027

Website of the **Longitudinal Medical Data Analysis** workshop at IEEE ISBI 2027 (May 25, 2027, Lausanne). It's a single static page served by GitHub Pages, with no build step and no JavaScript.

## Structure

| Path | What it is |
|---|---|
| `index.html` | The whole page: nav, banner, partners, introduction, call for papers, speakers, schedule, organizers, contact, footer |
| `css/style.css` | Styles: theme variables, dark mode (`prefers-color-scheme`), responsive rules (≤ 768 px) |
| `img/isbi2027-logo.png` | Local copy of the ISBI 2027 logo |
| `img/logos/` | Partner logos |
| `img/organizers/` | Organizer photos |
| `tests/test_site.py` | Structural, content and link checks (standard library only) |
| `tests/test_site_audit.py` | Extra checks: colour contrast (light/dark), layout at phone width, heading order, alt quality, README consistency |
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

## Placeholders to fill

Run `grep -n TODO index.html` to list them:

- `TODO: OpenReview URL`: the submission link, in *Guidelines* (`#cfp`).
- `TODO: keynote speakers`: two keynotes (`#speakers`).
- `TODO: detailed program`: the schedule (`#schedule`).
- `TODO: contact email`: a public contact address (`#contact`). The repo becomes public, so never commit a personal email.

The dates follow the ones ISBI 2027 sets for all workshops. Confirm the workshop date (May 25) with ISBI. Dates appear in the dates box, the banner subtitle and `#schedule`.

## Publishing to GitHub Pages

1. Merge `dev` into `main`.
2. Make the repository public. On the free plan, Pages needs a public repo.
3. Go to **Settings › Pages › Build and deployment** and choose **Deploy from a branch**, branch `main`, folder `/ (root)`.
4. Check the live URL (`https://<user>.github.io/longitudinal-medical-data-isbi/`).
5. Email the URL to the ISBI 2027 workshop chairs, so they add a "Learn More" link on https://biomedicalimaging.org/2027/workshops/.
