
import os
import re
import json

import requests
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from ytmusicapi import YTMusic
from yt_dlp import YoutubeDL

from google.oauth2 import service_account
from google.auth.transport.requests import AuthorizedSession


# =====================================
# ZYTAN MUSIC API
# =====================================

app = FastAPI(
    title="Zytan Music API",
    version="3.0"
)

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

COOKIE_PATH = "/tmp/zytan-cookies.txt"


# =====================================
# GOOGLE DRIVE AUTHENTICATION
# =====================================

def download_cookies():

    if not GOOGLE_SERVICE_ACCOUNT_JSON:
        raise RuntimeError(
            "Missing GOOGLE_SERVICE_ACCOUNT_JSON"
        )

    if not DRIVE_FILE_ID:
        raise RuntimeError(
            "Missing GOOGLE_DRIVE_FILE_ID"
        )

    try:
        service_info = json.loads(
            GOOGLE_SERVICE_ACCOUNT_JSON
        )

        credentials = (
            service_account.Credentials
            .from_service_account_info(
                service_info,
                scopes=[
                    "https://www.googleapis.com/auth/drive.readonly"
                ]
            )
        )

        session = AuthorizedSession(credentials)

        url = (
            "https://www.googleapis.com/drive/v3/files/"
            + DRIVE_FILE_ID
            + "?alt=media"
        )

        response = session.get(
            url,
            timeout=30
        )

        response.raise_for_status()

        cookie_content = response.content

        if not cookie_content:
            raise RuntimeError(
                "Downloaded cookies file is empty"
            )

        with open(COOKIE_PATH, "wb") as f:
            f.write(cookie_content)

        os.chmod(COOKIE_PATH, 0o600)

        return True

    except Exception as exc:
        raise RuntimeError(
            "Google Drive error: "
            + str(exc)[:500]
        )


# =====================================
# HOME
# =====================================

@app.get("/")
def home():

    return {
        "app": "Zytan Music API",
        "status": "online",
        "version": "3.0"
    }


# =====================================
# SEARCH MUSIC
# =====================================

@app.get("/search")
def search(
    q: str = Query(
        ...,
        min_length=1,
        max_length=200
    )
):

    try:

        results = yt.search(
            q,
            filter="songs"
        )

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

        return {
            "results": songs
        }

    except Exception as exc:

        raise HTTPException(
            status_code=502,
            detail="Search error: " + str(exc)[:500]
        )


# =====================================
# STREAM MUSIC
# =====================================

@app.get("/stream")
def stream(
    videoId: str = Query(
        ...,
        min_length=11,
        max_length=11
    )
):

    if not re.fullmatch(
        r"[A-Za-z0-9_-]{11}",
        videoId
    ):

        raise HTTPException(
            status_code=400,
            detail="Invalid videoId"
        )

    try:

        # Download private cookies from Google Drive
        download_cookies()

        options = {

            "format": "bestaudio/best",

            "quiet": True,

            "no_warnings": True,

            "noplaylist": True,

            "skip_download": True,

            "socket_timeout": 20,

            "cookiefile": COOKIE_PATH,

        }

        with YoutubeDL(options) as ydl:

            info = ydl.extract_info(
                f"https://www.youtube.com/watch?v={videoId}",
                download=False
            )

        audio_url = info.get("url")

        if not audio_url:

            formats = (
                info.get("requested_formats")
                or info.get("formats")
                or []
            )

            candidates = [
                item for item in formats
                if item.get("acodec") != "none"
                and item.get("url")
            ]

            if candidates:
                audio_url = candidates[-1]["url"]

        if not audio_url:

            raise RuntimeError(
                "No audio stream returned"
            )

        return {

            "title": info.get("title"),

            "artist": info.get("uploader"),

            "videoId": videoId,

            "url": audio_url,

        }

    except Exception as exc:

        raise HTTPException(
            status_code=502,
            detail="Stream error: " + str(exc)[:800]
        )

    finally:

        # Remove temporary cookies file
        try:

            if os.path.exists(COOKIE_PATH):
                os.remove(COOKIE_PATH)

        except OSError:
            pass
