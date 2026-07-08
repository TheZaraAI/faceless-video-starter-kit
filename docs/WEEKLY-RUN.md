# Weekly Run — Scheduled Agent Playbook

Two recurring jobs run the channel with ~30 min/week of human review.

## Production run (e.g. Monday)
1. Pick the next N videos from your content calendar (the 90-day plan from Prompt 3).
2. For each, write a spec in `specs/<slug>.json` **following `docs/SCRIPT-FORMULA.md`** (read it first — it's the quality lever). Search for 1–4 current source URLs backing the key claims; put them in each section's `articles` array.
3. Produce: `python3 pipeline/produce_video.py specs/<slug>.json`.
4. Make a thumbnail (brand rule from Prompt 8), 1280×720 PNG.
5. Write `specs/<slug>.upload.json`, then `python3 pipeline/upload_video.py specs/<slug>.upload.json` → stages PRIVATE.
6. Update the content calendar (status + private link).
7. Notify the operator with the staged links + publish dates.

## Analytics run (e.g. Friday)
1. Pull per-video metrics from the YouTube Analytics API (views, estimatedMinutesWatched, averageViewDuration, averageViewPercentage, subscribersGained) for the last 7/28 days.
2. Compare to the channel baseline and prior weeks.
3. Summarize wins/lags in plain English and recommend ONE concrete adjustment for next week's titles/hooks/topics.

## Gotchas (carry these over)
- Pexels 403s on default user-agents → send a browser UA (scripts already do).
- Many FFmpeg builds lack `drawtext` → text is rendered as PNG overlays.
- Burned-in subtitles + uploaded CC track = double captions → burned-in only.
- Unverified YouTube API project → uploads stay Private → publish manually.
- Check LLM/ElevenLabs/HeyGen quota before a batch so you don't fail mid-run.
- Verify each voiceover for filler words/artifacts before assembly.
