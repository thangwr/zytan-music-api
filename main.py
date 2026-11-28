
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from ytmusicapi import YTMusic
from yt_dlp import YoutubeDL
import re

app = FastAPI(title="Zytan Music API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

yt = YTMusic()

@app.get("/")
def home():
    return {"app": "Zytan Music API", "status": "online"}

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
                    a.get("name", "") for a in artists
                ),
                "duration": item.get("duration"),
                "videoId": video_id,
                "thumbnail": thumbnails[-1].get("url")
                if thumbnails else None,
                "url": "https://music.youtube.com/watch?v=" + video_id
            })

        return {"results": songs}

    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)[:800])

@app.get("/stream")
def stream(videoId: str = Query(..., min_length=11, max_length=11)):
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", videoId):
        raise HTTPException(status_code=400, detail="Invalid videoId")

    try:
        options = {
            "format": "bestaudio/best",
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "skip_download": True,
            "socket_timeout": 15,
        }

        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(
                f"https://www.youtube.com/watch?v={videoId}",
                download=False
            )

        audio_url = info.get("url")

        if not audio_url:
            raise RuntimeError("No audio URL returned")

        return {"url": audio_url}

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Stream error: {str(exc)[:800]}"
        )
