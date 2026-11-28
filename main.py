
from fastapi import FastAPI
from ytmusicapi import YTMusic
from fastapi.middleware.cors import CORSMiddleware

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
def search(q: str):
    results = yt.search(q, filter="songs")
    songs = []

    for item in results[:20]:
        artists = item.get("artists", [])
        thumbnails = item.get("thumbnails", [])

        songs.append({
            "title": item.get("title"),
            "artist": ", ".join(a.get("name", "") for a in artists),
            "duration": item.get("duration"),
            "videoId": item.get("videoId"),
            "thumbnail": thumbnails[-1].get("url") if thumbnails else None,
            "url": "https://music.youtube.com/watch?v=" + item.get("videoId", "")
        })

    return {"results": songs}
