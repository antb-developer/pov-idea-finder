# POV Idea Finder: working rules

Daily news -> post ideas for the Instagram page shift.your.pov. Solo owner; review-only tool. Read README.md first.

## Golden rules
1. **Never invent or assume events.** Every idea rests on a sentence copied from today's source, checked by
   code. Do not "correct" a source from model memory; memory is older than the news.
2. **Nothing posts automatically.** The tool only suggests. Telegram goes to the owner only.
3. **Copyright.** Store titles, links, short teasers and quotes of 40 words or fewer, always with credit.
   Media article text is never stored (database trigger). No social-media scraping, no video/audio downloads.
4. **Polite fetching.** RSS feeds the sites publish, robots.txt, 2 s per host, honest User-Agent, no logins.
5. **Secrets** only in GitHub Actions secrets or a local `.env`.
6. **Keep it simple.** Fixed pipeline, plain code, versioned prompts. A prompt change gets a new version file.

## Post format (the owner's locked format)
3-slide carousel, one idea per slide, under 10 words each: hook question -> shift line -> exact quote + credit.
Single image: "Most people think X" -> SHIFT YOUR POV -> shifted line. Explanation in the caption.

## Commands
See README.md. Tests: `cd workers && TEST_DATABASE_URL=... python -m pytest -q`; lint `ruff check . && ruff format --check .`.
Source sites are not reachable from Claude's workspace: use the "Probe sources" workflow.

## Workflow
Branch from `main`, small PRs, one concern each. Never push directly to `main`.
