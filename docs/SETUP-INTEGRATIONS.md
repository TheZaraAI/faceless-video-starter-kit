# Setup & Integrations

Every integration reads its credentials from a gitignored `.env` at the repo root.
Start with `cp .env.example .env`, then fill in the keys below. **Never commit `.env`.**

## Prerequisites
- Python 3.9+ and `pip install pillow`
- **FFmpeg** + **ffprobe** on PATH (`brew install ffmpeg` on macOS)
- **Google Chrome** (used headless for article screenshots)
- A font for on-screen text (the scripts default to macOS system fonts — change `FONT` / `TITLE_FONT` in `produce_video.py` for other OSes)

---

## 1. LLM — scriptwriting (Claude or Grok)
You write each video's section text with an LLM following `docs/SCRIPT-FORMULA.md`, then paste it into a spec. The pipeline itself doesn't call the LLM, so either provider works.
- **Claude (Anthropic):** console.anthropic.com → API keys → `ANTHROPIC_API_KEY`.
- **Grok (x.ai):** console.x.ai → API keys → `XAI_API_KEY`. Endpoint `https://api.x.ai/v1` is OpenAI-compatible; confirm the current best model at build time.

## 2. ElevenLabs — voiceover
- Sign up (Creator tier or higher unlocks professional voice cloning). Profile → **API Keys** → `ELEVENLABS_API_KEY`.
- Create your voice: Voices → Add Voice → **Professional Voice Cloning** for best quality (needs ~30+ min of clean audio; you record a consent line). Copy the voice ID → `ELEVENLABS_VOICE_ID`.
- The pipeline uses the **with-timestamps** endpoint to get word-level timing for subtitles.
- Scope the key to text-to-speech + voices/models/user read. Set a monthly character cap as a safety limit.
- **Gotcha:** check `/v1/user/subscription` for remaining characters before a batch; each ~1-min video ≈ 1–2K characters, a 6-min video ≈ 8K.

## 3. Pexels — B-roll
- pexels.com/api → sign up → key appears instantly → `PEXELS_API_KEY`.
- **Gotcha:** Pexels returns **HTTP 403** to the default Python user-agent. Always send a browser User-Agent (the scripts already do). Both the video and photo APIs use the same key.

## 4. HeyGen — talking avatar (optional but high-impact)
- Paid **Creator/Team** tier for API access. Settings → **API** → `HEYGEN_API_KEY`.
- Create your avatar: Avatars → Create → upload 2+ minutes of yourself looking at the camera, good lighting; record the consent clip.
- Fetch your `avatar_id` from `GET https://api.heygen.com/v2/avatars`.
- **Design rule:** drive the avatar with the ElevenLabs audio (audio-driven generation), not HeyGen's own TTS, so the voice is identical across avatar shots and B-roll shots.
- **Recommended layout:** avatar on-camera for the hook + CTA; B-roll + captions for the teaching middle. That "real face opens and closes it" structure is the biggest fix for the AI-generated look.

## 5. YouTube — upload + analytics
This needs a one-time OAuth. The **channel owner signs in manually** in their own browser.
1. In Google Cloud Console: create a project → enable **YouTube Data API v3** and **YouTube Analytics API**.
2. Configure the **OAuth consent screen** → External → and **Publish** it. (Leaving it in "Testing" expires the refresh token every 7 days.)
3. Create an **OAuth client ID** → type **Desktop app**. Put the client ID/secret in `.env` as `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`.
4. Run `python3 pipeline/youtube_oauth.py`. A browser opens; sign in with the account that **owns the channel**. You'll see a "Google hasn't verified this app" screen → Advanced → proceed (it's your own app). Approve the scopes. The refresh token is written to `.env` as `YOUTUBE_REFRESH_TOKEN`.
- **Gotcha:** until Google audits the app, API uploads land as **Private** regardless of the requested status. Publish manually in YouTube Studio, or submit the verification form to remove the limit.

## 6. Thumbnails (optional automation)
- Design by hand, or automate via the Canva Connect API (`CANVA_*`), or any image generator. `upload_video.py` just needs a 1280×720 PNG path.

---

## Upload spec format
`produce_video.py` writes `output/<slug>.mp4`, `<slug>.manifest.json`, and `<slug>.srt`.
Then create `specs/<slug>.upload.json`:
```json
{
  "video": "pipeline/output/my-video.mp4",
  "manifest": "pipeline/output/my-video.manifest.json",
  "thumbnail": "thumbnails/my-video.png",
  "title": "Keyword-Front-Loaded Title Under 60 Chars",
  "chapter_names": ["Hook", "Point 1", "Point 2", "CTA"],
  "description_body": "First 2 lines are the hook.\n\n{CHAPTERS}\n\nLinks + hashtags here.",
  "tags": ["primary keyword", "secondary", "..."]
}
```
`{CHAPTERS}` is replaced with auto-computed timestamps from the manifest. Do **not** set
`upload_cc` — subtitles are burned in; an uploaded caption track would double them.
