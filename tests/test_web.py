from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from fastapi.testclient import TestClient
from devos.api.app import create_app
from devos.meeting_service import MeetingService
from devos.ipc import OperatorClient, IPCError
from devos.application.gateway import MeetingGateway
from test_meetings_e2e import FakeProvider


class WebTests(unittest.TestCase):
    def test_transient_transport_retry_reuses_controller_command_without_poisoning(self):
        class Remote(OperatorClient):
            def __init__(self): self.ids=[]
            def call_command(self,method,args,command_id):
                self.ids.append(command_id)
                if len(self.ids)==1: raise IPCError('CONTROLLER_UNAVAILABLE: disconnected')
                return {'id':'one-run'}
        with TemporaryDirectory() as tmp:
            remote=Remote(); gateway=MeetingGateway(remote,Path(tmp)/'receipts.db')
            with self.assertRaises(IPCError): gateway.mutate('original','start_project_run','project')
            self.assertEqual(gateway.mutate('original','start_project_run','project'),{'id':'one-run'})
            self.assertEqual(remote.ids,['web:original','web:original'])

    def setUp(self):
        self.tmp=TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.source=self.root/'source'; self.source.mkdir()
        self.provider=FakeProvider(); self.service=MeetingService(self.root/'control',self.provider)
        self.app=create_app(self.service,origin='http://testserver')
        self.client=TestClient(self.app); self.addCleanup(self.client.close)
        self.origin={'Origin':'http://testserver'}

    def login(self):
        reply=self.client.post('/api/session',headers=self.origin,json={'token':self.app.state.bootstrap_token})
        self.assertEqual(reply.status_code,200)
        return {**self.origin,'X-CSRF-Token':reply.json()['csrf']}

    def test_auth_origin_and_fixed_operations(self):
        self.assertEqual(self.client.get('/api/projects').status_code,401)
        self.assertEqual(self.client.get('/api/session').status_code,401)
        headers=self.login()
        self.assertEqual(self.client.get('/api/projects').json(),[])
        self.assertEqual(self.client.post('/api/projects',headers={**headers,'Origin':'https://evil.example'},json={}).status_code,403)
        self.assertEqual(self.client.post('/api/projects',headers=self.origin,json={}).status_code,403)
        self.assertEqual(self.client.get('/api/projects',headers={'Host':'evil.example'}).status_code,403)
        self.assertEqual(self.client.get('/.env').status_code,404)
        self.assertEqual(self.client.get('/favicon.ico').status_code,204)
        self.assertEqual(self.client.post('/api/_launch',headers=headers,json={}).status_code,404)
        self.assertEqual(self.provider.calls,[])

    def test_launch_token_is_single_use_and_json_body_bounded(self):
        token=self.app.state.bootstrap_token
        headers=self.login()
        self.assertEqual(self.client.post('/api/session',headers=self.origin,json={'token':token}).status_code,401)
        self.assertEqual(self.client.post('/api/projects',headers=headers,json={'description':'x'*70000}).status_code,413)

    def test_project_registration_validation_and_no_implicit_start(self):
        headers=self.login()
        self.assertEqual(self.client.post('/api/projects',headers=headers,json={'name':'Incomplete'}).status_code,422)
        result=self.client.post('/api/projects',headers=headers,json={
            'name':'Greeting','location':str(self.source),'description':'Build greeting','attachments':[],'repo_url':None})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(len(self.client.get('/api/projects').json()),1)
        self.assertEqual(self.provider.calls,[])

    def test_run_commands_have_validated_payloads_and_stable_receipts(self):
        headers=self.login()
        project=self.client.post('/api/projects',headers=headers,json={'name':'Greeting','location':str(self.source),'description':'Build greeting'}).json()
        url=f'/api/projects/{project["id"]}/runs'
        payload={'command_id':'test-start'}
        first=self.client.post(url,headers=headers,json=payload)
        self.assertEqual(first.status_code,200,first.text)
        self.assertEqual(self.client.post(url,headers=headers,json=payload).json(),first.json())
        self.assertEqual(len(self.service.list_project_runs(project['id'])),1)
        # Let this isolated fake job settle before TemporaryDirectory cleanup.
        for thread in self.service.jobs.values(): thread.join(5)
        run=self.client.get(url).json()[-1]
        state_url=url+'/'+run['id']
        state=self.client.get(state_url).json()
        self.assertEqual(state['status'],'PAUSED')
        answer=self.client.post(state_url+'/answer',headers=headers,json={'command_id':'answer-1','epoch':state['epoch'],
            'question_id':state['questions'][0]['id'],'text':'Hello'})
        self.assertEqual(answer.status_code,200,answer.text)
        resumed=self.client.post(state_url+'/resume',headers=headers,json={'command_id':'resume-1','epoch':state['epoch']})
        self.assertEqual(resumed.status_code,200,resumed.text)
        for thread in self.service.jobs.values(): thread.join(5)
        state=self.client.get(state_url).json()
        self.assertEqual(state['phase'],'AWAITING_ARTIFACT_APPROVAL')
        for artifact in state['artifacts']:
            if artifact['required']:
                reply=self.client.post(state_url+'/artifacts/approve',headers=headers,json={'command_id':'approve-'+artifact['name'],
                    'epoch':state['epoch'],'name':artifact['name'],'digest':artifact['digest']})
                self.assertEqual(reply.status_code,200,reply.text)
        self.assertEqual(self.client.get(state_url).json()['phase'],'ARTIFACTS_APPROVED')
