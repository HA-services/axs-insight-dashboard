# AXSync Insight Dashboard: Technical Guide

Module `axs_insight_dashboard`, version 1.0.0, license OPL-1. Depends on `mail` (and the Python library xlsxwriter
shipped with Odoo). No changes to Odoo core files: new models, a client action, a view widget, a search panel menu
entry, a controller and an asset bundle.

## Structure

| Path | Content |
|---|---|
| `models/tools.py` | Version helpers (access checks, parameters, binary values), grouping on every version, 31 period presets, time zone aware date domains, amount parsing, CSV and XLSX readers |
| `models/dashboard.py` | `axi.dashboard` (mail thread), `axi.user.state`; configuration for the client, remembered state, layout, favorites, menus, sharing, export and import, PDF, palette from the logo |
| `models/item.py` | `axi.item`, `axi.item.drill`, `axi.item.column`; the engine for all sources, payloads, preview, clicks, Excel, Discuss, alerts, export and import |
| `models/filter.py` | `axi.filter`: header filters and their options |
| `models/todo.py` | `axi.todo`: tasks, moves, assignment e-mails |
| `models/ai.py` | `axi.ai` (providers, catalog, generation, summaries), `axi.ai.summary` |
| `models/template.py` | `axi.template` and the eight built-in templates |
| `wizard/wizards.py` | Build, templates, import, copy or move, save as template, settings |
| `controllers/share.py` | `/axi/share/<token>` page and `/axi/share/<token>/data` |
| `static/src/js/charts.js` | Plain script `window.AxiCharts`: number formats, comparisons, SVG charts, card pictures, PNG conversion; shared by the back end and the public page |
| `static/src/js/dashboard.js` | Client action `axi_dashboard` and the embedded Odoo view component |
| `static/src/js/item_preview.js` | View widget `axi_item_preview` |
| `static/src/js/add_to_dashboard.js` | Search panel menu entry |
| `static/src/share/` | Public page script and styles (bundle `axs_insight_dashboard.assets_share`) |

## Engine

`axi.item._payload(state, drill, page)` returns the data of one item. For Odoo records:

1. The domain of the item, the period (on the date field, converted from the user's time zone for date time
   fields), the header filters that apply to its model and the drill-down steps are combined.
2. The model is read with the rights of the current user (`check_access`, record rules).
3. Tiles and KPIs use one aggregate (`search_count` or a grouped query without groups); comparisons run a second
   query on the previous range, cut to the elapsed days when the period is in progress.
4. Charts use `tools.read_groups`: `_read_group` on Odoo 17 to 20, `read_group` with `lazy=False` on Odoo 16, with
   database ordering and limits where possible. Each group returns a label and the domain that selects it, used for
   drill-down and for opening the records.
5. Lists use `search` and `read` with paging.

SQL queries run in a savepoint with `SET LOCAL transaction_read_only = on` and a 15 second statement timeout; the
savepoint is always rolled back. Queries are also checked for a single SELECT or WITH statement without writing
keywords. API calls use requests with a 15 second timeout. Files are read without third-party libraries.

Domains sent back by the browser (drill-down, clicks) are limited to conditions and operators and are added to the
item's own domain, so they can only narrow what the user may read.

## Client

The client action loads everything in one call (`get_dashboard`: list of dashboards, configuration, remembered
state, payloads) and reloads only the items that change (`get_items`). Charts are SVG strings drawn at the size of
the card, computed from the grid width (a ResizeObserver). Pictures for PDF and Discuss are SVG snapshots converted
to PNG in the browser; the server builds the PDF with QWeb.

## Security

| Model | Dashboard users | Managers |
|---|---|---|
| axi.dashboard, axi.item, axi.filter, drill, column | Read when shared (owner, all, groups, editors); write when owner or editor | All |
| axi.todo | Tasks of readable dashboards that are public, created by or assigned to the user | All |
| axi.ai.summary, axi.user.state | Own | All (summaries) |
| axi.template | Read all; change own non built-in | All |
| ir.model, ir.model.fields | Read (names and types of fields for the editor) | |

Company rules on dashboards and items. SQL and API sources and API headers are restricted to managers in code and
with field groups; the preview only runs saved SQL or API settings. The public controller uses the chosen user's
rights, refuses inactive users and expired or disabled links, removes domains from the answer and disables clicks.

## Version differences handled in the branches

| Topic | Handling |
|---|---|
| Grouping | 16 `read_group` (sorting and limits in Python for counts); 17+ `_read_group` |
| Access checks | 16 and 17 `check_access_rights`; 18+ `check_access`, `has_access` |
| Groups | 19+ `all_group_ids`, `group_ids` on menus |
| Parameters, binaries | 20 `get_str`, `set_str`, binary value objects |
| Selections | `get_values` on every version |
| Views | 16 `attrs`, tree, settings layout (overlay); 16 and 17 tree, chatter; 19+ no `target="inline"` |
| Client | 16 `owl="1"`, favorites menu, view widget registered as a component; 20 OWL 3 (`proxy`, `useProps`), Material Symbols icons from the subset shipped with Odoo 20 |
| Plain scripts | 16 and 17 without the module comment; 18+ `@odoo-module ignore` |
| Layout template | 20 passes `head` and `title` to `web.layout` as attributes |
| Access file | 20 `ir.access.csv` generated from the access list and record rules, per operation |
| Constraints | 19+ `models.Constraint` |

## Tests

    odoo-bin -d <db> -u axs_insight_dashboard --test-tags axs_insight_dashboard --stop-after-init

20 tests: periods, amounts and time zones; tiles, comparisons and own periods; charts with grouping, sorting,
limits, Others, series, running totals and domains; drill-down and opening records; lists and pages; header filters
across models; SQL (placeholders, read-only, refused statements, errors); API with a local server (headers, paths,
POST); CSV and XLSX files with sheets; goal alerts and their single e-mail; to-do moves, assignment e-mails and
personal tasks; visibility, editors, favorites, remembered state and a user without administrator rights; SQL and API
for managers only; company rule; export and import (JSON, ZIP with files, missing models); templates and Quick Build;
the four AI providers with a local server (request formats, validation of the answer, summaries and their PDF);
Excel, PDF, Discuss, palette from a logo, menus, Add to Dashboard, copy, move and preview; 3,000 records; the public
page (data, expiry, disabled and renewed links, inactive users).
