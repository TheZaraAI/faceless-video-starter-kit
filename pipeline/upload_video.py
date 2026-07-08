#!/usr/bin/env python3
"""Generalized YouTube uploader.

Usage: python3 upload2.py <meta.json>

meta.json:
{
  "video": "pipeline/output/slug.mp4",
  "manifest": "pipeline/output/slug.manifest.json",   // for chapter timestamps
  "srt": "pipeline/output/slug.srt",                  // optional closed captions
  "thumbnail": "thumbnails/x.png",
  "title": "...",
  "chapter_names": ["...", ...],                      // same order as manifest sections
  "description_body": "... {CHAPTERS} ...",           // {CHAPTERS} placeholder
  "tags": ["..."]
}
Uploads PRIVATE with metadata + thumbnail + captions.
"""
import json
import os
import subprocess
import sys
import uuid

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

env = {}
with open(os.path.join(BASE, ".env")) as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k] = v


def token():
    r = subprocess.run(["curl", "-s", "-X", "POST", "https://oauth2.googleapis.com/token",
                        "-d", f"client_id={env['GOOGLE_CLIENT_ID']}&client_secret={env['GOOGLE_CLIENT_SECRET']}"
                              f"&refresh_token={env['YOUTUBE_REFRESH_TOKEN']}&grant_type=refresh_token"],
                       capture_output=True, text=True)
    return json.loads(r.stdout)["access_token"]


def fmt(t):
    m, s = divmod(int(t), 60)
    return f"{m}:{s:02d}"


def main():
    meta = json.load(open(sys.argv[1]))
    p = lambda k: os.path.join(BASE, meta[k])
    access = token()

    manifest = json.load(open(p("manifest")))
    starts, acc = [], 0.0
    for m in manifest:
        starts.append(acc)
        acc += m["duration"]
    names = meta.get("chapter_names") or [m["label"].title() for m in manifest]
    chapters = "\n".join(f"{fmt(t)} {n}" for t, n in zip(starts, names))
    desc = meta["description_body"].replace("{CHAPTERS}", chapters)

    body = {
        "snippet": {"title": meta["title"], "description": desc, "tags": meta["tags"],
                    "categoryId": "28", "defaultLanguage": "en", "defaultAudioLanguage": "en"},
        "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False},
    }
    bp = p("video") + ".meta.tmp.json"
    json.dump(body, open(bp, "w"))
    size = os.path.getsize(p("video"))
    r = subprocess.run(["curl", "-s", "-i", "-X", "POST",
                        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                        "-H", f"Authorization: Bearer {access}",
                        "-H", "Content-Type: application/json; charset=UTF-8",
                        "-H", f"X-Upload-Content-Length: {size}",
                        "-H", "X-Upload-Content-Type: video/mp4", "-d", "@" + bp],
                       capture_output=True, text=True)
    loc = next((l.split(":", 1)[1].strip() for l in r.stdout.splitlines()
                if l.lower().startswith("location:")), None)
    if not loc:
        sys.exit("No upload URL:\n" + r.stdout[-1200:])
    r = subprocess.run(["curl", "-s", "-X", "PUT", loc, "-H", f"Authorization: Bearer {access}",
                        "-H", "Content-Type: video/mp4", "--data-binary", "@" + p("video")],
                       capture_output=True, text=True)
    vid = json.loads(r.stdout).get("id")
    if not vid:
        sys.exit("Upload failed:\n" + r.stdout[-1200:])
    print(f"UPLOADED https://youtube.com/watch?v={vid}")
    os.remove(bp)

    # thumbnail
    r = subprocess.run(["curl", "-s", "-X", "POST",
                        f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}",
                        "-H", f"Authorization: Bearer {access}", "-H", "Content-Type: image/png",
                        "--data-binary", "@" + p("thumbnail")], capture_output=True, text=True)
    print("thumbnail:", "ERROR " + r.stdout[:200] if '"error"' in r.stdout[:200] else "ok")

    # closed captions (multipart/related)
    # DISABLED by default since subtitles are burned into the video — an uploaded
    # CC track doubles the text for CC-on viewers.
    # Set "upload_cc": true in meta to override.
    if meta.get("upload_cc") and meta.get("srt") and os.path.exists(p("srt")):
        boundary = uuid.uuid4().hex
        snippet = json.dumps({"snippet": {"videoId": vid, "language": "en", "name": "English"}})
        srt = open(p("srt"), "rb").read()
        mp = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{snippet}\r\n"
              f"--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n").encode() \
             + srt + f"\r\n--{boundary}--\r\n".encode()
        mpf = p("video") + ".cap.tmp"
        open(mpf, "wb").write(mp)
        r = subprocess.run(["curl", "-s", "-X", "POST",
                            "https://www.googleapis.com/upload/youtube/v3/captions?part=snippet&uploadType=multipart",
                            "-H", f"Authorization: Bearer {access}",
                            "-H", f"Content-Type: multipart/related; boundary={boundary}",
                            "--data-binary", "@" + mpf], capture_output=True, text=True)
        print("captions:", "ERROR " + r.stdout[:200] if '"error"' in r.stdout[:300] else "ok")
        os.remove(mpf)

    print(vid)


if __name__ == "__main__":
    main()
