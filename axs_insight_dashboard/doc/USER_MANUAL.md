# AXSync Insight Dashboard: User Manual

Version 1.0.0 for Odoo 16, 17, 18, 19 and 20. Publisher: AXSync (https://axsync.com).

## 1. Product introduction

Every team asks the same questions every week: how much did we sell, which customers matter most, where is the
pipeline stuck, what is late. The answers are already in Odoo, spread over lists, pivots and reports.

AXSync Insight Dashboard puts them on one screen. You build dashboards from tiles, KPIs with targets, line, area,
bar, pie, doughnut, radar and funnel charts, lists, to-do boards, native Odoo views, web pages and notes. Each item
reads any Odoo model with the rights of the person looking at it, or a SQL query, an external API, or a CSV or Excel
file. One period and a few filters at the top change every item at once. Click a bar to see the next level, click
again to open the records.

Dashboards can be shared with groups, published as a public link or embedded in another website, exported to PDF,
Excel and JSON, posted to Discuss, and watched by goal alerts that e-mail you when a figure crosses a threshold. If
you connect an AI provider, the assistant builds dashboards from a plain description and writes summaries of what
the figures say.

## 2. Product overview

| Area | What you get |
|---|---|
| Items | Statistic tiles, KPIs (bar, ring, gauge, bullet, number), line, area, bar, horizontal bar, stacked bar, pie, doughnut, radar, funnel, lists, to-do lists, Odoo views, web pages, text |
| Data | Any Odoo model (count, sum, average, minimum, maximum), SQL queries, external JSON APIs, CSV and Excel files |
| Analysis | Group by any field and date interval, series, top N with Others, sorting, running totals, drill-down levels, comparisons with the previous period, last year or a target |
| Filters | 31 period presets and custom ranges in the user's time zone, header filters on selection, many2one, many2many, boolean and text fields |
| Layout | 12-column grid, drag and drop, resize handle, six widths and four heights, phone layout |
| Look | Light, dark or custom theme, six palettes or colors from the company logo, 46 icons or your own image, six tile styles, number formats (short, Indian, exact, Colombian), currency, percent, prefix, suffix, multiplier |
| Collaboration | Favorites, filters remembered per user, to-do boards with assignment e-mails, share to Discuss, goal alerts |
| Sharing | Viewer and editor groups, editors by name, public link with expiry, embed code, menu entries |
| Export | PDF of the dashboard or of one item, Excel of an item's data, JSON and ZIP of the whole dashboard, import |
| Building | Templates, Quick Build from your data, AI builder, AI items, AI summaries in 8 languages, Add to Dashboard from any Odoo view |

## 3. Main benefits

- One place for the figures your team checks every day, always live.
- Nobody sees more than they are allowed to: every figure follows the viewer's own access rights.
- Fast to set up: templates and Quick Build give a working dashboard in seconds.
- From overview to detail in two clicks, down to the actual records.
- Share with a link or a picture in Discuss, without giving access to Odoo.

## 4. Complete feature list

1. Dashboards with name, description, owner, company, sequence and archive.
2. Sixteen item types: tile, KPI, line, area, bar, horizontal bar, stacked bar, pie, doughnut, radar, funnel, list,
   to-do list, Odoo view, web page and text.
3. Model data: count, sum, average, minimum and maximum of any stored number, with a filter built in the Odoo domain
   editor.
4. Grouping by many2one, selection, boolean, text, integer, date and date time fields, by day, week, month,
   quarter or year; a second grouping as series.
5. Sorting (natural, largest or smallest first, label A to Z or Z to A), a limit with an Others group, running
   totals, smooth lines, values and legends on charts.
6. Drill-down levels: each click shows the next grouping; the last click opens the records.
7. Click actions: open the records of a tile or group, or open a chosen Odoo menu action with the same filter.
8. Comparisons: previous period, same period last year or a target, shown as a change in percent, a ratio or a
   difference; lower is better when needed. Periods in progress are compared with as many days of the previous one.
9. KPIs with targets written as 12000, 50k, 2.5m, 3l (lakh) or 2cr (crore), in five designs.
10. Lists of records with chosen columns, order and pages, or grouped lists with a measure.
11. SQL queries (read only, time limit, period placeholders), for dashboard managers.
12. External JSON APIs with GET or POST, headers, body and a data path, for dashboard managers.
13. CSV and Excel files with sheet choice, header row, label and value columns, and the date, rows and errors of the
    last reading.
14. To-do lists as a list or a board with five statuses, deadlines, assignees, personal or public tasks,
    drag and drop and assignment e-mails.
15. Odoo views (list, kanban, graph, pivot, calendar) inside the dashboard, added from any view with
    Add to Insight Dashboard.
16. Web pages and text notes.
17. A period for the whole dashboard: 31 presets (today to next 90 days, to date periods, rolling periods) or a
    custom range, in the user's time zone; each item can follow it, use its own period or ignore it.
18. Header filters on a model field; they also apply to other models with the same field when allowed.
19. Filters and period remembered per user; editors can make them the defaults.
20. Layout editing with drag and drop and a resize handle, or width, height and order from the item menu.
21. Themes (light, dark, custom colors), six palettes, colors taken from the company logo, icons, custom icon images,
    six tile styles and per-item colors.
22. Number formats: short (1.2K, 3.4M), Indian (1.2 L, 3.4 Cr), exact (1,234,567.89) and Colombian
    (1.234.567,89); currency, percent, custom prefix and suffix, multiplier and decimals.
23. Favorites and a dashboard switcher.
24. Access: everyone, selected groups, or owner and editors; editors by name or group; company rule.
25. Menu entries under any menu or as a new app with its own icon.
26. Public link with the data of a chosen user, expiry date and a new link at any time; embed code for other
    websites.
27. PDF of the dashboard or of one item; Excel of an item's data (all records of a list); share a picture of an item
    to a Discuss channel.
28. JSON export, ZIP export with uploaded files, import with a list of what was left out.
29. Copy a dashboard, duplicate an item, copy or move items to another dashboard, save a dashboard as a template.
30. Eight templates: Sales, CRM, Invoicing, Purchases, Inventory, Contacts, Employees and Project Tasks (offered when
    the app is installed).
31. Quick Build: a dashboard for the models you choose, without AI.
32. Goal alerts: an e-mail when a tile or KPI falls below or rises above a value, checked every 30 minutes or on
    demand, once until the value is back to normal.
33. Automatic refresh at an interval you choose.
34. AI assistant (with your own provider): build a dashboard from a description, suggest the data, improve the
    description, add items to a dashboard, and write summaries or detailed reports with recommendations in English,
    French, Spanish, German, Italian, Hindi, Arabic or Chinese, with a PDF.
35. Live preview in the item form.
36. Full screen, phone layout.

## 5. Detailed explanation of every feature

### 5.1 Dashboards

**What it does.** A dashboard is a page of items with its own period, filters, look and access.

**Where.** Insight Dashboard > Dashboards opens your favorite dashboard (or the first one). The switcher at the top
left changes dashboard; the star marks a favorite. Insight Dashboard > Configuration > All Dashboards lists them.

**How to configure.** More (the three dots) > Dashboard Settings: name, owner, default period, auto refresh, items,
filters, appearance, access, menu and sharing.

**Result.** Everyone who may open the dashboard sees the same layout, with the figures their own rights allow.

**Common problems.** A dashboard is missing from the switcher: it is private or shared with groups you are not in,
or it belongs to another company.

### 5.2 Items and data from Odoo records

**What it does.** Each item shows one figure, chart, list or content.

**How to use.** Add (top right) and choose the type. In the form:

- **Model**: the records to read, for example Sales Order.
- **Aggregate** and **Measure**: count, or the sum, average, minimum or maximum of a number such as Untaxed Amount.
- **Filter**: conditions built with the Odoo domain editor, for example Status is in Sales Order.
- **Date Field** and **Period Mode**: which date the period of the dashboard uses; follow the dashboard, use the
  item's own period or ignore the period.
- **Group By** and **Interval** for charts and grouped lists; **Series By** for a second grouping (line, area, bar,
  horizontal bar, stacked bar and radar).
- **Sort**, **Limit** and **Group the Rest as Others**.

The preview at the top of the form follows every change before you save.

**Result.** Figures are computed by the database with the viewer's access rights and record rules: a salesperson
who only sees their own orders sees their own figures on the same dashboard.

**Example.** Revenue by Month: Sales Order, Sum of Untaxed Amount, Status is Sales Order, Group By Order Date,
Month, Area Chart.

**Common problems.** "You do not have access to this data" means the viewer cannot read the model. A time series
shows the most recent periods when a limit is set; set the limit to 0 to show all periods.

### 5.3 Tiles and KPIs

Tiles show one figure with an icon and, when chosen, a comparison. KPIs add a target and a progress design: bar,
ring, gauge, bullet or number. Targets accept 12000, 50k, 2.5m, 3l or 2cr. Compare With: previous period, same period
last year or target; Display: change in percent, ratio or difference. Lower is Better shows a decrease in green.

When the period is still running (this month, this year, last 12 months), the previous period is cut to the same
number of days, so that the first week of a month is compared with the first week of the last month.

### 5.4 Charts

Line and area charts (smooth or straight, running totals), vertical, horizontal and stacked bars, pie and doughnut
(total in the center), radar (at least three groups) and funnel. Hover a bar, slice or point to see its value.
Show Values writes the values on the chart; Show Legend shows the series.

### 5.5 Drill-down and click actions

**What it does.** Drill-Down and Click tab: add levels (for example Salesperson, then Customer). Clicking a bar shows
the next level for that bar, with Back and a path above the chart. After the last level, a click opens the records.

**On Click**: open the records (list and form), open a chosen Odoo menu action with the same filter, or do nothing.

### 5.6 Lists

Without Group By, a list shows records with the columns you choose (or a few common fields), ordered by a field,
with pages. Click a row to open the record. With Group By, it shows groups and their measure; clicking a group drills
down or opens the records. Download Excel exports every record of the list, not only the page on screen.

### 5.7 SQL queries

**What it does.** A single SELECT query feeds a tile, chart or list. The first column holds the labels and the
numeric columns the values; Label Column and Value Columns choose others.

**How to configure.** Data Source: SQL Query. Only dashboard managers can write or change queries. You may use
%(date_start)s, %(date_end)s, %(uid)s and %(company_id)s; with these placeholders, write %% for a literal percent sign.

**Result.** The query runs in a read-only transaction with a 15 second limit and returns at most 1,000 rows.
Queries that write or use several statements are refused.

**Common problems.** SQL ignores record rules and header filters: everyone who can open the dashboard sees the
result. Use it for figures everyone may see.

### 5.8 External APIs

Data Source: External API (dashboard managers). URL, GET or POST, JSON body, headers (readable only by managers)
and the path of the list in the answer, for example data.items. The answer must be JSON; each object becomes a row.
Requests time out after 15 seconds.

### 5.9 CSV and Excel files

Data Source: CSV or Excel File. Upload a .csv (comma, semicolon, tab or pipe) or .xlsx file, choose the sheet and
whether the first row is a header. The form shows when the file was read, the number of rows and any error. To
update the figures, upload the new file.

### 5.10 To-do lists

A to-do item shows tasks as a list or a board with five statuses (To Do, In Progress, Waiting, Done, Cancelled).
Type a task and press Enter, tick it when done, drag it to another status or order, click it to set a deadline,
assignees, notes and visibility. Public tasks are seen by everyone who sees the dashboard; personal tasks only by
their author and assignees. Assigned users receive an e-mail; late tasks show their deadline in red.

### 5.11 Odoo views, web pages and text

**Odoo view**: choose an action and a view (list, kanban, graph, pivot, calendar), or open any list, kanban, graph,
pivot or calendar in Odoo, then open the gear menu next to the view title and choose Add to Insight Dashboard. The
current filters and groupings are kept.

**Web page**: an address starting with https:// (some websites refuse to be shown inside other pages).

**Text**: formatted notes.

### 5.12 Period and header filters

The period button offers All Time, Custom Range and 31 presets: today, yesterday, tomorrow, this, last and next
week, month, quarter and year, week, month, quarter and year to date, last year to date, the last 7, 14, 30, 60, 90,
180 and 365 days, the last 12 months and the next 7, 30 and 90 days. Dates follow the user's time zone.

Filters (Dashboard Settings > Filters) use a field of a model: selection, many2one, many2many, boolean or text. A
filter applies to the items of its model and, with Apply to Other Models, to items of other models that have a field
of the same name and type. Many2one filters have a search box. Several Values allows more than one choice.

Each user's period and filters are remembered. More > Make Period and Filters the Default saves them for everyone.

### 5.13 Layout

Edit Layout turns on editing: drag a card onto another one to move it, drag the corner handle to change its width
and height. The item menu also sets width, height and order. Cards fill gaps automatically and use the full width on
phones. Done ends editing.

### 5.14 Appearance

Dashboard Settings > Appearance: theme (light, dark, custom background, card and text colors), palette (Ocean,
Forest, Sunset, Corporate, Pastel, Monochrome or custom), Colors from Company Logo, number format. Per item: color,
icon or custom image, tile style (card, accent border, filled, large icon, minimal, gradient), KPI design, currency,
percent, prefix, suffix, multiplier and decimals.

### 5.15 Access and menus

Visibility: all dashboard users, selected groups, or owner and editors. Editors (by name or group), the owner and
dashboard managers can change a dashboard; others only view it. Dashboards without a company are shown in every
company. Menu tab: show the dashboard in a menu under another menu or as a new app with its own icon.

### 5.16 Public link and embedding

Sharing tab: Public Link, Show Data As (the user whose rights compute the figures, the owner by default), Link
Expires. The Public URL opens the dashboard without signing in; the Embed Code shows it inside another website.
Visitors choose the period; the default filters apply; to-do lists and Odoo views are not shown and records cannot
be opened. New Link stops the old link.

### 5.17 Exports, Discuss and templates

- More > Download PDF: a landscape PDF of the dashboard as it looks; item menu > Download PDF for one item.
- Item menu > Download Excel: the data of the item.
- Item menu > Share to Discuss: posts a picture of the item with a message to a channel you belong to.
- Dashboard Settings > Export JSON or Export with Files (ZIP with uploaded files); Create > Import reads both and
  lists what was left out. API headers are never exported.
- Save as Template; Create > New from Template.

### 5.18 Quick Build and the AI assistant

**Quick Build** (Create > Build a Dashboard): choose the data and a size; tiles, charts and a list are created from
the fields of the models.

**AI assistant.** After an administrator sets up a provider (OpenAI, Anthropic, Google Gemini or an
OpenAI-compatible service such as Mistral, Groq or Ollama) in Settings > Insight Dashboard:

- Build a Dashboard: describe what you want; Suggest Data guesses the models; Improve the Description rewrites it;
  the AI proposes the title and 6 to 20 items, which are checked against your data before they are created.
- Add > Add Items with AI adds a few items to the current dashboard.
- More > AI Summary: a short summary or a detailed report with recommendations, in one of 8 languages, with a PDF.
  The figures shown on the dashboard, for the current period and filters, are sent to the provider.

### 5.19 Goal alerts

Goal Alert tab of a tile or KPI: Falls Below or Rises Above a value (or the target) and the users to notify. The
value is checked every 30 minutes with the default period and filters of the dashboard and its owner's rights, or
now with Check Alert Now. One e-mail is sent until the value is back to normal.

## 6. AXSync exclusive enhancements

- Fair comparisons for periods in progress.
- Live preview in the item form.
- Filters that apply across models with the same field.
- Filters and period remembered per user.
- Quick Build without AI, and AI answers checked against your data (unknown fields and invalid filters are removed).
- SQL run read-only with a time limit; API headers visible only to managers.
- Colors from the company logo; Indian and Colombian number formats.
- Excel exports with every record of a list.
- Item pictures in Discuss and in PDF, drawn from the same charts.
- Add to Insight Dashboard from any Odoo view with its filters and groupings.

## 7. System requirements

- Odoo 16, 17, 18, 19 or 20.
- Discuss (installed automatically) and the Python library xlsxwriter (part of a standard Odoo installation).
- For the AI assistant: an account and key with one of the providers, and internet access from the Odoo server.
- For PDF files: the wkhtmltopdf version recommended by Odoo.

## 8. Installation instructions

1. Copy the axs_insight_dashboard folder of your Odoo version into an addons path.
2. Restart Odoo, activate developer mode and click Update Apps List in Apps.
3. Search for AXSync Insight Dashboard and install it.
4. Open Insight Dashboard and create your first dashboard from a template or with Build a Dashboard.

## 9. Step-by-step configuration

1. Give dashboard managers the Insight Dashboard: Manager right (administrators have it). All internal users are
   dashboard users.
2. Create a dashboard: Create > New from Template, Create > Build a Dashboard, or More > New Dashboard.
3. Set the default period and filters in Dashboard Settings.
4. Add or edit items with Add and the item menu; arrange them with Edit Layout.
5. Choose who sees and who edits the dashboard in the Access tab; add a menu in the Menu tab if useful.
6. Optional: set up an AI provider in Settings > Insight Dashboard; turn on a public link in the Sharing tab; add goal
   alerts to key tiles.

## 10. Complete user manual

**Viewing.** Open Insight Dashboard > Dashboards. Change dashboard with the switcher, mark favorites with the star,
change the period and filters at the top, refresh with the arrows, click a tile or chart to see the details. Use
More for PDF, full screen and the public link.

**Editing** (owner, editors, managers). Add items, open the item menu (three dots on a card) to edit, duplicate, copy
or move, resize or delete, arrange with Edit Layout, and open Dashboard Settings for everything else.

**Tasks.** Add, tick, drag and open tasks on to-do items.

## 11. Administrator guide

| Right | Given to | Allows |
|---|---|---|
| Insight Dashboard: User | All internal users | Open shared dashboards, create own dashboards, edit dashboards where they are editors, use tasks |
| Insight Dashboard: Manager | Administrators | Change every dashboard, SQL and API sources, API headers |

- AI settings: Settings > Insight Dashboard (administrators). The key is stored as a system parameter.
- Scheduled action: Insight Dashboard: check goal alerts (every 30 minutes).
- E-mail templates: Insight Dashboard: goal alert; Insight Dashboard: task assigned.
- Dashboard users can read the names and types of fields and models, which the dashboard editor needs.

## 12. Real-world usage examples

- A sales manager follows revenue by month, salesperson and customer, with a monthly target gauge and an alert below
  target.
- A CRM team watches the pipeline funnel and new opportunities per month, filtered by sales team.
- Finance combines posted invoices with a budget file uploaded each month and a SQL figure.
- An operations team runs its weekly tasks on a to-do board next to open quotations and a pivot of orders.
- A managing director receives an AI summary of the monthly dashboard in French.

## 13. Practical workflows

**Weekly review.** Open the dashboard, choose Last Week, download the PDF and share the key chart to the team
channel.

**Investigate a drop.** Click the bar of the month, drill to the salesperson, then to the customer, and open the
orders.

**Publish figures to a website.** Turn on the public link with a user who sees only what may be public, copy the
embed code into the website.

## 14. Security and permissions

- Model data is read with the viewer's access rights and record rules; a public link uses the chosen user's rights,
  never those of an inactive or system user.
- SQL and API sources can only be written by managers, run read-only (SQL) and are shown to everyone who can open
  the dashboard.
- Links from the browser can only narrow the records a user may already read.
- Public links are random, can expire and can be renewed; records cannot be opened from them.
- Text items and AI summaries are sanitized.

## 15. Performance considerations

Measured on 200,000 contacts with a seven item dashboard (tiles with comparison, grouped, time series and stacked
charts, a pie and a list): 0.32 to 0.44 s to load the whole dashboard on Odoo 16, 18 and 20, 10 to 31 ms to drill into
a group, 67 to 77 ms for page 500 of the list, 59 to 72 ms for a SQL grouping of the 200,000 rows. Times depend on
your server. Figures are computed by the database; only the groups shown travel to the browser.

## 16. Troubleshooting

| Problem | Solution |
|---|---|
| "You do not have access to this data" | The viewer cannot read this model; change the item or the dashboard access |
| A chart shows "No data for this period" | Change the period, or check the date field and filter of the item |
| A chart stops before the last months | Set Limit to 0 for time series |
| A web page stays blank | The website does not allow being shown inside other pages |
| The SQL query is refused | Use one SELECT query; with placeholders, write %% for a percent sign |
| The public link says not found | The link is off, expired or was renewed |
| AI Summary is not offered | Set up an AI provider in Settings > Insight Dashboard |
| The PDF has no header | Install the wkhtmltopdf version recommended by Odoo |

## 17. Frequently asked questions

**Do users see figures they are not allowed to see?**
No. Figures from Odoo records use each viewer's own access rights and record rules.

**Can one dashboard serve several teams?**
Yes. Header filters and the viewer's rights make the same dashboard show each team its own figures.

**Is an AI provider required?**
No. Templates, Quick Build and the item form work without AI.

**Which AI providers are supported?**
OpenAI, Anthropic, Google Gemini and services compatible with the OpenAI API, such as Mistral, Groq or a local Ollama.

**What is sent to the AI provider?**
For building: your description and the names and types of the fields of the chosen models. For summaries: the
figures shown on the dashboard. Nothing is sent until someone uses these features.

**Can I show data from outside Odoo?**
Yes, with SQL queries, JSON APIs and CSV or Excel files.

**Can I share a dashboard with people without an Odoo account?**
Yes, with the public link or the embed code.

**Can I move dashboards between databases?**
Yes. Export JSON or Export with Files, then Create > Import. Items whose model is not installed are listed and left
out.

**Does the dashboard refresh itself?**
Yes, when Auto Refresh is set in the dashboard settings.

**Does it work on phones?**
Yes. Cards stack on small screens.

**Can I add an existing Odoo report?**
Yes. Open the list, pivot, graph, kanban or calendar view and use Add to Insight Dashboard in the gear menu.

**Are numbers formatted for India?**
Yes. The Indian format shows lakh and crore.

## 18. Supported versions

Odoo 16.0, 17.0, 18.0, 19.0 and 20.0, one branch per version.

## 19. Version-specific limitations

- Icons follow the icon set of each Odoo version (Font Awesome on 16 to 19, Material Symbols on 20).
- The settings page and the Add to Insight Dashboard entry follow the layout of each version (favorites menu on 16,
  gear menu from 17).
- No other functional differences between the versions.

## 20. Technical information

Module axs_insight_dashboard, depends on mail. See TECHNICAL.md.

## 21. Release notes

1.0.0: first release for Odoo 16 to 20.

## 22. Support

AXSync, hunain@axsync.com, https://axsync.com. Please include the Odoo version, the steps and a screenshot.
