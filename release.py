"""Private staging only. Keep credentials and the durable ledger off PR runners."""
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
        'description':('A cache stampede in 53 seconds. See how request coalescing '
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
    if client.channel()!=CHANNEL:
        raise ValueError('Wrong channel')
    with sqlite3.connect(ledger) as db:
        db.execute('CREATE TABLE IF NOT EXISTS uploads(topic TEXT PRIMARY KEY, digest TEXT UNIQUE, video TEXT)')
        db.execute('INSERT INTO uploads VALUES (?,?,NULL)',(topic['id'],digest))
        db.commit()  # uncertain network outcomes require reconciliation, never blind retry
        result = client.upload(folder/'short.mp4',dict(
            snippet=dict(title=copy['title'],description=copy['description'],categoryId='28'),
            status=dict(privacyStatus='private',selfDeclaredMadeForKids=False)))
        if result['status']['privacyStatus']!='private' or result['snippet']['channelId']!=CHANNEL:
            raise RuntimeError('Reconcile upload in Studio')
        db.execute('UPDATE uploads SET video=? WHERE digest=?',(result['id'],digest))
        return result['id']

class YouTube:
    def __init__(self):
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        creds = Credentials.from_authorized_user_file(os.environ['YT_AUTH_FILE'])
        self.api = build('youtube','v3',credentials=creds,cache_discovery=False)

    def channel(self):
        channels = self.api.channels().list(part='id',mine=True).execute()['items']
        channel, = channels
        return channel['id']

    def upload(self,path,body):
        from googleapiclient.http import MediaFileUpload
        return self.api.videos().insert(part='snippet,status',body=body,notifySubscribers=False,
            media_body=MediaFileUpload(str(path),mimetype='video/mp4',resumable=True)).execute()

if __name__=='__main__':
    print(stage(Path('output'),os.environ['YT_LEDGER'],os.environ['REVIEWED_SHA256'],YouTube()))
