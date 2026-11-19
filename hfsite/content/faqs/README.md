# HiFlatmate FAQ files (format v1)

Owner of the content: the questions session. Owner of the rendering: the site build (hf-seo-build).
The build reads these files on every run, so live-data answers stay true after every sync.

## Files

| File | Page(s) | Kind |
|---|---|---|
| `rules.json` | area, area-female, metro, office, college, filter, city, listing pages | live-data answer rules (computed per page) |
| `city.json` | `/bangalore/` | written |
| `filters.json` | `/bangalore/<filter>/` (female, male, rooms, whole-flats, pg, under-15000) | written, keyed by filter slug |
| `areas.json` | `/bangalore/<area>/` | written, keyed by the area NAME as in data (e.g. "HSR Layout"); added after `area_texts.json` faqs |
| `near.json` | `/bangalore/near/<slug>/` | written, keyed by page type: `metro`, `office`, `college` |
| `listing.json` | every place page `/bangalore/<area>/<place>/` | written, same for all place pages |
| `static.json` | `/pricing/`, `/safety/`, `/how-it-works/`, `/bangalore/rent-report/`, `/guides/` | written, keyed by path |

## Written FAQ item

```json
{"id": "pg-vs-flat", "q": "Should I choose a PG or a shared flat?", "a": "Plain text answer, answer first, 2-4 sentences.",
 "link": {"href": "/guides/pg-or-shared-flat-bangalore/", "text": "PG or shared flat: costs and trade-offs"}}
```

- `id`: unique inside its file; stable (used to merge, replace or drop).
- `q`, `a`: plain text. No HTML, no markdown. `a` may contain placeholders `{name}` (see below).
- `link` (optional): render after the answer as a normal link. The build drops the link when its target is not a page of the same build (e.g. a guide that is not approved yet).
- `replaces` (optional): id of a question the code makes today that this item replaces (see "Existing questions").
- Order in the file = order on the page.

Placeholders in written items: `{area}` (area name), `{name}` (station, office or college short name), `{updated}` (the "Updated" date string).
No number may be hard-coded in a written answer, except fixed facts (₹499, ₹699, 30 days, 3 months).

## Live-data rule (`rules.json`)

```json
{"id": "deposit-months", "pages": ["area", "metro", "office", "college", "city"],
 "q": "How many months of rent is the deposit in {place}?",
 "needs": {"dep_n": 5},
 "a": "The typical deposit for a single room in {place} is {dep_months} months of rent ({dep_median}). {dep_le2_pct}% of these posts ask for 2 months or less. Based on {dep_n} live posts, updated {updated}.",
 "parts": [{"needs": {"x_n": 5}, "a": "Extra sentence only when x_n >= 5."}]}
```

- `pages`: page types where the rule runs. `{place}` = area name, "{station} metro", office name, college name, or "Bangalore" for `city`.
- `needs`: every metric listed must be >= the number given, otherwise the rule is skipped on that page (no question shown). Never show a question with a missing number.
- `parts` (optional): extra sentences, each with its own `needs`; append in order when met.
- `unless` (optional): skip the rule when every minimum in it is met (e.g. `{"veg_n": 3}`).
- `q_near` (optional): question text used on metro, office and college pages instead of `q`.
- `replaces` (optional): a code question id or a list of ids; the rule takes the place of the first one present on the page.
- Placeholders `{at_place}` / `{At_place}`: "in <area>" / "In <area>" on area and city pages, "near <name>" / "Near <name>" on metro, office and college pages.
- Each rule runs on the page's own place set `rs` (the same set the page lists: area places, places within the page radius, the filter's places, all LIVE for city).

### Metrics (all computed on `rs`; money is shown with `money()`)

Rooms = `kind == "Room in shared flat"` with a `rent`. Flats = `kind == "Whole flat for rent"`.

