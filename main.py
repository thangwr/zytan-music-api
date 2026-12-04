
import os
import re
import json
import shutil
import stat
import subprocess
import tempfile
import sys

import yt_dlp

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from ytmusicapi import YTMusic
from yt_dlp import YoutubeDL

from google.oauth2 import service_account
from google.auth.transport.requests import AuthorizedSession


# ==========================================
# ZYTAN MUSIC API v3.7
# ==========================================

app = FastAPI(
    title="Zytan Music API",
    version="3.7"
)


# ==========================================
# CHECK NODE.JS
# ==========================================

@app.get("/check-node")
def check_node():

    node_path = shutil.which("node")

    if not node_path:
        return {
            "node": False,
            "path": None,
            "version": None,
            "error": "Node.js executable not found"
        }

    try:
        result = subprocess.run(
            [node_path, "--version"],
            capture_output=True,
            text=True,
            timeout=10
        )

        return {
            "node": result.returncode == 0,
            "path": node_path,
            "version": result.stdout.strip(),
            "error": result.stderr.strip() or None
        }

    except Exception as exc:
        return {
            "node": False,
            "path": node_path,
            "version": None,
            "error": str(exc)
        }


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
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


# ==========================================
# DENO DETECTION
# ==========================================

def find_deno():

    deno_path = shutil.which("deno")

    if deno_path:
        return deno_path

    try:
        import deno

        finder = getattr(deno, "find_deno_bin", None)

        if finder:
            deno_path = finder()

            if deno_path and os.path.isfile(deno_path):

                current_mode = os.stat(deno_path).st_mode

                os.chmod(
                    deno_path,
                    current_mode
                    | stat.S_IXUSR
                    | stat.S_IXGRP
                    | stat.S_IXOTH
                )

                return deno_path

    except Exception:
        pass

    possible_paths = [
        "/usr/bin/deno",
        "/usr/local/bin/deno",
        "/opt/bin/deno",
        "/root/.deno/bin/deno",
        "/vercel/.deno/bin/deno",
        os.path.join(os.getcwd(), ".deno", "bin", "deno"),
        os.path.join(os.getcwd(), "bin", "deno")
    ]

    for path in possible_paths:

        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path

    return None


def get_deno_info():

    deno_path = find_deno()

    if not deno_path:

        return {
            "installed": False,
            "path": None,
            "version": None,
            "error": "Deno executable not found"
        }

    try:

        result = subprocess.run(
            [deno_path, "--version"],
            capture_output=True,
            text=True,
            timeout=10
        )

        return {
            "installed": result.returncode == 0,
            "path": deno_path,
            "version": result.stdout.strip(),
            "error": result.stderr.strip() or None
        }

    except Exception as exc:

        return {
            "installed": False,
            "path": deno_path,
            "version": None,
            "error": str(exc)
        }


# ==========================================
# GOOGLE DRIVE COOKIES
# ==========================================

def download_cookies(cookie_path):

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

        content = response.content

        if not content:
            raise RuntimeError(
                "Downloaded cookies file is empty"
            )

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


# ==========================================
# YOUTUBE DL CONFIGURATION
# ==========================================

def youtube_options(cookie_path, debug=False):

    options = {
        "quiet": True,
        "no_warnings": False,
        "noplaylist": True,
        "socket_timeout": 30,
        "cookiefile": cookie_path,
        "remote_components": [
            "ejs:github"
        ],
    }

    deno_path = find_deno()

    if deno_path:

        options["js_runtimes"] = {
            "deno": {
                "path": deno_path
            }
        }

    if not debug:

        options["format"] = "bestaudio/best"
        options["skip_download"] = True

    return options


def get_youtube_info(video_id, cookie_path, debug=False):

    url = "https://www.youtube.com/watch?v=" + video_id

    options = youtube_options(
        cookie_path,
        debug
    )

    with YoutubeDL(options) as ydl:

        return ydl.extract_info(
            url,
            download=False
        )


def extract_audio_format(info):

    audio_url = info.get("url")

    if (
        audio_url
        and info.get("acodec") not in (None, "none")
    ):

        return {
            "url": audio_url,
            "format_id": info.get("format_id"),
            "ext": info.get("ext"),
            "abr": info.get("abr")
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
        "abr": selected.get("abr")
    }


# ==========================================
# HOME
# ==========================================

@app.get("/")
def home():

    return {
        "app": "Zytan Music API",
        "status": "online",
        "version": "3.7"
    }


# ==========================================
# SEARCH
# ==========================================

@app.get("/search")
def search(
    q: str = Query(..., min_length=1, max_length=200)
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

        return {"results": songs}

    except Exception as exc:

        raise HTTPException(
            status_code=502,
            detail="Search error: " + str(exc)[:500]
        )


# ==========================================
# STREAM
# ==========================================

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
            cookie_path
        )

        selected = extract_audio_format(info)

        if not selected or not selected.get("url"):

            raise RuntimeError("No audio format available")

        return {
            "title": info.get("title"),
            "artist": info.get("uploader"),
            "videoId": videoId,
            "url": selected["url"],
            "format_id": selected["format_id"],
            "ext": selected["ext"],
            "abr": selected["abr"]
        }

    except Exception as exc:

        raise HTTPException(
            status_code=502,
            detail="Stream error: " + str(exc)[:1000]
        )

    finally:

        if cookie_path and os.path.exists(cookie_path):

            try:
                os.remove(cookie_path)
            except OSError:
                pass


# ==========================================
# DEBUG
# ==========================================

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

        info = get_youtube_info(
            videoId,
            cookie_path,
            debug=True
        )

        formats = info.get("formats") or []

        available = []

        for item in formats:

            available.append({
                "format_id": item.get("format_id"),
                "ext": item.get("ext"),
                "acodec": item.get("acodec"),
                "vcodec": item.get("vcodec"),
                "abr": item.get("abr")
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


# ==========================================
# CHECK DENO
# ==========================================

@app.get("/check-deno")
def check_deno():

    info = get_deno_info()

    return {
        "deno": info["installed"],
        "path": info["path"],
        "version": info["version"],
        "error": info["error"],
        "python": sys.executable,
        "path_env": os.environ.get("PATH", "")
    }


# ==========================================
# HEALTH
# ==========================================

@app.get("/health")
def health():

    return {
        "app": "Zytan Music API",
        "status": "online",
        "version": "3.7",
        "ytmusic": True,
        "yt_dlp": True,
        "yt_dlp_version": yt_dlp.version.__version__,
        "google_drive_configured": bool(
            GOOGLE_SERVICE_ACCOUNT_JSON
        ),
        "drive_file_configured": bool(
            DRIVE_FILE_ID
        ),
        "deno": get_deno_info()
    }
