# Faceless Video Pipeline — Starter Kit

An automated pipeline that turns a topic into a finished, SEO-optimized YouTube video with
AI voiceover, matched B-roll, word-timed subtitles, on-screen article citations, and optional
talking-avatar segments — then uploads it (private) with title, description, chapters, tags,
and thumbnail. Runs on a weekly schedule or on demand.

> This is a sanitized, credentials-free template. Bring your own API keys (see `.env.example`).
> No secrets or personal data are included in this repo — keep it that way.

## What it does

```
Topic (from a content calendar)
  → Script          (LLM: Claude or Grok — writes to the hook + beat formula)
  → Voiceover       (ElevenLabs voice clone, with word-level timestamps)
  → Avatar (opt.)   (HeyGen talking-avatar, lip-synced to the voiceover audio)
  → B-roll          (Pexels, topic-matched per section)
  → Article shots   (headless Chrome screenshots of cited sources, slow-pan)
  → Assembly        (FFmpeg: 1080p/30fps, section titles + burned-in subtitles + fades)
  → Thumbnail       (Canva API or your designer)
  → Upload          (YouTube Data API — staged PRIVATE with full metadata)
  → Analytics       (YouTube Analytics API — weekly report + recommendations)
```

## Repo layout

| Path | What's in it |
|---|---|
| `docs/SETUP-INTEGRATIONS.md` | How to get every API key and wire each integration (Pexels, HeyGen, YouTube OAuth, ElevenLabs, LLM) |
| `docs/SCRIPT-FORMULA.md` | The evidence-based hook + beat structure every script must follow |
| `docs/STYLE-RULES.md` | Visual rules (B-roll matching, caption styles, on-screen text) |
| `docs/WEEKLY-RUN.md` | The playbook a scheduled agent follows each week |
| `prompts/STRATEGY-PROMPTS.md` | The 9 reusable strategy prompts (niche → plan → hooks → SEO → monetization → repurposing → thumbnails → audit) |
| `pipeline/produce_video.py` | Spec → finished MP4 (VO, B-roll, article shots, captions, titles) |
| `pipeline/upload_video.py` | MP4 → YouTube (private, metadata, chapters, thumbnail) |
| `pipeline/youtube_oauth.py` | One-time OAuth to capture the YouTube refresh token |
| `specs/example-video.json` | A template video spec — copy and edit per video |
| `.env.example` | Every environment variable the pipeline reads |

## Quick start

1. `cp .env.example .env` and fill in your keys (see `docs/SETUP-INTEGRATIONS.md`).
2. Install prerequisites: **FFmpeg**, **Python 3.9+**, `pip install pillow`. (Headless **Google Chrome** for article screenshots.)
3. Run the one-time YouTube auth: `python3 pipeline/youtube_oauth.py` (opens a browser; sign in with the channel's Google account).
4. Copy `specs/example-video.json` to `specs/my-video.json`, edit the sections.
5. Produce: `python3 pipeline/produce_video.py specs/my-video.json` → `pipeline/output/my-video.mp4`.
6. Write an upload spec (see the example in `SETUP-INTEGRATIONS.md`) and run `python3 pipeline/upload_video.py specs/my-video.upload.json`.

## Tech stack & swappability

- **LLM:** Claude (Anthropic) or Grok (x.ai) — both work for scriptwriting; x.ai is OpenAI-API-compatible. Scripts here are LLM-agnostic (you generate the section text, the pipeline renders it).
- **Voice:** ElevenLabs (professional voice clone recommended for quality).
- **Avatar (optional):** HeyGen — drive it with the ElevenLabs audio so the voice stays consistent across avatar and B-roll shots.
- **B-roll:** Pexels (free). Swap to Storyblocks/Artgrid for premium footage.
- **Assembly:** FFmpeg + Pillow (text overlays). Note: many FFmpeg builds lack the `drawtext` filter — this pipeline renders all text as PNG overlays to avoid that.

## Notes on quality (hard-won)

- Match B-roll to the narration topic **moment-to-moment** — mismatched stock footage is the #1 reason a video "looks AI-generated."
- Put a real face on screen (HeyGen avatar) for the hook + CTA — the single biggest leap out of the "AI content" look.
- Burned-in subtitles only; do **not** also upload a caption track (double subtitles for CC-on viewers).
- Unverified YouTube API projects force uploads to **Private** until Google audits the app — publish manually until then.
