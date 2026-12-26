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
        return result['id']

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
            creds=Credentials.from_authorized_user_info({k:info[k] for k in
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
