#!/usr/bin/env python3
"""Generalized video producer v2.

Usage: python3 produce_video.py <spec.json>

Spec format:
{
  "slug": "flagship-v2",
  "voice_settings": {"stability": 0.5, "similarity_boost": 0.85, "style": 0.2},
  "sections": [
    {"id": "s1", "label": "TITLE CARD TEXT", "text": "narration...",
     "queries": ["pexels query", ...],
     "articles": ["https://news-url", ...]   // optional: shown as slow-pan screenshots
    }, ...
  ]
}

Pipeline: ElevenLabs TTS with word timestamps -> caption chunks as PNG overlays
-> Pexels b-roll + headless-Chrome article pans -> FFmpeg 1080p30 assembly.
Outputs: output/<slug>.mp4, output/<slug>.manifest.json (durations for chapters),
output/<slug>.srt (for YouTube CC upload).
"""
import base64
import json
import os
import re
import subprocess
import sys
import urllib.parse

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
UA = "Mozilla/5.0 (Macintosh) faceless-pipeline/1.0"

env = {}
with open(os.path.join(BASE, ".env")) as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k] = v


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit(f"FAILED: {' '.join(str(c) for c in cmd[:5])}...\n{r.stderr[-800:]}")
    return r


def probe(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "csv=p=0", path]).stdout.strip())


