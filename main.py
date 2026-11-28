
import os
import re
import json
import tempfile

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from ytmusicapi import YTMusic
from yt_dlp import YoutubeDL

from google.oauth2 import service_account
from google.auth.transport.requests import AuthorizedSession


app = FastAPI(title="Zytan Music API", version="3.2")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

yt = YTMusic()

DRIVE_FILE_ID = os.getenv("GOOGLE_DRIVE_FILE_ID", "")
GOOGLE_SERVICE_ACCOUNT_JSON = os.getenv(
    "GOOGLE_SERVICE_ACCOUNT_JSON", ""
)


def download_cookies(cookie_path):
    if not GOOGLE_SERVICE_ACCOUNT_JSON:
        raise RuntimeError("Missing GOOGLE_SERVICE_ACCOUNT_JSON")

    if not DRIVE_FILE_ID:
        raise RuntimeError("Missing GOOGLE_DRIVE_FILE_ID")

    try:
        service_info = json.loads(GOOGLE_SERVICE_ACCOUNT_JSON)

        credentials = service_account.Credentials.from_service_account_info(
            service_info,
            scopes=[
                "https://www.googleapis.com/auth/drive.readonly"
            ]
        )

        session = AuthorizedSession(credentials)

        url = (
            f"https://www.googleapis.com/drive/v3/files/"
            f"{DRIVE_FILE_ID}?alt=media"
        )

        response = session.get(url, timeout=30)
        response.raise_for_status()

        cookie_content = response.content

        if not cookie_content:
            raise RuntimeError("Downloaded cookies file is empty")

        with open(cookie_path, "wb") as file:
            file.write(cookie_content)

        os.chmod(cookie_path, 0o600)

        return True

    except Exception as exc:
        raise RuntimeError(
            "Google Drive error: " + str(exc)[:500]
        )


@app.get("/")
def home():
    return {
        "app": "Zytan Music API",
        "status": "online",
        "version": "3.2"
    }


@app.get("/search")
def search(
    q: str = Query(..., min_length=1, max_length=200)
):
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
            detail="Search error: " + str(exc)[:500]
        )


@app.get("/stream")
def stream(
    videoId: str = Query(..., min_length=11, max_length=11)
):
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", videoId):
        raise HTTPException(
            status_code=400,
            detail="Invalid videoId"
        )

    cookie_path = None

    try:
        # Tạo file cookies riêng cho từng request
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".txt",
            prefix="zytan-cookies-",
            delete=False
        ) as temp_file:
            cookie_path = temp_file.name

        # Tải cookies từ Google Drive
        download_cookies(cookie_path)

        # Không ép YouTube client
        options = {
            "format": "bestaudio/best",
            "quiet": True,
            "no_warnings": False,
            "noplaylist": True,
            "skip_download": True,
            "socket_timeout": 30,
            "cookiefile": cookie_path,
        }

        youtube_url = (
            f"https://www.youtube.com/watch?v={videoId}"
        )

        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(
                youtube_url,
                download=False
            )

        audio_url = info.get("url")

        # Tìm format có âm thanh nếu URL chính không có
        if not audio_url:
            formats = (
                info.get("requested_formats")
                or info.get("formats")
                or []
            )

            candidates = [
                fmt for fmt in formats
                if fmt.get("acodec") not in (None, "none")
                and fmt.get("url")
            ]

            if candidates:
                candidates.sort(
                    key=lambda fmt: (
                        fmt.get("abr") or 0
                    ),
                    reverse=True
                )

                audio_url = candidates[0]["url"]

        if not audio_url:
            raise RuntimeError(
                "No audio format available from YouTube"
            )

        return {
            "title": info.get("title"),
            "artist": info.get("uploader"),
            "videoId": videoId,
            "url": audio_url
        }

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Stream error: " + str(exc)[:800]
        )

    finally:
        if cookie_path and os.path.exists(cookie_path):
            try:
                os.remove(cookie_path)
            except OSError:
                pass