| Metric | Definition |
|---|---|
| `n` | number of places in `rs` |
| `rooms_n` | rooms with a rent |
| `room_median`, `room_p25`, `room_p75`, `room_min`, `room_max` | single-room rent; median and quartiles rounded to ₹100 |
| `city_room_median` | the same median over all LIVE |
| `room_vs_city` | text: "about the same as" if \|room_median − city_room_median\| < 5% of city, else "higher than" / "lower than" |
| `room_vs_city_pct` | absolute % difference, integer |
| `room_vs_city_txt` | "about the same as" or "<pct>% higher than" / "<pct>% lower than" |
| `dep_n` | rooms with both `rent` and `depositAmt` |
| `dep_median` | median `depositAmt` of those rooms, rounded to ₹1,000 |
| `dep_months` | median of `depositAmt / rent` for those rooms, rounded to 0.5 and shown as "2", "2.5", "3" |
| `dep_le2_pct` | % of those rooms with ratio <= 2.0, integer |
| `women_n`, `men_n` | places with `for == "Female"` / `"Male"` |
| `women_room_n`, `women_room_median` | rooms with `for == "Female"`: count and median rent |
| `bath_n`, `bath_att_n`, `bath_att_median`, `bath_com_median` | rooms with `bath` set; with `bath == "Attached"`; median rent of attached / common-bath rooms |
| `furn_n`, `furn_median`, `semi_n`, `semi_median` | rooms with `furn == "Fully furnished"` / `"Semi furnished"`: count and median rent |
| `flat1_n`, `flat1_median`, `flat2_n`, `flat2_median`, `flat3_n`, `flat3_median` | whole flats with rent and `bhk` 1BHK / 2BHK / 3BHK |
| `maint_n`, `maint_median` | places whose `costs.maintenance` is a number > 0; median, rounded to ₹100 |
| `cook_n`, `cook_median`, `maid_n`, `maid_median` | same for `costs.cook`, `costs.maid` |
| `setup_n`, `setup_median` | rooms whose `costs.setup_cost` is a number > 0; median rounded to ₹500 |
| `ready_n` | places whose `avail` date is on or before today + 3 days (move in now) |
| `month_n`, `next_month_n`, `next_month_name` | places with `avail` inside the current calendar month (after today + 3 days) / the next calendar month; month name e.g. "December" |
| `metro_top`, `metro_top_n` | most common `metro` (nearest station) in `rs` and its count |
| `metro_km_median` | median `metroKm` over places that have it and no `metroApprox` (exact location only), 1 decimal |
| `metro_1km_n` | same exact-location places with `metroKm <= 1.0` |
| `veg_n` | places with tag "Veg only" or a rule containing "Vegetarian only" / "Vegetarian flatmate" / "Vegetarian preferred" |
| `nonveg_n` | places with tag "Non-veg OK" or a rule containing "Non-veg" / "No food restrictions" |
| `pets_n` | places with tag "Pet friendly" or "Pets at home", or rule "Pets allowed" |
| `gated_n`, `gated_pct` | places with `home == "Gated society"`; % of `n` |
| `pg_n`, `pg_median` | `kind == "PG / co-living"`; median rent |
| `ranked_areas_n`, `cheap_areas`, `dear_areas` | over all LIVE (same on every page): areas with >= 5 priced rooms, ranked by median room rent; text of the 3 lowest / 3 highest, e.g. "Marathahalli (₹10,800), Balagere (₹13,200) and Mahadevapura (₹13,000)" |
| `under10_n`, `under15_n` | priced rooms with rent <= ₹10,000 / <= ₹15,000 |
| `this_rent`, `area_room_median`, `area_rooms_n`, `this_vs_area_txt`, `this_dep_months` | listing pages only: `rule_items(..., this=place)` with rs = the area's places. Median of the OTHER priced rooms in the area; text "about the same as" / "12% above" / "8% below"; this place's deposit in months |
| `updated` | the page's "Updated" date string |

If a metric is not computable (no data), it counts as 0 for `needs`.

## Existing questions in code

`area_faqs()` (build_site.py), `_faqs_near()` and the `faq_x` lists (seo_layer.py), `NEED_TEXT` (build_site.py) and `area_texts.json` faqs stay unless an item here has `replaces`. Items with `replaces` take the place (same position) of the code question with that id. Ids of code questions are listed in `rules.json` under `"code_ids"`.

## Rendering

- Visible answer is what counts. Use the existing `faq_block()` look (details/summary).
- Call `faq_rules.select(code_items, rules, written, tail, F, limit=16)`: it drops `drop_code_ids`, applies `replaces`, removes repeated questions and trims to 16 by `rank` (3 first, then 2, from the end). Code questions get rank 1; `tail` (area_texts.json faqs) always stays.
- `rank` (optional, default 2) on rules and written items: 1 = keep, 2 = normal, 3 = optional.
- Same `q` text twice on one page: keep the first.
- FAQPage JSON-LD is optional (Google stopped FAQ rich results in May 2026); if you add it, it must contain exactly the visible text.