class Producer:
    def __init__(self, spec_path):
        self.spec = json.load(open(spec_path))
        self.slug = self.spec["slug"]
        self.work = os.path.join(BASE, "pipeline", "work", self.slug)
        self.outdir = os.path.join(BASE, "pipeline", "output")
        for d in (self.work, self.outdir):
            os.makedirs(d, exist_ok=True)
        self.used_ids = set()
        self.vs = self.spec.get("voice_settings",
                                {"stability": 0.5, "similarity_boost": 0.85, "style": 0.2})

    # ---------- audio ----------
    def tts(self, s):
        mp3 = os.path.join(self.work, s["id"] + ".mp3")
        tj = os.path.join(self.work, s["id"] + ".timing.json")
        if os.path.exists(mp3) and os.path.exists(tj):
            return mp3, json.load(open(tj))
        body = json.dumps({"text": s["text"], "model_id": "eleven_multilingual_v2",
                           "voice_settings": self.vs})
        r = run(["curl", "-sf", "-X", "POST",
                 f"https://api.elevenlabs.io/v1/text-to-speech/{env['ELEVENLABS_VOICE_ID']}"
                 f"/with-timestamps?output_format=mp3_44100_128",
                 "-H", f"xi-api-key: {env['ELEVENLABS_API_KEY']}",
                 "-H", "Content-Type: application/json", "-d", body])
        d = json.loads(r.stdout)
        with open(mp3, "wb") as f:
            f.write(base64.b64decode(d["audio_base64"]))
        json.dump(d["alignment"], open(tj, "w"))
        return mp3, d["alignment"]

    @staticmethod
    def chunks(text, align, max_chars=34):
        """Split narration into caption chunks with start/end times."""
        chars, starts, ends = (align["characters"],
                               align["character_start_times_seconds"],
                               align["character_end_times_seconds"])
        words, cur, t0 = [], "", None
        for ch, st, en in zip(chars, starts, ends):
            if t0 is None and not ch.isspace():
                t0 = st
            cur += ch
            if ch.isspace():
                if cur.strip():
                    words.append((cur.strip(), t0, en))
                cur, t0 = "", None
        if cur.strip():
            words.append((cur.strip(), t0, ends[-1]))
        out, buf, bs, be = [], "", None, None
        for w, st, en in words:
            if buf and len(buf) + 1 + len(w) > max_chars:
                out.append((buf, bs, be))
                buf, bs = "", None
            buf = (buf + " " + w).strip()
            bs = st if bs is None else bs
            be = en
        if buf:
            out.append((buf, bs, be))
        return out

    @staticmethod
    def _hex(h):
        h = (h or "#00E5FF").lstrip("#")
        return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

    def caption_pngs(self, s, chunks):
        from PIL import Image, ImageDraw, ImageFont
        style = self.spec.get("caption_style", "classic")
        accent = self._hex(self.spec.get("accent", "#00E5FF"))
        paths = []
        if style == "modern":
            # CapCut/reels style: big bold UPPERCASE, accent pill, punchy short bursts
            f = ImageFont.truetype(FONT, 88)
            for i, (text, _, _) in enumerate(chunks):
                disp = text.upper()
                p = os.path.join(self.work, f"{s['id']}_cap{i:03d}.png")
                img = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
                d = ImageDraw.Draw(img)
                bbox = d.textbbox((0, 0), disp, font=f)
                tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
                x, y = (1920 - tw) // 2, 1080 - 300
                px, py = 42, 26
                # accent pill with a soft dark drop shadow
                d.rounded_rectangle([x - px + 6, y - py + 8, x + tw + px + 6, y + th + py + 8],
                                    radius=28, fill=(0, 0, 0, 110))
                d.rounded_rectangle([x - px, y - py, x + tw + px, y + th + py],
                                    radius=28, fill=accent + (255,))
                # dark outline so white text pops on the accent fill
                for dx in (-3, 0, 3):
                    for dy in (-3, 0, 3):
                        d.text((x + dx, y + dy), disp, font=f, fill=(12, 12, 24, 255))
                d.text((x, y), disp, font=f, fill=(255, 255, 255, 255))
                img.save(p)
                paths.append(p)
            return paths
        # classic: white with dark outline
        f = ImageFont.truetype(FONT, 64)
        for i, (text, _, _) in enumerate(chunks):
            p = os.path.join(self.work, f"{s['id']}_cap{i:03d}.png")
            img = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            bbox = d.textbbox((0, 0), text, font=f)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            x, y = (1920 - tw) // 2, 1080 - 240
            for dx in (-3, 0, 3):
                for dy in (-3, 0, 3):
                    d.text((x + dx, y + dy), text, font=f, fill=(0, 0, 0, 235))
            d.text((x, y), text, font=f, fill=(255, 255, 255, 255))
            img.save(p)
            paths.append(p)
        return paths

    # Titles/step callouts use a DIFFERENT typeface + cyan color so they never
    # blend with the white Arial subtitles.
    TITLE_FONT = "/System/Library/Fonts/Supplemental/Futura.ttc"

    def _headline_png(self, path, text, size=56):
        from PIL import Image, ImageDraw, ImageFont
        accent = self._hex(self.spec.get("accent", "#00E5FF"))
        try:
            f = ImageFont.truetype(self.TITLE_FONT, size, index=2)  # Futura Bold
        except Exception:
            f = ImageFont.truetype(self.TITLE_FONT, size)
        img = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        bbox = d.textbbox((0, 0), text, font=f)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x, y = 90, 90
        d.rounded_rectangle([x - 24, y - 18, x + tw + 24, y + th + 30], radius=8,
                            fill=(10, 14, 26, 225))
        d.rectangle([x - 24, y - 18, x - 12, y + th + 30], fill=accent + (255,))
        d.text((x, y), text, font=f, fill=accent + (255,))
        img.save(path)
        return path

    def title_png(self, s):
        return self._headline_png(os.path.join(self.work, s["id"] + "_title.png"),
                                  s["label"])

    def callout_pngs(self, s):
        """Optional step callouts: spec section may carry
        "callouts": [{"text": "STEP 1: SAFE WORD", "start": 3.2, "end": 8.0}, ...]
        Rendered in the headline style (Futura + cyan) — distinct from subtitles."""
        out = []
        for i, c in enumerate(s.get("callouts", [])):
            p = self._headline_png(os.path.join(self.work, f"{s['id']}_call{i}.png"),
                                   c["text"], size=64)
            out.append((p, float(c["start"]), float(c["end"])))
        return out

    # ---------- visuals ----------
    def article_clip(self, s, url, idx):
        """Screenshot a news article and pre-render a 6s slow vertical pan clip."""
        shot = os.path.join(self.work, f"{s['id']}_art{idx}.png")
        clip = os.path.join(self.work, f"{s['id']}_art{idx}.mp4")
        if not os.path.exists(clip):
            run([CHROME, "--headless=new", "--disable-gpu", f"--screenshot={shot}",
                 "--window-size=1920,2400", "--hide-scrollbars",
                 "--virtual-time-budget=9000", url])
            if os.path.getsize(shot) < 40000:
                print(f"  WARN: thin screenshot for {url} — skipping", flush=True)
                return None
            run(["ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-i", shot, "-t", "6",
                 "-vf", "crop=1920:1080:0:'(ih-1080)*t/6',eq=brightness=-0.03",
                 "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p", clip])
        return clip

    def broll(self, s, need):
        clips, covered = [], 0.0
        for q in s["queries"] + ["cybersecurity dark technology"]:
            if covered >= need:
                break
            url = "https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
                {"query": q, "per_page": 6, "orientation": "landscape"})
            d = json.loads(run(["curl", "-s", "-H", f"Authorization: {env['PEXELS_API_KEY']}",
                                "-H", f"User-Agent: {UA}", url]).stdout)
            for v in d.get("videos", []):
                if covered >= need:
                    break
                if v["id"] in self.used_ids or v["duration"] < 5:
                    continue
                files = [f for f in v["video_files"]
                         if f.get("height") and 900 <= f["height"] <= 1200]
                files = files or sorted(v["video_files"], key=lambda f: -(f.get("height") or 0))
                path = os.path.join(self.work, f"{s['id']}_{v['id']}.mp4")
                if not os.path.exists(path):
                    run(["curl", "-sL", "-A", UA, "-o", path, files[0]["link"]])
                self.used_ids.add(v["id"])
                clips.append(path)
                covered += min(v["duration"], 6.0)
        if covered < need:
            sys.exit(f"{s['id']}: insufficient b-roll ({covered:.1f}s < {need:.1f}s)")
        return clips

    # ---------- assembly ----------
    def build_section(self, s):
        vo, align = self.tts(s)
        dur = probe(vo)
        mc = 18 if self.spec.get("caption_style") == "modern" else 34
        chunks = self.chunks(s["text"], align, max_chars=mc)
        caps = self.caption_pngs(s, chunks)
        title = self.title_png(s)

        art_clips = []
        for i, u in enumerate(s.get("articles", [])[:2]):
            c = self.article_clip(s, u, i)
            if c:
                art_clips.append(c)
        broll_need = max(2.0, dur - 6.0 * len(art_clips))
        clips = self.broll(s, broll_need)
        # articles go 2nd and 4th in the clip order
        for i, a in enumerate(art_clips):
            clips.insert(min(1 + 2 * i, len(clips)), a)

        fc, remaining = [], dur
        for i, c in enumerate(clips):
            take = min(6.0, remaining) if i < len(clips) - 1 else max(remaining, 1.0)
            remaining = max(0.0, remaining - take)
            fc.append(f"[{i}:v]trim=0:{take:.3f},setpts=PTS-STARTPTS,"
                      f"scale=1920:1080:force_original_aspect_ratio=increase,"
                      f"crop=1920:1080,fps=30[c{i}]")
        n = len(clips)
        fc.append("".join(f"[c{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[cat]")
        # title card then caption chain
        callouts = self.callout_pngs(s)
        fc.append(f"[cat][{n}:v]overlay=0:0:enable='between(t,0.3,4.2)'[t0]")
        prev = "t0"
        for i, (_, st, en) in enumerate(chunks):
            out = f"x{i}"
            fc.append(f"[{prev}][{n+1+i}:v]overlay=0:0:"
                      f"enable='between(t,{st:.3f},{en:.3f})'[{out}]")
            prev = out
        for i, (_, st, en) in enumerate(callouts):
            out = f"co{i}"
            fc.append(f"[{prev}][{n+1+len(caps)+i}:v]overlay=0:0:"
                      f"enable='between(t,{st:.3f},{en:.3f})'[{out}]")
            prev = out
        fc.append(f"[{prev}]trim=0:{dur:.3f}[vout]")

        seg = os.path.join(self.work, s["id"] + "_seg.mp4")
        cmd = (["ffmpeg", "-y"] + sum([["-i", c] for c in clips], [])
               + ["-i", title] + sum([["-i", c] for c in caps], [])
               + sum([["-i", p] for p, _, _ in callouts], [])
               + ["-i", vo, "-filter_complex", ";".join(fc),
                  "-map", "[vout]", "-map", f"{n+1+len(caps)+len(callouts)}:a",
                  "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                  "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
                  "-t", f"{dur:.3f}", seg])
        run(cmd)
        return seg, dur, chunks

    def produce(self):
        segs, manifest, srt_lines, offset, idx = [], [], [], 0.0, 1
        for s in self.spec["sections"]:
            print(f"{s['id']}: building...", flush=True)
            seg, dur, chunks = self.build_section(s)
            segs.append(seg)
            manifest.append({"id": s["id"], "label": s["label"], "duration": dur})
            for text, st, en in chunks:
                def ts(t):
                    h, rem = divmod(t, 3600)
                    m, sec = divmod(rem, 60)
                    return f"{int(h):02d}:{int(m):02d}:{int(sec):02d},{int((sec%1)*1000):03d}"
                srt_lines.append(f"{idx}\n{ts(offset+st)} --> {ts(offset+en)}\n{text}\n")
                idx += 1
            offset += dur
            print(f"{s['id']}: done ({dur:.1f}s)", flush=True)

        lst = os.path.join(self.work, "list.txt")
        with open(lst, "w") as f:
            for seg in segs:
                f.write(f"file '{seg}'\n")
        out = os.path.join(self.outdir, self.slug + ".mp4")
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst,
             "-vf", f"fade=t=in:st=0:d=0.5,fade=t=out:st={offset-0.8:.2f}:d=0.8",
             "-af", f"afade=t=out:st={offset-0.8:.2f}:d=0.8",
             "-c:v", "libx264", "-preset", "fast", "-crf", "20",
             "-c:a", "aac", "-b:a", "192k", out])
        json.dump(manifest, open(os.path.join(self.outdir, self.slug + ".manifest.json"), "w"))
        with open(os.path.join(self.outdir, self.slug + ".srt"), "w") as f:
            f.write("\n".join(srt_lines))
        print(f"\nDONE: {out} — {offset/60:.1f} min")


if __name__ == "__main__":
    Producer(sys.argv[1]).produce()
