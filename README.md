# POV Idea Finder

Every morning this finds post ideas for the Instagram page **shift.your.pov** in today's news, and sends a
short digest to the owner on Telegram. **It never posts anything anywhere.** The owner picks, we discuss,
then we design.

## What it does
```
06:30 IST, GitHub Actions "Daily ideas"
 1. COLLECT    RSS feeds (government, India, world, business, movies, sports, thinkers, podcasts)
               -> title, link, short teaser. Same article twice is stored once.
 2. SHORTLIST  cheap model rates every headline 1-5 for the page; same story from many outlets kept once
 3. IDEAS      strong model reads each shortlisted article and suggests:
                 direct   = an exact quote by a named person + hook + "Most people think" + shift line + caption
                 indirect = a POV-shift angle on the news itself
               CODE then checks: the fact sentence and the quote appear word for word in the article,
               the quote is 40 words or fewer, the speaker is named in the article. Anything else is dropped.
 4. DIGEST     top 12 ideas to Telegram, once per day
On demand (admin panel): "Refine with Claude" reworks one idea with the owner's notes; "Make post" lets the owner
pick slides or a single image, edit and APPROVE the text, then the "Make post images" workflow draws PNGs
(workers/povideas/render.py, brand fonts and logo in workers/assets/) for download. Nothing is ever posted.
```

## Guardrails (agreed with the owner)
- Sources are RSS feeds the sites publish for readers, government releases and published podcast show notes
  or transcripts. **No** Instagram or social-media scraping, **no** audio or video downloads, **no** logins or
  paywall bypass. robots.txt respected, 2 s between requests to a host, honest User-Agent.
- Media article text is read for one AI call and **never stored**; the database refuses it (trigger).
  Stored: title, link, a teaser of at most 600 characters, and short quotes with credit.
- **The AI never decides what is true.** It may only use the article in front of it; code verifies every
  quote. Memory is out of date by design: on 9 Dec 2026 a model "corrected" the owner that Warren Buffett was
  alive, when he had died on 1 Dec 2026. This tool exists to avoid exactly that.
- Sensitive stories (death, tragedy, religion, party politics) are flagged ⚠️ in the digest.

## Layout
```
workers/povideas/   sources/ (registry, fetch, parse)  ai/ (backends, schemas, stages, verify)
                    notify/telegram.py  db.py  config.py  run.py
workers/prompts/    shortlist.v1.md  ideas.v1.md  refine.v1.md   (versioned; version stored on every idea)
workers/tests/      offline tests with fixtures; database tests need TEST_DATABASE_URL
db/migrations/      numbered, forward-only SQL
.github/workflows/  daily, refine, probe, migrate, ci
```
Built on the patterns of Pakka GK: same fetcher, same AI backends (`claude -p` on the owner's plan by
default, or the API), same "quote must be in the source" check, same migration scripts.

## One-time setup
1. **Database.** Create a new free project at [supabase.com](https://supabase.com) (region Mumbai).
   Project → Connect → **Session pooler** string → GitHub secret `DATABASE_URL`.
2. **Tables.** Actions → "Apply database migrations" → Run workflow.
3. **Claude.** GitHub secret `CLAUDE_CODE_OAUTH_TOKEN`: on your computer run `claude setup-token` and paste
   the token (the same kind Pakka GK uses; GitHub cannot copy a secret between repos).
4. **Telegram.**
   - In Telegram open @BotFather → `/newbot` → name it (e.g. "POV Ideas") → copy the token
     → GitHub secret `TELEGRAM_BOT_TOKEN`.
   - Send your new bot any message, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser
     and copy `"chat":{"id": ...}` → GitHub secret `TELEGRAM_CHAT_ID`.
5. **Check the feeds.** Actions → "Probe sources" → Run. Every source should list recent headlines.
6. **First run.** Actions → "Daily ideas" → Run. The digest arrives on Telegram.
7. (After the panel is live) GitHub variable `PANEL_URL`, e.g. `https://pov.203-0-113-7.sslip.io`.

Secrets go in Settings → Secrets and variables → Actions. Never in code.

## Commands
```bash
cd workers && pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://user:pass@localhost/empty_db ../db/test.sh   # schema check (wipes that db)
TEST_DATABASE_URL=... python -m pytest -q
ruff check . && ruff format --check .
python -m povideas.run probe                    # read feeds, no database
python -m povideas.run daily                    # collect -> process -> digest
python -m povideas.run refine --id 3
```
