
import os
import re
import stat

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from ytmusicapi import YTMusic
from yt_dlp import YoutubeDL

# ==============================
# ZYTAN MUSIC API
# ==============================

app = FastAPI(title="Zytan Music API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

yt = YTMusic()


# ==============================
# HOME
# ==============================

@app.get("/")
def home():
    return {
        "app": "Zytan Music API",
        "status": "online",
        "version": "2.0"
    }


# ==============================
# SEARCH MUSIC
# ==============================

@app.get("/search")
def search(q: str = Query(..., min_length=1, max_length=200)):
    try:
        results = yt.search(q, filter="songs")
        songs = []

        for item in results[:20]:
            artists = item.get("artists", [])
            thumbnails = item.get("thumbnails", [])
            video_id = item.get("videoId")

            if not video_id:
                continue

            songs.append({
                "title": item.get("title"),
                "artist": ", ".join(
                    artist.get("name", "")
                    for artist in artists
                ),
                "duration": item.get("duration"),
                "videoId": video_id,
                "thumbnail": (
                    thumbnails[-1].get("url")
                    if thumbnails else None
                ),
                "url": (
                    "https://music.youtube.com/watch?v="
                    + video_id
                )
            })

        return {"results": songs}

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Search error: {str(exc)[:500]}"
        )


# ==============================
# STREAM MUSIC
# ==============================

@app.get("/stream")
def stream(
    videoId: str = Query(
        ...,
        min_length=11,
        max_length=11
    )
):
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", videoId):
        raise HTTPException(
            status_code=400,
            detail="Invalid videoId"
        )

    cookie_text = os.getenv("YOUTUBE_COOKIES", "").strip()

    if not cookie_text:
        raise HTTPException(
            status_code=500,
            detail="Missing YOUTUBE_COOKIES environment variable"
        )

    cookie_path = "/tmp/zytan-cookies.txt"

    try:
        # Write cookies to temporary file
        with open(
            cookie_path,
            "w",
            encoding="utf-8",
            newline="\n"
        ) as cookie_file:
            cookie_file.write(cookie_text + "\n")

        os.chmod(cookie_path, stat.S_IRUSR | stat.S_IWUSR)

        options = {
            "format": "bestaudio/best",
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "skip_download": True,
            "socket_timeout": 15,
            "cookiefile": cookie_path,
        }

        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(
                f"https://www.youtube.com/watch?v={videoId}",
                download=False
            )

        audio_url = info.get("url")

        if not audio_url:
            raise RuntimeError("No audio URL returned")

        return {
            "title": info.get("title"),
            "url": audio_url,
            "videoId": videoId
        }

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Stream error: {str(exc)[:800]}"
        )

    finally:
        # Remove temporary cookies file
        try:
            if os.path.exists(cookie_path):
                os.remove(cookie_path)
        except OSError:
            pass
