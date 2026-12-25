"""Read public YouTube metadata only. Never use titles as script instructions."""
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json
import os
import re
import time
from pathlib import Path


def request(url, data=None, headers=None):
    with urlopen(Request(url, data=data, headers=headers or {}), timeout=12) as response:
        return json.loads(response.read(3000000))


def collect(now, token):
    def query(method, **params):
        return request("https://www.googleapis.com/youtube/v3/"+method+"?"+urlencode(params),
                       headers={"Authorization": "Bearer "+token}).get("items", [])
    since = datetime.fromtimestamp(now-72*3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids = {}
    for region in ("IN", "US"):
        try:
            rows = query("search", part="snippet", type="video", videoCategoryId="28",
                         q="software|AI|developer|security|cloud|Android|iPhone|Windows|JavaScript|OpenAI|Google|tech",
                         order="viewCount", publishedAfter=since, regionCode=region,
                         relevanceLanguage="en", maxResults=50, safeSearch="strict")
            for row in rows:
                video = row.get("id", {}).get("videoId","")
                if re.fullmatch("[A-Za-z0-9_-]{11}", video):
                    ids.setdefault(video,set()).add(region)
        except (OSError, ValueError) as exc:
            print("YouTube search unavailable", region, getattr(exc,"code",type(exc).__name__))
    result = []
    for start in range(0,len(ids),50):
        batch = list(ids)[start:start+50]
        for row in query("videos",part="snippet,statistics",id=",".join(batch)):
            try:
                s = row["snippet"]
                age = now-datetime.fromisoformat(s["publishedAt"].replace("Z","+00:00")).timestamp()
                views = int(row["statistics"]["viewCount"])
                if not 0<=age<=72*3600 or views<1 or s["categoryId"]!="28" or s.get("liveBroadcastContent")!="none":
                    continue
                result.append(dict(title=s["title"], source="https://www.youtube.com/watch?v="+row["id"],
                                   published=s["publishedAt"], sampled=now, views=views,
                                   views_per_hour=round(views/max(1,age/3600),1), regions=sorted(ids[row["id"]])))
            except (KeyError, ValueError, TypeError):
                continue
    return sorted(result,key=lambda row:-row["views_per_hour"])


if __name__ == "__main__":
    results = []
    try:
        info = json.loads(os.environ.pop("YOUTUBE_OAUTH_JSON"))
        form = {k:info[k] for k in ("client_id","client_secret","refresh_token")}
        form["grant_type"]="refresh_token"
        token = request("https://oauth2.googleapis.com/token",urlencode(form).encode())["access_token"]
        results = collect(int(time.time()),token)
    except (KeyError, OSError, ValueError, TypeError) as exc:
        print("YouTube sampling unavailable",getattr(exc,"code",type(exc).__name__))
    print("Recent YouTube technology videos sampled:",len(results))
    if not results:
        print("::warning::No YouTube signals. Using only independently verified technology reporting.")
    Path("youtube-interest.json").write_text(json.dumps(results))
