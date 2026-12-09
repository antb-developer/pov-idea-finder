# Data model (db/migrations/001_init.sql)

| Table | One row is | Notes |
|---|---|---|
| sources | a site in `workers/povideas/sources/registry.py` | `enabled` is set in the database (turn a noisy source off without a deploy) |
| raw_items | one feed entry | `status`: new → shortlisted / skipped / duplicate → processed / error. `body` only for official sources (trigger refuses media text). `potential` 1-5 from the shortlist |
| scrape_runs | one source in one collect run | `found`, `inserted`, `error` |
| ideas | one post idea | `kind` direct (needs `speaker` + `quote`) or indirect. `fact_quote` and `quote` are verified word for word in the article by code. `status`: new / use / maybe / skip / posted, set by the owner in the panel. `owner_notes` free text. `prompt_version` + `model` always stored |
| refinements | one "Refine with Claude" request | `request` = owner's ask; `result` JSON draft; `error` says why a draft was refused (e.g. invented quote) |
| pipeline_runs | one AI stage run | tokens used, errors |
| digests | the Telegram message of one IST day | sent once per day unless forced |

Dates: timestamps in UTC; `idea_date` is the IST day.
