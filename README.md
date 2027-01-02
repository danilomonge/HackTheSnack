# HackTheSnack

**Recreate your favourite supermarket products at home.** Enter a product's ingredient list, in label order, plus the percentages printed on the package. HackTheSnack estimates the missing percentages, shows nutrition facts per ingredient, and lets you save and compare recipes.

**Live app:** https://danilomonge.github.io/HackTheSnack/

Team project at the University of Tübingen by Katja Greiffenhagen, Jana Danner, Emilio Ribelles and Danilo Monge.

---

## Features

| Page | What it does |
|---|---|
| **Recipe Generator** | Enter ingredients from most to least used. Fill in the percentages you know and leave the others empty. *Load from barcode* fills in a packaged product with its name, ingredients and nutrition label from [Open Food Facts](https://world.openfoodfacts.org). *Submit Product* estimates the unknown shares (mean ± variation) and draws a pie chart. The 🔍 icon shows USDA nutrition facts, *Nutrition of the whole recipe* adds them up. *Add Nutrition Label* takes the values printed on the package and estimates a recipe that matches them. Common German names are translated by a built-in glossary (offline). *Save* stores the recipe, on request as a private one that only its owner sees. *Search* loads the ingredients of a saved product. |
| **Recipes** | Every public product and your own private ones. Click a card to see its ingredients per 100 g or for any total amount. The account that saved a recipe can add a photo and a description and make it private or public. Others see a photo once a moderator has approved it. Every card shows the calories per 100 g; recipes can be sorted by nutrition value and compared with each other. A version picker appears when the recipe was saved more than once. |
| **Statistics** | How the estimated share of each ingredient changed across saved versions of a product, or how one ingredient is used across all products. |
| **About us** | The team and the project. |

The layout adapts to phones (below 640 px the navigation wraps, ingredient rows stack name / percentage, and dialogs fill the screen).

### How the estimation works

Food labels in the EU list ingredients in descending order of weight, and only some percentages are printed. The unknown shares therefore satisfy linear constraints:

* every share is > 0 and the shares sum to 100 %,
* each ingredient is at least as large as the next one,
* the printed percentages are fixed.

`backend/algorithm` samples uniformly from that polytope with **hit-and-run slice sampling**, a Markov chain Monte Carlo method that needs only NumPy: from the current recipe it takes a random direction that keeps the sum and jumps to a uniform point of the segment that stays valid. Many chains run side by side, their directions adapt to the shape of the polytope, and the random seed comes from the label, so the same input always gives the same numbers. The mean of the samples is the estimate and twice the standard deviation is the "variation". Shares the label forces (for example between two equal printed values) are detected and reported without variation, and simple cases, like a single unknown, are solved directly (`backend/algorithm_skipper.py`).

Printed nutrition values make some of these recipes more likely than others: each value is a normal distribution around the printed one (10 % deviation, `backend/nutrition_targets.py`), and the same sampler draws from the weighted polytope. Ingredients without nutrition data count like the average of the product. The idea is derived in [`notebooks/MakerSpace.ipynb`](notebooks/MakerSpace.ipynb) (its first, simpler version of the sampler).

---

## Accounts

Everyone can read public recipes. To save one, open **Log in** and create an account (user name and password, no e-mail, no password recovery). Only you can change the recipes you saved, and only you see the private ones.

New photos wait for a review. Moderators find them on their *Account* page; the README of the API explains how to appoint one.

## Architecture

```
GitHub Pages ─ static Flet web app (Python running in the browser via Pyodide)
   │
   ├─▶ Open Food Facts (packaged products by barcode, no key needed)
   └─▶ HackTheSnackDB API (Spring Boot on Render) ─▶ PostgreSQL on Supabase
          products, ingredients, recipes, saved evaluations
          + nutrition facts ─▶ USDA FoodData Central
            (the API key stays on the server, never in the browser)
          repo: https://github.com/danilomonge/HackTheSnackDB
```

The app reads its backend URLs from [`hts_lib/assets/runtime-config.json`](hts_lib/assets/runtime-config.json). Both point at the API, which also serves `/api/nutrition`:

```json
{
  "user_management_url": "https://fakethesnackdb-api.onrender.com/user-management",
  "nutrition_proxy_url": "https://fakethesnackdb-api.onrender.com/user-management"
}
```

The API runs on Render's free plan, which stops a service after 15 idle minutes. The API keeps itself awake around the clock (it is the workspace's only free service, so this fits the free instance hours), so *Search*, *Save* and nutrition lookups answer immediately. If it ever has to start again (e.g. right after a deploy), the app pings it as soon as the page loads and shows a progress bar while it waits.

### Repository layout

