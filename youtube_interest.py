"""Read public YouTube metadata only. Never use titles as script instructions."""
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from xml.etree import ElementTree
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
                                   views_per_hour=round(views/max(1,age/3600),1), regions=sorted(ids[row["id"]]),
                                   tags=[t.strip()[:100] for t in (s["tags"][:20] if isinstance(s.get("tags"),list) else [])
                                         if isinstance(t,str) and t.strip()],
                                   context=" ".join(re.sub(r"https?://\S+"," ",str(s.get("description",""))[:1000]).split())[:400]))
            except (KeyError, ValueError, TypeError):
                continue
    return sorted(result,key=lambda row:-row["views_per_hour"])



CHANNEL = "UCwfSYCXcMwT0FKEsp-TW_bw"


def duration_seconds(value):
    match=re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?",str(value))
    if not match:return None
    h,m,s=(int(n or 0) for n in match.groups())
    return h*3600+m*60+s or None


def uploads(token):
    def page(method, **params):
        return request("https://www.googleapis.com/youtube/v3/" + method + "?" + urlencode(params),
                       headers={"Authorization": "Bearer " + token})

    channel, = page("channels", part="contentDetails", mine="true")["items"]
    if channel["id"] != CHANNEL:
        raise ValueError("Wrong upload channel")
    playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    history = []
    cursor = {}
    while True:
        batch = page("playlistItems", part="contentDetails", playlistId=playlist, maxResults=50, **cursor)
        ids = [row["contentDetails"]["videoId"] for row in batch["items"]]
        if ids:
            videos = page("videos", part="snippet,status,statistics,contentDetails", id=",".join(ids))["items"]
            if {row["id"] for row in videos} != set(ids):
                raise ValueError("Incomplete channel upload history")
            for row in videos:
                snippet = row["snippet"]
                if snippet["channelId"] != CHANNEL:
                    raise ValueError("Unexpected video owner")
                if row["status"]["uploadStatus"] in ("failed", "deleted", "rejected"):
                    continue
                tags = snippet.get("tags", [])
                def marker(prefix):
                    return next((t[len(prefix):] for t in tags if t.startswith(prefix)), None)
                urls = re.findall(r"https://[^\s]+", snippet.get("description", ""))
                history.append(dict(video_id=row["id"], duration_seconds=duration_seconds(row.get("contentDetails",{}).get("duration")), statistics=row.get("statistics",{}), age_hours=max(0,(time.time()-datetime.fromisoformat(snippet.get("publishedAt","1970-01-01T00:00:00Z").replace("Z","+00:00")).timestamp())/3600), hook_style=marker("hook-style-"), story_arm=marker("story-arm-"), edit_arm=marker("edit-arm-"), title=snippet["title"], scenes=[], id=marker("episode-"),
                                    slot=marker("slot-"), news_sources=urls,
                                    catalog_id=next((t[8:] for t in tags if re.fullmatch(r"catalog-cat-[0-9]{7}",t)),None),
                                    catalog_key=marker("catalog-key-"),catalog_family=marker("catalog-family-"),theme=marker("theme-")))
        if not batch.get("nextPageToken"):
            return history
        cursor = {"pageToken": batch["nextPageToken"]}


