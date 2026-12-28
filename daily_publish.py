"""Public release of one reviewed main-branch artifact. Never promote old private uploads."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime,timedelta,timezone
from release import CHANNEL,YouTube,prepare_thumbnail,attach_thumbnail
from youtube_stage import REPO,download,validate_inputs

IST=timezone(timedelta(hours=5,minutes=30))

def validate_release(record,now):
    slot=record['slot']
    manual=re.fullmatch(r'(\d{4}-\d{2}-\d{2}-\d{2})-manual-([1-9][0-9]*)',slot)
    start=datetime.strptime(manual[1] if manual else slot,'%Y-%m-%d-%H').replace(tzinfo=IST)
    if (not manual and start.hour not in (8,13,20)) or not start<=now<start+timedelta(hours=4):
        raise ValueError('Outside current IST release window')
    if record['channel']!=CHANNEL or record['visibility']!='public':
        raise ValueError('Unexpected destination')
    validate_inputs(record['artifact_id'],record['sha256'])
    if not re.fullmatch('[0-9a-f]{40}',record['source']):
        raise ValueError('Invalid source commit')
    return record

def validate(record,now):
    if any(record.get(k) is not True for k in ('audio_reviewed','visuals_reviewed','rights_checked','metadata_reviewed')):
        raise ValueError('Missing editorial review')
    return validate_release(record,now)

def request(env):
    if (env.get('GITHUB_REPOSITORY')!=REPO or env.get('GITHUB_EVENT_NAME')!='push'
        or env.get('GITHUB_REF')!='refs/heads/main' or env.get('GITHUB_RUN_ATTEMPT')!='1'):
        raise ValueError('Only first-attempt main pushes may release')
    def git(*args):
        return subprocess.check_output(['git',*args],text=True).strip()
    before=json.loads(Path(env['GITHUB_EVENT_PATH']).read_text())['before']
    if git('rev-parse','HEAD^')!=before or git('rev-parse','HEAD')!=env['GITHUB_SHA']:
        raise ValueError('Expected a single review commit')
    name=git('diff','--name-only','HEAD^','HEAD')
    if not re.fullmatch(r'reviews/\d{4}-\d{2}-\d{2}-(00|02|04|06|08|10|12|14|16|18|20|22)\.json',name):
        raise ValueError('Expected one approval file')
    if git('log','-1','--format=%H','HEAD^','--',name):
        raise ValueError('Slot already used')
    record=validate(json.loads(Path(name).read_text()),datetime.now(IST))
    if record['slot']!=Path(name).stem or record['source']!=before:
        raise ValueError('Review does not match render commit')
    return record

def check(folder,record):
    review=json.loads((folder/'review.json').read_text())
    video=folder/'short.mp4'
    if review['proof'] is not False or review['sha256']!=record['sha256'] or hashlib.sha256(video.read_bytes()).hexdigest()!=record['sha256']:
        raise ValueError('Unreviewed media')
    topic=review['topic']
    if topic['id']=='cache-stampede' or topic['slot']!=record['slot'] or not re.fullmatch('[a-z0-9-]{3,70}',topic['id']):
        raise ValueError('Not a new daily episode')
    for field,limit in [('title',100),('description',4800)]:
        value=topic[field]
        if not value.strip() or len(value)>limit or any(c in value for c in '<>') or value!=record[field]:
            raise ValueError('Check '+field)
    return topic

def publish(folder,record,client):
    topic=check(folder,record)
    if os.getenv("CHANNEL_UPLOADS"):
        from episode_generator import validate as validate_script, history
        validate_script(topic, history())
        from catalog_engine import verify_catalog_episode
        verify_catalog_episode(topic,json.loads((folder/"trend-evidence.json").read_text()))
    if client.channel()!=CHANNEL:
        raise ValueError('Wrong channel')
    markers=['scalewithjs-'+record['sha256'],'episode-'+topic['id'],'slot-'+record['slot']]
    if topic.get("catalog_id"):
        markers.extend(["catalog-"+topic["catalog_id"],"catalog-key-"+topic["catalog_key"],
                        "catalog-family-"+topic["catalog_family"]])
    if any(client.already_uploaded(marker) for marker in markers):
        raise ValueError('Existing upload found')
    tags=['ScaleWithJS',*markers,*(['theme-'+topic['theme']] if topic.get('theme') else []),*(['hook-style-'+topic['hook_style']] if topic.get('hook_style') else []),*(['story-arm-'+topic['story_arm']] if topic.get('story_arm') else []),*(['edit-arm-'+topic['edit_arm']] if topic.get('edit_arm') else [])]
    for keyword in topic.get('seo_keywords',[]):
        if sum(len(t)+3 for t in tags)+len(keyword)+3<=490 and keyword not in tags:tags.append(keyword)
    from content_optimization import upload_description
    description=upload_description(topic)
    cover=prepare_thumbnail(folder,topic,record["sha256"])
    result=client.upload(folder/'short.mp4',dict(
        snippet=dict(title=topic['title'],description=description,categoryId='28',tags=tags),
        status=dict(privacyStatus='public',selfDeclaredMadeForKids=False,containsSyntheticMedia=True)))
    if result['snippet']['channelId']!=CHANNEL or result['status']['privacyStatus']!='public':
        raise RuntimeError('Publication not confirmed. Check Studio before any retry.')
    if not re.fullmatch('[A-Za-z0-9_-]{11}',result['id']):
        raise ValueError('Unexpected video ID')
    attach_thumbnail(folder,client,result['id'],cover)
    return result['id']

def verify_source(run,record,folder,*,slot_request=False):
    scheduled='episode' in record
    event='workflow_dispatch' if scheduled and '-manual-' in record['slot'] else ('schedule' if scheduled else 'push')
    if slot_request and event=='schedule':
        event='push'
    if event=='workflow_dispatch' and not record['slot'].endswith('-manual-'+str(run['id'])):
        raise ValueError('Wrong manual run')
    if (run['head_sha']!=record['source'] or run['head_branch']!='main'
            or run['event']!=event):
        raise ValueError('Untrusted source')
    topic=check(folder,record)
    if scheduled:
        from episode_generator import validate as validate_script
        if record['episode']!=topic:
            raise ValueError('Ledger differs from rendered episode')
        digest=validate_script(topic,[])
        evidence=json.loads((folder/'trend-evidence.json').read_text())
        if topic.get('catalog_id'):
            from catalog_engine import verify_catalog_episode
            verify_catalog_episode(topic,evidence)
            source=evidence["technical"]["url"]
        else:
            source=evidence['selected']['source']  # offline legacy artifact fixture
        if evidence['script_sha256']!=digest or source!=topic.get('source_url'):
            raise ValueError('Catalog or narration mismatch')
    elif topic!=dict(json.loads(Path('queue/current.json').read_text()),narration_speed=topic['narration_speed']):
        raise ValueError('Episode differs from reviewed source')

if __name__=='__main__':
    record=request(os.environ)
    folder=Path('approved')
    if sys.argv[1]=='check':
        run=download(record['artifact_id'],record['sha256'],folder,scheduled='episode' in record)
        verify_source(run,record,folder)
    elif sys.argv[1]=='publish':
        video=publish(folder,record,YouTube())
        url='https://www.youtube.com/shorts/'+video
        print('Public visibility confirmed',url)
        if os.getenv('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'],'a') as output:
                output.write(f'video_id={video}\n')
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as summary:
            summary.write(f'[Public Short]({url})\n')
    else:
        raise ValueError('Unknown command')
