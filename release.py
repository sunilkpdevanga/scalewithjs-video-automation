"""Private staging only. Never expose OAuth credentials to PR jobs."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from render import verify

CHANNEL = 'UCwfSYCXcMwT0FKEsp-TW_bw'

def package(topic):
    if topic['id'] != 'cache-stampede':
        raise ValueError('Missing editorial package')
    return {
        'title':'One Redis key expires. Why does your database spike? #Shorts',
        'description':('Why a hot product can overload your database. See how request coalescing '
                       'changes the number of database reads.\n\nBeyond the Stack • ScaleWithJS'
                       '\nAI narration with original Blender animation.\n#Redis #SystemDesign'),
        'question':'How would you handle a slow refresh when stale prices are unsafe?',
        'post':'A hot key expires while 1,000 requests are in flight. How many database reads follow? See the cache stampede and the fix in Beyond the Stack.',
        'metrics':['engagedViews','averageViewPercentage','subscribersGained','estimatedRevenue']
    }

def stage(folder,ledger,approval,client):
    review = json.loads((folder/'review.json').read_text())
    if review['proof'] is not False:
        raise ValueError('Preview blocked')
    digest = verify(folder)
    if digest!=review['sha256'] or digest!=approval:
        raise ValueError('Unverified edit')
    topic = review['topic']
    copy = package(topic)
    from content_optimization import upload_description
    copy["description"]=upload_description(dict(topic,title=copy["title"],description=copy["description"]))
    if client.channel()!=CHANNEL:
        raise ValueError('Wrong channel')
    marker='scalewithjs-'+digest
    if client.already_uploaded(marker) is True:
        raise ValueError('Already uploaded. Review the existing video in Studio.')
    cover_topic=dict(topic,title=copy["title"],description=copy["description"])
    cover=prepare_thumbnail(folder,cover_topic,digest)
    with sqlite3.connect(ledger) as db:
        db.execute('CREATE TABLE IF NOT EXISTS uploads(topic TEXT PRIMARY KEY, digest TEXT UNIQUE, video TEXT)')
        db.execute('INSERT INTO uploads VALUES (?,?,NULL)',(topic['id'],digest))
        db.commit()  # uncertain network outcomes require reconciliation, never blind retry
        result = client.upload(folder/'short.mp4',dict(
            snippet=dict(title=copy['title'],description=copy['description'],categoryId='28',tags=['ScaleWithJS','Redis','System Design',marker]),
            status=dict(privacyStatus='private',selfDeclaredMadeForKids=False)))
        if result['status']['privacyStatus']!='private' or result['snippet']['channelId']!=CHANNEL:
            raise RuntimeError('Reconcile upload in Studio')
        db.execute('UPDATE uploads SET video=? WHERE digest=?',(result['id'],digest))
        db.commit()
        attach_thumbnail(folder,client,result['id'],cover)
        return result['id']

def prepare_thumbnail(folder,topic,digest):
    from content_optimization import METADATA_POLICY
    from thumbnail_optimizer import verify,ensure
    if topic.get("metadata_policy")==METADATA_POLICY:
        # No regeneration of an audited production asset during publication.
        return verify(folder,topic,digest)
    return ensure(folder,topic,digest)


def attach_thumbnail(folder,client,video_id,path):
    try:
        status=client.set_thumbnail(video_id,path)
    except Exception as error:
        # Insert already succeeded; never retry it or log credential-bearing errors.
        print("::warning::Thumbnail request unconfirmed:",type(error).__name__,flush=True)
        status="unconfirmed"
    if status not in {"accepted","rejected","processing_timeout","processing_failed","unconfirmed"}:
        status="unconfirmed"
    (folder/"thumbnail-upload.json").write_text(json.dumps(dict(video_id=video_id,status=status)))
    if status!="accepted":
        print(f"::warning::Custom thumbnail {status}. Check Studio or apply the saved thumbnail to this video ID; do not reupload.",flush=True)
    else:print("YouTube accepted custom thumbnail",video_id,flush=True)
    return status


class UploadLimitExceeded(RuntimeError):
    """Explicit rejection of a video insert by the channel upload limit."""


def is_channel_upload_limit(error):
    # Distinguish the channel limit from API quota, auth and unknown outcomes.
    if getattr(getattr(error, "resp", None), "status", None) != 400:
        return False
    try:
        payload = json.loads(error.content)
        return any(item.get("reason") == "uploadLimitExceeded"
                   for item in payload["error"]["errors"] if isinstance(item, dict))
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


class YouTube:
    def __init__(self):
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        if os.getenv('YOUTUBE_OAUTH_JSON'):
            info=json.loads(os.environ.pop('YOUTUBE_OAUTH_JSON'))
            creds=Credentials.from_authorized_user_info({k:info[k].strip() for k in
                ('client_id','client_secret','refresh_token')})
        else:
            creds=Credentials.from_authorized_user_file(os.environ['YT_AUTH_FILE'])
        self.api = build('youtube','v3',credentials=creds,cache_discovery=False)

    def channel(self):
        channels = self.api.channels().list(part='id,contentDetails',mine=True).execute()['items']
        channel, = channels
        self.playlist=channel['contentDetails']['relatedPlaylists']['uploads']
        return channel['id']

    def already_uploaded(self,marker):
        page=None
        while True:
            data=self.api.playlistItems().list(part='contentDetails',playlistId=self.playlist,
                maxResults=50,pageToken=page).execute()
            ids=[x['contentDetails']['videoId'] for x in data['items']]
            if ids:
                videos=self.api.videos().list(part='snippet',id=','.join(ids)).execute()
                if any(marker in x['snippet'].get('tags',[]) for x in videos['items']):
                    return True
            page=data.get('nextPageToken')
            if not page:
                return False

    def set_thumbnail(self,video_id,path,*,polls=24,interval=8):
        """Wait for processing (including Shorts), then set cover for this ID."""
        import time
        from googleapiclient.http import MediaFileUpload
        from googleapiclient.errors import HttpError
        for i in range(polls):
            result=self.api.videos().list(part="snippet,status,processingDetails",id=video_id).execute(num_retries=0)
            rows=result.get("items",[])
            if len(rows)!=1 or rows[0].get("id")!=video_id or rows[0].get("snippet",{}).get("channelId")!=CHANNEL:
                raise ValueError("Thumbnail target is not the verified channel video")
            row=rows[0]
            status=row.get("processingDetails",{}).get("processingStatus")
            if status=="succeeded":break
            if status in {"failed","terminated"} or row.get("status",{}).get("uploadStatus") in {"failed","rejected","deleted"}:
                return "processing_failed"
            if i+1<polls:time.sleep(interval)
        else:return "processing_timeout"
        for attempt in range(3):
            try:
                result=self.api.thumbnails().set(videoId=video_id,media_body=MediaFileUpload(
                    str(path),mimetype="image/jpeg",resumable=False)).execute(num_retries=0)
                return "accepted" if result.get("items") else "unconfirmed"
            except HttpError as error:
                status=getattr(error.resp,"status",None)
                if status not in {500,502,503,504}:return "rejected"
                if attempt==2:return "unconfirmed"
                time.sleep(2**attempt)
        return "unconfirmed"

    def upload(self,path,body):
        from googleapiclient.http import MediaFileUpload
        from googleapiclient.errors import HttpError
        try:
            result=self.api.videos().insert(part='snippet,status',body=body,notifySubscribers=False,
                media_body=MediaFileUpload(str(path),mimetype='video/mp4',resumable=True)).execute(num_retries=0)
        except HttpError as error:
            if is_channel_upload_limit(error):
                raise UploadLimitExceeded("YouTube channel upload limit reached") from error
            raise
        rows=self.api.videos().list(part='snippet,status',id=result['id']).execute()['items']
        if len(rows)!=1 or rows[0]['id']!=result['id'] or rows[0]['status'].get('uploadStatus') in {'failed','rejected','deleted'}:
            raise RuntimeError('Check YouTube Studio before retrying')
        return rows[0]

if __name__=='__main__':
    print(stage(Path('output'),os.environ['YT_LEDGER'],os.environ['REVIEWED_SHA256'],YouTube()))

