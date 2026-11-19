# HiFlatmate question pages (format v1)

One JSON file per page: `content/questions/<slug>.json` → `/bangalore/questions/<slug>/`.
Content: the questions session. Rendering: the site build (hf-seo-build), with `content/faqs/faq_rules.py`
(`load_questions`, `page_metrics`, `fill`, `table`, `match`). `/bangalore/questions/` is the hub.

## Why a page exists
Only questions with their own search demand (Google India suggestions, Reddit volume) AND a renting decision or a trust need.
No page per area × question: area data stays on area pages.

## Fields

| Field | Meaning |
|---|---|
| `slug` | URL part, lowercase, hyphens |
| `status` | `ready` (built) or `draft` (skipped) |
| `order`, `topic` | hub order and hub group: Rent, Deposit, Choosing, Finding, Trust, Agreement, Living |
| `title` | SEO title, at most 60 characters, no site name (the build adds " \| HiFlatmate") |
| `h1` | the question, as people ask it |
| `description` | meta description, at most 155 characters, no live numbers |
| `answer` | the answer in 1 to 2 sentences, answer first; may hold `{metric}` placeholders |
| `needs` | `{metric: min}`: the page is skipped when a minimum is not met |
| `metrics_on` | `all` (default: every live place) or `listing` (only the places the listing spec matches) |
| `sections` | list of `{h2, md, table?, needs?}`. `md` = markdown (## not allowed; ### lists, tables, **bold**, links), may hold placeholders. `table` = a name from faq_rules.table(): area_rooms, budget_bands, deposit_months, extras, room_features, flat_bhk, who_for, move_in, kinds; it is drawn after the md. A section whose `needs` fail or whose md has an unfilled placeholder is left out. |
| `listing` | `{heading, spec, app}`: the live listing module (spec keys in faq_rules.match: kind, max_rent, min_rent, for, areas or "$cheap_areas", dep_months_max, ready_now, bhk, ideal, sort) and the app query for "See all" |
| `alert` | `{text, app}`: alert sign-up; `app` ends in `alert=1` |
| `links` | `[{href, text}]` to area, near, filter, rent report and guide pages; the build drops a link whose page is not built |
| `guide` | `{href, text}` the long article, when one exists |
| `faq_ids` | ids of written items in content/faqs/*.json to show as "More questions" |
| `method` | one sentence on where the numbers come from |
| `updated`, `author` | date the text last changed; "Akhilesh Khajuria, founder of HiFlatmate" (Article JSON-LD Person) |
| `related` | up to 5 other question slugs |
| `checked`, `sources` | date the facts were checked; URLs of outside sources used |

## Placeholders
Every metric in content/faqs/README.md, plus: `under5_n`, `any_n`, `couples_n`, `flats_n`, `match_n` (places the listing spec matches),
`cheap_list` (the 3 areas with the lowest typical room rent). Money metrics print as ₹12,345.

## Writing rules
Plain friendly English. The answer comes first. No claims we cannot prove; numbers only through placeholders (they update every sync)
or with a stated source and date. No made-up urgency. Never name or quote real posters or Reddit users. No claims about other companies.