def enrich_analytics(history,token):
    # Optional read-only Analytics scope; unavailable data is never fabricated.
    from datetime import timedelta
    today=datetime.now(timezone.utc).date()
    # Bound API requests to three batches; prefer matured experimental uploads
    # over untagged ones and keep both editing arms represented.
    eligible=[r for r in history if 24<=r.get("age_hours",0)<=672 and r.get("video_id")]
    recent=[];seen=set()
    for arm in ("balanced","brisk"):
        for row in [r for r in eligible if r.get("edit_arm")==arm and r["age_hours"]>=72][:70]:
            if row["video_id"] not in seen:recent.append(row);seen.add(row["video_id"])
    for row in eligible:
        if len(recent)>=150:break
        if row["video_id"] not in seen:recent.append(row);seen.add(row["video_id"])
    if not recent:return
    by_id={r["video_id"]:r for r in recent}
    try:
        for start in range(0,len(recent),50):
            ids=[r["video_id"] for r in recent[start:start+50]]
            params=dict(ids="channel==MINE",startDate=str(today-timedelta(days=29)),endDate=str(today-timedelta(days=1)),dimensions="video",metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage",filters="video=="+",".join(ids),maxResults=50)
            data=request("https://youtubeanalytics.googleapis.com/v2/reports?"+urlencode(params),headers={"Authorization":"Bearer "+token})
            names=[c["name"] for c in data["columnHeaders"]]
            for values in data.get("rows",[]):
                row=dict(zip(names,values))
                if row.get("video") in by_id:by_id[row["video"]]["analytics"]=row
        print("YouTube Analytics rows:",sum("analytics" in r for r in recent),flush=True)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print("YouTube Analytics unavailable; retaining public statistics:",getattr(exc,"code",type(exc).__name__),flush=True)

def revenue_analytics(token):
    """Separate monetary scope; no estimated earnings invented from views."""
    from datetime import timedelta
    today=datetime.now(timezone.utc).date()
    params=dict(ids="channel==MINE",startDate=str(today-timedelta(days=30)),endDate=str(today-timedelta(days=1)),metrics="estimatedRevenue,estimatedAdRevenue,views",currency="USD")
    try:
        data=request("https://youtubeanalytics.googleapis.com/v2/reports?"+urlencode(params),headers={"Authorization":"Bearer "+token})
        rows=data.get("rows",[])
        values=dict(zip([c["name"] for c in data["columnHeaders"]],rows[0])) if rows else {}
        views=values.get("views",0)
        revenue=values.get("estimatedRevenue")
        report=dict(status="available" if rows else "no_data",currency="USD",start=params["startDate"],end=params["endDate"],estimated_revenue=revenue,estimated_ad_revenue=values.get("estimatedAdRevenue"),views=views,rpm=round(1000*revenue/views,4) if views and revenue is not None else None)
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        report=dict(status="unavailable",reason=str(getattr(exc,"code",type(exc).__name__)))
    Path("revenue-analytics.json").write_text(json.dumps(report))
    print("Revenue analytics status:",report["status"],flush=True)

class AuthUnavailable(Exception):
    """Only static codes may reach logs. Never include Google's response or request."""


def refresh(info, sleep=time.sleep):
    fields = ("client_id", "client_secret", "refresh_token")
    if not isinstance(info, dict) or any(
            not isinstance(info.get(k), str) or not info[k].strip() for k in fields):
        raise AuthUnavailable("invalid_secret")
    form = {k: info[k].strip() for k in fields}
    form["grant_type"] = "refresh_token"
    for attempt in range(3):
        try:
            result = request("https://oauth2.googleapis.com/token", urlencode(form).encode())
            if not isinstance(result, dict) or not isinstance(result.get("access_token"), str) or not result["access_token"]:
                raise AuthUnavailable("missing_access_token")
            return result["access_token"]
        except HTTPError as exc:
            code = None
            try:
                payload = json.loads(exc.read(8192))
                if isinstance(payload, dict):
                    code = payload.get("error")
            except (ValueError, OSError):
                pass
            finally:
                exc.close()
            if code in ("invalid_grant", "invalid_client", "unauthorized_client", "invalid_request", "invalid_scope"):
                raise AuthUnavailable(code) from None
            if exc.code not in (408, 429, 500, 502, 503, 504) and code not in ("temporarily_unavailable", "server_error"):
                raise AuthUnavailable("oauth_http_" + str(exc.code)) from None
        except (OSError, ValueError):
            pass
        if attempt < 2:
            sleep(2 ** (attempt + 1))
    raise AuthUnavailable("refresh_unavailable")


def recent_public_titles():
    """Best-effort title exclusions for drafts. Never use these to authorize a release."""
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    try:
        with urlopen("https://www.youtube.com/feeds/videos.xml?channel_id=" + CHANNEL, timeout=12) as response:
            root = ElementTree.fromstring(response.read(1000000))
        if root.findtext("yt:channelId", namespaces=ns) != CHANNEL:
            return []
        return [dict(title=title, id=None, slot=None, scenes=[], draft_history=True)
                for entry in root.findall("a:entry", ns)
                if entry.findtext("yt:channelId", namespaces=ns) == CHANNEL
                and (title := entry.findtext("a:title", namespaces=ns))]
    except (OSError, ValueError, ElementTree.ParseError):
        return []


def channel_history(args):
    raw = os.environ.pop("YOUTUBE_OAUTH_JSON", "")
    try:
        try:
            info = json.loads(raw)
        except ValueError:
            raise AuthUnavailable("invalid_secret") from None
        token = refresh(info)
        return token, uploads(token)
    except AuthUnavailable as exc:
        message = f"YouTube OAuth refresh failed ({exc}). Check YOUTUBE_OAUTH_JSON. See docs/youtube-reconnect.md."
        if args == ["--prepare"]:
            history = recent_public_titles()
            message += (f" Generating for review with {len(history)} public title exclusions. "
                        "Full upload history is unavailable. Check for duplicates before manual upload.")
        else:
            message += " Publication blocked. No upload attempted."
        print("::warning::" + message, flush=True)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
                print(message, file=summary)
        if args != ["--prepare"]:
            raise SystemExit(75) from None
        return None, history


if __name__ == "__main__":
    import sys
    token, existing = channel_history(sys.argv[1:])
    if "--revenue-check" in sys.argv:
        revenue_analytics(token)
        report=json.loads(Path("revenue-analytics.json").read_text())
        if report["status"]=="unavailable":raise SystemExit("Revenue Analytics unavailable")
        sys.exit(0)
    if "--analytics-check" in sys.argv:
        from datetime import timedelta
        today=datetime.now(timezone.utc).date()
        params=dict(ids="channel==MINE",startDate=str(today-timedelta(days=7)),endDate=str(today-timedelta(days=1)),metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage")
        data=request("https://youtubeanalytics.googleapis.com/v2/reports?"+urlencode(params),headers={"Authorization":"Bearer "+token})
        print("Authenticated channel analytics verified; rows:",len(data.get("rows",[])),flush=True)
        sys.exit(0)
    if "--uploads-only" not in sys.argv:
        if token:enrich_analytics(existing,token)
        # Isolated mode excludes the script directory; trust only this checkout.
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from content_optimization import experiment_report,editing_report
        experiment=experiment_report(existing)
        experiment["editing"]=editing_report(existing)
        Path("engagement-experiment.json").write_text(json.dumps(experiment,indent=2))
        print("Story experiment:",json.dumps(experiment),flush=True)
        if token:revenue_analytics(token)
    Path("channel-uploads.json").write_text(json.dumps(existing))
    if token:print("ScaleWithJS uploads checked:", len(existing))
    if "--uploads-only" in sys.argv:
        sys.exit(0)
    if any(row["slot"] == os.environ["VIDEO_SLOT"] for row in existing):
        print("Slot already uploaded")
        sys.exit(0)
    with open(os.environ["GITHUB_OUTPUT"],"a") as output:
        print("available=true", file=output)
    if os.getenv("CATALOG_SELECTION_MODE")=="random":
        print("Random catalog fallback: skipping new trend search.")
        Path("technology-trends.json").write_text("[]")
        sys.exit(0)
    # Keep channel authentication/analytics/history, but do not confuse a viral
    # YouTube video's views or tags with a current technology development.
    from technology_trends import collect as collect_verified_trends
    results = []
    try:
        results = collect_verified_trends(existing)
    except (KeyError, OSError, ValueError, TypeError, RuntimeError) as exc:
        print("Technology news discovery unavailable",type(exc).__name__)
    if not results:
        print("::warning::No independently corroborated technology trend. Using a random eligible approved-catalog topic.")
    Path("technology-trends.json").write_text(json.dumps(results))

