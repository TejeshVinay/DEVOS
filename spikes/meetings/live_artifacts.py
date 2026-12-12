"""Opt-in paid artifacts-first probe. Never called by unittest discovery."""
import argparse
from pathlib import Path
import sys
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from devos.projects import ProjectRegistry
from devos.provider_config import load_provider_config
from devos.orchestration.provider import StructuredProvider
from devos.run_control import RunDriver


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true',help='authorize real provider meeting calls')
    args=parser.parse_args()
    if not args.live: parser.error('Explicit --live is required; this probe makes paid provider calls')
    config=load_provider_config()
    root=Path(__file__).resolve().parents[2]/'.superpowers'/'live-meetings'/uuid4().hex
    source=root/'source'; source.mkdir(parents=True)
    project=ProjectRegistry(root/'controller').register('Greeting acceptance fixture',source,
        'Plan, do not implement, a tiny Python 3.12 standard-library-only CLI application. '
        'Running python hello.py prints exactly Hello followed by a newline and exits zero. '
        'Target Windows; no network, persistence, UI, configuration, third-party packages or deployment. '
        'One source file hello.py and one unittest test file test_hello.py. This brief fixes all product choices. '
        'Use two participants for independent proposals and design review. Ask only genuinely unresolved material questions. '
        'Generate requirements, technical approach and design for human approval. Do not generate task files or code.')
    driver=RunDriver(project,StructuredProvider(config)); run=driver.create()
    print('Live fixture:',root,flush=True)
    driver.advance(run['id']); state=driver.state(run['id'])
    print('Phase:',state['phase'],'Status:',state['status'],flush=True)
    print('Public contributions:',len(state['history']),'Artifacts:',[a['name'] for a in state['artifacts']],flush=True)
    for q in state['questions']: print('Awaiting human:',q['text'],flush=True)
    if state['error']: print('Failure:',state['error'],flush=True)
    with driver.db() as db:
        calls=db.execute('SELECT count(*) FROM api_turn').fetchone()[0]
    print('Provider submissions:',calls,flush=True)
    return 0 if state['phase']=='AWAITING_ARTIFACT_APPROVAL' else 2


if __name__=='__main__': raise SystemExit(main())
