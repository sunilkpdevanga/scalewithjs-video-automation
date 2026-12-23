"""One-time desktop authorization. No access or refresh token is printed."""
import json
from pathlib import Path
import subprocess
import sys
from release import CHANNEL
from youtube_stage import REPO

def main():
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    filename=Path(sys.argv[1]).expanduser()
    if 'installed' not in json.loads(filename.read_text()):
        raise ValueError('Download an OAuth Desktop app client JSON')
    subprocess.run(['gh','auth','status','--hostname','github.com'],check=True,stdout=subprocess.DEVNULL)
    flow=InstalledAppFlow.from_client_secrets_file(str(filename),scopes=[
        'https://www.googleapis.com/auth/youtube.readonly',
        'https://www.googleapis.com/auth/youtube.upload'],autogenerate_code_verifier=True)
    credentials=flow.run_local_server(host='127.0.0.1',port=0,access_type='offline',prompt='consent')
    if not credentials.refresh_token:
        raise RuntimeError('Google did not return offline authorization')
    api=build('youtube','v3',credentials=credentials,cache_discovery=False)
    ids=[x['id'] for x in api.channels().list(part='id',mine=True).execute()['items']]
    if ids!=[CHANNEL]:
        raise RuntimeError('Select @scalewithjs in the Google consent screen')
    secret=json.dumps({name:getattr(credentials,name) for name in
                      ('client_id','client_secret','refresh_token')})
    subprocess.run(['gh','secret','set','YOUTUBE_OAUTH_JSON','--repo',REPO],
                   input=secret,text=True,check=True)
    print('Authorized @scalewithjs. Secret stored on GitHub.')

if __name__=='__main__':
    main()
