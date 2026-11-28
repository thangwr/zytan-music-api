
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


app = FastAPI(title="Zytan Music API", version="3.3")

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

        content = response.content

        if not content:
            raise RuntimeError("Cookies file is empty")

        with open(cookie_path, "wb") as file:
            file.write(content)

        os.chmod(cookie_path, 0o600)

        return True

    except Exception as exc:
        raise RuntimeError(
            "Google Drive error: " + str(exc)[:500]
        )


def create_cookie_file():
    temp = tempfile.NamedTemporaryFile(
        mode="wb",
        suffix=".txt",
        prefix="zytan-",
        delete=False
    )
    path = temp.name
    temp.close()

    try:
        download_cookies(path)
        return path
    except Exception:
        if os.path.exists(path):
            os.remove(path)
        raise


def get_youtube_info(video_id, cookie_path, list_formats=False):
    options = {
        "format": None if list_formats else "bestaudio/best",
        "quiet": True,
        "no_warnings": False,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 30,
        "cookiefile": cookie_path,
        "ignoreerrors": False,
    }

    with YoutubeDL(options) as ydl:
        return ydl.extract_info(
            f"https://www.youtube.com/watch?v={video_id}",
            download=False
        )


def extract_audio_format(info):
    audio_url = info.get("url")

    if audio_url and info.get("acodec") not in (None, "none"):
        return {
            "url": audio_url,
            "format_id": info.get("format_id"),
            "ext": info.get("ext"),
            "abr": info.get("abr"),
        }

    formats = info.get("formats") or []

    candidates = [
        item for item in formats
        if item.get("url")
        and item.get("acodec") not in (None, "none")
    ]

    if not candidates:
        return None

    candidates.sort(
        key=lambda item: item.get("abr") or 0,
        reverse=True
    )

    selected = candidates[0]

    return {
        "url": selected.get("url"),
        "format_id": selected.get("format_id"),
        "ext": selected.get("ext"),
        "abr": selected.get("abr"),
    }


@app.get("/")
def home():
    return {
        "app": "Zytan Music API",
        "status": "online",
        "version": "3.3"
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
        cookie_path = create_cookie_file()

        info = get_youtube_info(
            videoId,
            cookie_path,
            list_formats=False
        )

        selected = extract_audio_format(info)

        if not selected or not selected.get("url"):
            raise RuntimeError(
                "No audio format available. Check /debug"
            )

        return {
            "title": info.get("title"),
            "artist": info.get("uploader"),
            "videoId": videoId,
            "url": selected["url"],
            "format_id": selected["format_id"],
            "ext": selected["ext"],
            "abr": selected["abr"],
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


@app.get("/debug")
def debug(
    videoId: str = Query(..., min_length=11, max_length=11)
):
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", videoId):
        raise HTTPException(
            status_code=400,
            detail="Invalid videoId"
        )

    cookie_path = None

    try:
        cookie_path = create_cookie_file()

        # Lấy thông tin video và toàn bộ format,
        # không yêu cầu yt-dlp chọn một format cụ thể.
        info = get_youtube_info(
            videoId,
            cookie_path,
            list_formats=True
        )

        formats = info.get("formats") or []

        available = []

        for item in formats:
            available.append({
                "format_id": item.get("format_id"),
                "ext": item.get("ext"),
                "acodec": item.get("acodec"),
                "vcodec": item.get("vcodec"),
                "abr": item.get("abr"),
                "audio_only": (
                    item.get("acodec") not in (None, "none")
                    and item.get("vcodec") == "none"
                )
            })

        return {
            "videoId": videoId,
            "title": info.get("title"),
            "format_count": len(available),
            "formats": available
        }

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Debug error: " + str(exc)[:1000]
        )

    finally:
        if cookie_path and os.path.exists(cookie_path):
            try:
                os.remove(cookie_path)
            except OSError:
                pass