```
HackTheSnack/
├── hts_lib/                        # the Flet application (build root)
│   ├── main.py                     # entry point and routing
│   ├── pyproject.toml              # app metadata + `flet build web` settings
│   ├── assets/                     # images, icon, runtime-config.json
│   ├── frontend/src/
│   │   ├── views/                  # Home, Recipes, Statistics, About pages
│   │   ├── add_product_table/      # Recipe Generator input table (UI + validation)
│   │   ├── create_result_table/    # generated recipe table + pie chart
│   │   ├── product_action_handler.py   # Search / autofill / Save
│   │   ├── product_submit_handler.py   # Submit -> recipe generation
│   │   ├── handle_nutritional_info.py  # nutrition dialog
│   │   ├── navbar.py, styles.py
│   └── backend/
│       ├── recipe_generator.py     # chooses the exact solution or MCMC
│       ├── algorithm/              # slice sampling of the valid recipes
│       ├── glossary.py             # offline German → English ingredient names
│       ├── data_base_manager/      # HackTheSnackDB REST client, Open Food Facts
│       ├── nutrition_service.py    # USDA calls for desktop runs (the web uses the API)
│       └── translation.py          # API responses -> UI data
├── test/                           # pytest suite (no network needed)
├── notebooks/MakerSpace.ipynb      # the algorithm, step by step
├── requirements-dev.txt            # pip setup for development
├── environment.yaml                # conda setup for development
└── .github/workflows/deploy.yml    # tests + GitHub Pages deployment
```

---

## Getting started

### Prerequisites

* Python **3.11+**
* [Git](https://git-scm.com/downloads)
* Optional: [Miniconda](https://www.anaconda.com/docs/getting-started/miniconda/install) if you prefer conda

### Install

```bash
git clone https://github.com/danilomonge/HackTheSnack.git
cd HackTheSnack

# pip
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

# or conda
conda env create -f environment.yaml && conda activate mainEnv
```

### Run

```bash
cd hts_lib
python main.py                  # desktop window
flet run --web main.py          # in the browser (http://localhost:8550)
```

By default the app talks to the **production API** configured in `runtime-config.json`. To use a local HackTheSnackDB instead (see that repository's README):

```bash
USER_MANAGEMENT_BASE_URL=http://localhost:8087/user-management python main.py
```

Nutrition facts on the desktop need `USDA_API_KEY` (free at https://fdc.nal.usda.gov/api-key-signup); it is the only key in the project. Common German ingredient names are translated by `backend/glossary.py` (offline); add missing ones there. Export the USDA key in your shell; keys are never committed to this repository.

### Test

```bash
pytest
```

The suite covers the algorithm, input validation, the database client (against an in-memory fake API), the generator page and the statistics page. It needs no network or keys. An optional live test runs only when `LIVE_USDA_API_KEY` is set; CI runs them on `main` with the USDA key kept as a repository secret.

---

## Deployment

### Web app → GitHub Pages

[`deploy.yml`](.github/workflows/deploy.yml) runs the tests and `flet build web` on every push and pull request, so a broken web build is caught before merging. On `main` it then publishes the build to the `gh-pages` branch, served at https://danilomonge.github.io/HackTheSnack/.

The Flet 0.28.3 build template lets the Dart package `web` float (`^1.0.0`); `hts_lib/pyproject.toml` pins it to `1.1.1` because newer releases need a newer Dart than Flutter 3.29.2 ships.

Flet 0.28.3 also leaves the page description of the web build empty, so after `flet build web` the workflow runs [`.github/scripts/web_metadata.py`](.github/scripts/web_metadata.py). It copies `description` from `hts_lib/pyproject.toml` into `index.html` and `manifest.json`, sets the installed app's short name and the page language, and updates the service worker's file hashes.

Then [`.github/scripts/web_startup.py`](.github/scripts/web_startup.py) shortens the start: it stores compiled Python modules in `app.zip`, lets the browser download that file while Pyodide starts, and adds a loading screen. It must run with the Python version inside Pyodide (3.12) and refuses any other Pyodide release than the one Flet 0.28.3 loads. [`try_app.cjs`](.github/scripts/try_app.cjs) then runs the finished archive in Pyodide and generates a recipe, so a package the browser cannot run never gets published.

Optional repository **variables** (Settings → Secrets and variables → Actions → Variables) override the URLs in `runtime-config.json` at build time:

| Variable | Example |
|---|---|
| `USER_MANAGEMENT_URL` | `https://fakethesnackdb-api.onrender.com/user-management` |
| `NUTRITION_PROXY_URL` | `https://fakethesnackdb-api.onrender.com/user-management` (base URL serving `/api/nutrition`) |

These URLs are public. **Never** put `USDA_API_KEY` into the web build: GitHub Pages serves everything to the browser.

### Database → Supabase

The API and its database live in [HackTheSnackDB](https://github.com/danilomonge/HackTheSnackDB). That README covers the Supabase setup, the schema, the API reference (including the nutrition endpoints) and the Render configuration (`USDA_API_KEY`).

---

## Security notes

* API keys live only on the API's Render service or in your local environment; none are stored in this repository.
* The browser only knows the public URL of the API, which allows cross-origin calls only from the GitHub Pages origin and localhost.
* If the USDA key may have leaked, rotate it at USDA and update it on Render and in the repository secrets.

---

## Data sources

Nutrition facts: USDA FoodData Central (public domain). Packaged products: [Open Food Facts](https://world.openfoodfacts.org), available under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/).

---

## License

[MIT](LICENSE) © 2025-2026 Katja Greiffenhagen, Jana Danner, Emilio Ribelles and Danilo Monge
