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
WORLD_FILES={'world-plates/renderer.json','world-plates/motion.json','world-plates/semantic-audit.json'}
EXTRA_FILES=WORLD_FILES | {"world-plates/native-repairs.json",'world-plates/entity-worlds.json','semantic-master.json','semantic-preview.json','visual-recovery.json','editorial-sync.json','narration-clock.json','parallel-performance.json','production-quality.json','audio-quality.json','thumbnail.jpg','thumbnail-report.json','upload-metadata.json','human-motion.json','engagement-experiment.json','story-audit.json'}


def valid_repair_budget(attempts):
    from visual_recovery import PREFLIGHT_ATTEMPTS, MASTER_ATTEMPTS
    limits = {"preflight": PREFLIGHT_ATTEMPTS, "master": MASTER_ATTEMPTS}
    for attempt in attempts:
        stage = attempt.get("stage")
        if stage not in limits or limits[stage] <= 0:
            return False
        limits[stage] -= 1
    return True


def validate_archive_names(members, scheduled):
    # Exact allowlist: diagnostics are optional, arbitrary paths are not.
    expected=FILES | ({'trend-evidence.json'} if scheduled else set())
    names=set(members)
    samples={name for name in names if re.fullmatch(r'world-plates/native-samples-[0-9]{4}\.json',name)}
    allowed=expected | (EXTRA_FILES | samples if scheduled else set())
    if not expected<=names<=allowed or len(members)!=len(names):
        missing=sorted(expected-names)
        unexpected=sorted(names-allowed)
        raise ValueError(f'Unexpected review archive: missing={missing[:10]!r}, unexpected={unexpected[:10]!r}, duplicate={len(members)!=len(names)}')
    return names,samples


def extract_review(z, folder, scheduled):
    # The Actions artifact includes only named review evidence, not arbitrary
    # inputs or executable content. Keep the older private preview contract.
    names,samples=validate_archive_names(z.namelist(),scheduled)
    if sum(info.file_size for info in z.infolist())>450_000_000:
        raise ValueError('Review archive too large')
    for name in names:
        limit=400_000_000 if name=='short.mp4' else (8_000_000 if name in EXTRA_FILES or name in samples else 2_000_000)
        if z.getinfo(name).file_size>limit:
            raise ValueError('Invalid artifact size')
    if scheduled:
        events=json.loads(z.read('direction.json'))
        # New production releases require independently auditable recovery evidence
        # bound to the final master. Old fixtures retain their prior contract.
        try: reviewed=json.loads(z.read("review.json"))
        except json.JSONDecodeError: reviewed={}
        if reviewed.get("semantic_policy")=="phase13-v1":
            from visual_recovery import rejected
            if not {"semantic-preview.json","semantic-master.json","visual-recovery.json"}<=names:
                raise ValueError("Missing semantic recovery evidence")
            log=json.loads(z.read("visual-recovery.json"))
            if (log.get("result")!="passed" or log.get("preflight")!="passed" or
                    log.get("final_sha256")!=reviewed.get("sha256") or
                    not valid_repair_budget(log.get("attempts",[])) or
                    rejected(json.loads(z.read("semantic-preview.json"))) or
                    rejected(json.loads(z.read("semantic-master.json")))):
                raise ValueError("Failed or inconsistent semantic recovery evidence")
        if reviewed.get("narration_clock_policy")=="decoded-narration-clock-v1" and "narration-clock.json" not in names:
            raise ValueError("Missing decoded narration clock evidence")
        if reviewed.get("editorial_policy")=="editorial-sync-v1" and "editorial-sync.json" not in names:
            raise ValueError("Missing editorial sync evidence")
        real_world=any(event.get('shot')=='real_world' for event in events)
        cuts=any(cut.get('words') for event in events for cut in event.get('cuts',[]))
        if real_world and not WORLD_FILES<=names:
            raise ValueError('Missing cinematic render evidence')
        if cuts and 'semantic-master.json' not in names:
            raise ValueError('Missing master semantic evidence')
        if real_world:
            renderer=json.loads(z.read('world-plates/renderer.json'))
            native=renderer.get('native') or {}
            if renderer.get('renderer')!='native' or renderer.get('visual_backend')!='native' or native.get('profile')!='hosted':
                raise ValueError('Expected GitHub-hosted native render evidence')
    folder.mkdir()
    for name in names:
        path=folder/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(z.read(name))
    if scheduled:
        from content_optimization import METADATA_POLICY
        from thumbnail_optimizer import verify as verify_thumbnail
        if reviewed.get("topic",{}).get("metadata_policy")==METADATA_POLICY:
            if not {"thumbnail.jpg","thumbnail-report.json","upload-metadata.json"}<=names:
                raise ValueError("Missing custom cover and upload metadata")
            verify_thumbnail(folder,reviewed["topic"],reviewed["sha256"])
    # Recompute sample evidence before the assembled-frame CLIP audit, even
    # if no word cuts were retained. Missing world graphs/samples fail closed.
    if scheduled and (real_world or 'world-plates/renderer.json' in names):
        from hosted_render import verify_evidence
        verify_evidence(folder/'world-plates')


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
    with ZipFile(BytesIO(data)) as z:
        extract_review(z,folder,scheduled)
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
