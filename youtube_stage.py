"""Use the reviewed GitHub artifact, never a new render or PR code with secrets."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile
from audit_video import audit
from release import stage, YouTube
from render import verify

REPO='sunilkpdevanga/scalewithjs-video-automation'
FILES={'short.mp4','review.json','captions.srt','direction.json','summary.md'}

def validate_inputs(artifact,digest):
    if not re.fullmatch('[1-9][0-9]{0,19}',artifact) or not re.fullmatch('[a-f0-9]{64}',digest):
        raise ValueError('Enter the numeric artifact ID and exact reviewed MP4 SHA-256')

def api(path):
    return subprocess.check_output(['gh','api',f'repos/{REPO}/'+path])

def download(artifact,digest,folder,*,scheduled=False,active_id=None):
    validate_inputs(artifact,digest)
    route=f'actions/artifacts/{artifact}'
    meta=json.loads(api(route))
    run=json.loads(api('actions/runs/'+str(meta['workflow_run']['id'])))
    trusted = run['conclusion']=='success'
    if active_id is not None:
        trusted = (scheduled and str(run['id'])==active_id and run['status']=='in_progress'
                   and run['event'] in ('schedule','workflow_dispatch','push') and run['run_attempt']==1
                   and meta['name']==f"ScaleWithJS-HD-{active_id}-1")
    if (meta['expired'] or meta['size_in_bytes']>400_000_000 or
        not trusted or run['path']!=('.github/workflows/autonomous.yml' if scheduled else '.github/workflows/preview.yml') or
        run['head_repository']['full_name']!=REPO or
        not re.fullmatch(f"ScaleWithJS-HD-{run['id']}-[0-9]+",meta['name'])):
        raise ValueError('Expected a nonexpired artifact from a successful ScaleWithJS HD run')
    data=api(route+'/zip')
    if meta.get('digest')!='sha256:'+hashlib.sha256(data).hexdigest():
        raise ValueError('Artifact archive digest mismatch')
    from io import BytesIO
    expected=FILES | ({"trend-evidence.json"} if scheduled else set())
    with ZipFile(BytesIO(data)) as z:
        if set(z.namelist())!=expected or len(z.infolist())!=len(expected):
            raise ValueError('Unexpected review archive')
        folder.mkdir()
        for name in expected:
            if z.getinfo(name).file_size>(400_000_000 if name=='short.mp4' else 2_000_000):
                raise ValueError('Invalid artifact size')
            (folder/name).write_bytes(z.read(name))
    if hashlib.sha256((folder/'short.mp4').read_bytes()).hexdigest()!=digest:
        raise ValueError('MP4 differs from reviewed SHA-256')
    audit(folder)
    if verify(folder)!=digest:
        raise ValueError('Video changed during validation')
    print('Verified review artifact',artifact,digest)
    return run

def upload(folder,digest,env):
    if (env.get('GITHUB_EVENT_NAME')!='workflow_dispatch' or
        env.get('GITHUB_REF')!='refs/heads/main' or env.get('GITHUB_REPOSITORY')!=REPO or
        env.get('OPERATION')!='upload-private'):
        raise ValueError('Private upload requires a manual main run')
    if not env.get('YOUTUBE_OAUTH_JSON'):
        raise ValueError('Set YOUTUBE_OAUTH_JSON before uploading')
    audit(folder)
    client=YouTube()
    video=stage(folder,Path(env['RUNNER_TEMP'])/'uploads.db',digest,client)
    if not re.fullmatch('[A-Za-z0-9_-]{11}',video):
        raise ValueError('Unexpected video ID. Reconcile in YouTube Studio.')
    with open(env['GITHUB_STEP_SUMMARY'],'a') as f:
        f.write(f'Private upload verified on @scalewithjs. [Review in Studio](https://studio.youtube.com/video/{video}/edit)\n')

if __name__=='__main__':
    folder=Path('approved')
    artifact,digest=os.environ['ARTIFACT_ID'],os.environ['REVIEWED_SHA256']
    validate_inputs(artifact,digest)
    if sys.argv[1]=='check':
        download(artifact,digest,folder)
    elif sys.argv[1]=='upload':
        upload(folder,digest,os.environ)
    else:
        raise ValueError('Unsupported operation')

