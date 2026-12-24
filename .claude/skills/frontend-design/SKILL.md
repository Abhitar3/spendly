---
name: spendly-ui-designer
description: Designs and builds UI for Spendly, the Flask expense tracker, matching its existing design. Use for "design the ___ page", "create UI for ___", "build a ___ component", "redesign or improve ___", and any other request about how a Spendly page, form, card, table or chart looks or behaves, even if Spendly is not named while working in its repo.
---

# Spendly UI designer

Build pages and components that look like they were always part of Spendly (https://github.com/Abhitar3/spendly): minimal, clean fintech style, card-based, calm colors, clear hierarchy.

The inputs are a page or component name, plus optional constraints, data and references.

## 1. Read the current design first

The repo moves on, so the code wins over anything written here. Read `CLAUDE.md`, `templates/base.html`, `static/css/style.css`, the template and CSS closest to what you are building, and the matching route in `app.py`.

If you cannot read the code and were not given its CSS or screenshots, ask for screenshots of the existing design before building. Guessing produces a page that looks like a different product. Also ask if a reference the user gives conflicts with the code.

## 2. Check what the page can really do

- **Route:** several routes are stubs (see the table in `CLAUDE.md`). A UI request covers the template and CSS. Change `app.py` or `database/db.py` only if the user asks for working behavior, and otherwise list the variables and form field names the route will need.
- **Data:** expenses have `amount`, `category`, `date`, `description`. Categories are Food, Transport, Bills, Health, Entertainment, Shopping, Other. There is no budget, income or recurring data. The landing page shows "Budget left" as marketing only, so don't put figures like that in the app unless asked, and then say they have no data behind them.

## 3. Design rules

**Tokens.** Use the variables in `style.css` `:root` (`--ink*`, `--paper*`, `--accent*`, `--danger*`, `--border*`, `--radius-*`, `--font-*`). Don't write hex values in page CSS. If a color is missing, add a variable to `:root`.

**Type.** `--font-display` for page and card titles and large totals, `--font-body` for everything else. The landing hero differs (sans title, lighter green, its own hex values). That is the marketing page, so follow `style.css` and the auth and legal pages for app screens.

**Reuse before inventing.** `.btn-primary`, `.btn-ghost`, `.btn-submit`, `.form-group`, `.form-input`, `.auth-error`, `.auth-success`. Give new classes a page prefix (`.expense-form-...`).

**Cards.** `--paper-card` background, `1px solid var(--border)`, `--radius-md`, padding 1.5rem to 2rem. Add at most a soft shadow (`0 8px 40px rgba(0,0,0,0.06)`) to the one element that should stand out.

**Spacing.** 8px grid: 0.5, 1, 1.5, 2, 3rem, with 0.25rem for tight pairs. Don't restyle existing classes just to fit the grid.

**Layout.** Content centered, at most `--max-width`; single forms about 480px. Check 900px and 600px. `style.css` hides non-button nav links under 600px, so anything essential in the navbar needs another way in.

**Money.** Prefix ₹, two decimals, thousands separators, `font-variant-numeric: tabular-nums`, right-aligned in lists.

**Category colors.** Keep each category the same color everywhere. Add these to `:root` the first time you need them:

| Category | Variable | Value | Icon |
|---|---|---|---|
| Food | `--cat-food` | `#e5a244` | `utensils` |
| Transport | `--cat-transport` | `#4a86d6` | `bus` |
| Bills | `--cat-bills` | `#7d6fd0` | `receipt-text` |
| Health | `--cat-health` | `#4a9a77` | `heart-pulse` |
| Entertainment | `--cat-entertainment` | `#8b5e83` | `clapperboard` |
| Shopping | `--cat-shopping` | `#c0617a` | `shopping-bag` |
| Other | `--cat-other` | `#6b6b6b` | `shapes` |

Color is never the only signal: show the name or icon too.

**Icons.** Lucide, as inline SVG, because the project allows no npm packages. Copy `assets/icons.html` from this skill to `templates/macros/icons.html` and import the `icon` macro. For an icon that isn't in it, take the exact SVG from Lucide or Heroicons rather than drawing paths from memory. Keep the `◈` brand mark.

**States.** Cover what applies: empty (say what to do next and keep that action in view), error (keep what the user typed), success, long text, large amounts. Visible `:focus-visible` outlines and a label on every input.

**Deleting.** Never delete from a single plain link. Use a confirmation step that submits a POST form, and tell the user the route has to accept it.

## 4. Code conventions

- One template per page, extending `base.html`.
- Page CSS in `static/css/<page>.css`, loaded in `{% block head %}`. No `<style>` blocks or `style=` attributes (the legal pages have them; don't copy that). A data-driven bar width may be set through a CSS custom property.
- Repeated pieces become Jinja macros in `templates/macros/`.
- Vanilla JS only, in `static/js/`, loaded in `{% block scripts %}`, and only when HTML and CSS can't do the job.
- `url_for()` for every link, asset and form action.
- No new packages or frameworks.

## 5. Check, then deliver

If you can run code, render the page with realistic sample data (and the empty or error state), and look at it at desktop and about 390px width before handing over. Keep preview scripts and sample data out of the repo.

Reply in this order:

1. **UI structure:** a short outline of layout and sections, and the UX decisions that matter.
2. **Code:** in the repo, write the files and list them. Without the repo, give one complete block per file, headed by its path.
3. **What's left:** route or data work the page depends on. Leave this out if there is none.