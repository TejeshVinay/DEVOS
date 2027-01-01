"""Focused Council integration checks; never read credentials or call a provider."""
import asyncio
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engineering-council-main'))
from gateway.runner import WorkspaceRun
from meetings.config import Settings


class CouncilLiveTests(unittest.IsolatedAsyncioTestCase):
    def test_model_check_reports_provider_errors(self):
        from devos.opencode_planner import LUNA, planning_failure
        for kind, detail, expected in [
            ("provider.auth", "", "authentication failed"),
            ("provider.free-limit", "rate limit", "free usage limit"),
            ("provider.quota", "prepayment credits are depleted", "prepaid credits"),
            ("provider.error", "HTTP 429", "quota"),
        ]:
            with self.subTest(kind=kind):
                response = planning_failure(LUNA, [{"error": {"type": kind, "message": detail}}])
                self.assertIn(expected, response)

    async def test_no_design_votes_cannot_mean_approval(self):
        from meetings.design_review import run_design_review
        from meetings.storage import MeetingStore
        from unittest.mock import patch
        rep=SimpleNamespace(note=lambda *a:None,warn=lambda *a:None,publish=lambda *a:None)
        with TemporaryDirectory() as tmp, patch('meetings.design_review._round',new=AsyncMock(return_value=[])):
            _,review=await run_design_review(None,Settings(),'brief',object(),{'DEV_1':'FRONTEND'},MeetingStore(Path(tmp)),rep)
        self.assertFalse(review.agreed)

    def test_browser_shows_concurrent_agent_activity_without_reasoning(self):
        from gateway.bridges import MeetingBridge
        from llm.errors import LLMEvent
        from unittest.mock import Mock
        narrator=SimpleNamespace(agent=Mock(),say=Mock())
        bridge=MeetingBridge(SimpleNamespace(narrator=narrator))
        for n in range(1,4): bridge.llm_event(LLMEvent('start',f'talk1:DEV_{n}'))
        self.assertEqual(narrator.agent.call_count,3)
        self.assertEqual([c.kwargs['status'] for c in narrator.agent.call_args_list],['active']*3)
        bridge.llm_event(LLMEvent('thought','talk1:DEV_1',text='private reasoning'))
        narrator.say.assert_not_called()
        bridge.llm_event(LLMEvent('done','talk1:DEV_1'))
        self.assertEqual(narrator.agent.call_args.kwargs['status'],'idle')

    async def test_child_cancellation_propagates_as_cancellation(self):
        from meetings.conversation import run_conversation
        from meetings.models import AgentProposal, ScrumNote
        from meetings.storage import MeetingStore
        from unittest.mock import patch
        class Fake:
            async def generate(self,*a,**kw): return ScrumNote(summary='Continue')
        agents=['DEV_1','DEV_2','DEV_3']
        rep=SimpleNamespace(note=lambda *a:None,warn=lambda *a:None,publish=lambda *a:None)
        with TemporaryDirectory() as tmp, patch('meetings.conversation.concurrent_round',new=AsyncMock(return_value=[asyncio.CancelledError()]*3)):
            with self.assertRaises(asyncio.CancelledError):
                await run_conversation(Fake(),Settings().for_team(3),'brief',
                    {a:AgentProposal(thesis='Greeting',components=[]) for a in agents},dict.fromkeys(agents,'FRONTEND'),MeetingStore(Path(tmp)),rep)

    async def test_launcher_team_size_is_enforced_before_work(self):
        from gateway.runner import Conflict
        run=SimpleNamespace(active=False,settings=SimpleNamespace(meeting_team_size=3,meetings_only=True,repo=None))
        with self.assertRaises(Conflict):
            await WorkspaceRun.start(run,'brief',team_size=6)

    async def test_no_replay_rejects_fast_transient_fallback(self):
        from llm.structured import StructuredClient
        from llm.errors import TransientError
        from meetings.models import ScrumNote
        calls=[]
        class Provider:
            name='test'
            def json_policy(self,model): return {'json_mode':True,'schema':False,'thoughts':False}
            async def complete(self,*a,**kw):
                calls.append(1)
                raise ConnectionError('temporary server error')
        settings=Settings(max_attempts=1,allow_paid_retries=False)
        # A strict switch is separate from the historical attempt/fallback policy.
        settings=SimpleNamespace(**settings.__dict__,redact=lambda s:s)
        with self.assertRaises(Exception):
            await StructuredClient(settings,Provider()).generate('test',ScrumNote,stage='test')
        self.assertEqual(len(calls),1)

    async def test_no_replay_does_not_resubmit_failed_proposal(self):
        from meetings.conversation import run_proposals
        from meetings.models import AgentProposal
        from meetings.storage import MeetingStore
        calls=[]
        class Fake:
            async def generate(self,*a,stage,**kw):
                calls.append(stage)
                if stage.endswith('DEV_2'): raise TimeoutError('uncertain send')
                return AgentProposal(thesis='Done',components=[])
        settings=Settings(min_quorum=1,allow_paid_retries=False)
        rep=SimpleNamespace(note=lambda *a:None,warn=lambda *a:None,publish=lambda *a:None)
        with TemporaryDirectory() as tmp:
            await run_proposals(Fake(),settings,'brief',{'DEV_1':'FRONTEND','DEV_2':'BACKEND'},{},MeetingStore(Path(tmp)),rep,agents=['DEV_1','DEV_2'])
        self.assertEqual(calls.count('proposal:DEV_2'),1)

    async def test_meetings_only_autopilot_callback_never_spawns(self):
        from gateway.autopilot import on_question, answer_later
        from unittest.mock import Mock
        run=SimpleNamespace(settings=SimpleNamespace(meetings_only=True),standup=SimpleNamespace(autopilot=True),spawn=Mock(side_effect=lambda coro:coro.close()))
        on_question(run,'q','meeting','Question','context',['A','B'],'A')
        run.spawn.assert_not_called()
        # Also guard callbacks that were already scheduled before the switch.
        await answer_later(run,'q','Question','context',['A','B'],'A')

    async def test_real_conversation_uses_completed_peer_rounds(self):
        from meetings.conversation import run_conversation
        from meetings.models import AgentProposal, AgentTurn, ScrumNote, Utterance
        from meetings.storage import MeetingStore
        from unittest.mock import patch
        active=0; peak=0; contexts=[]
        def turn_prompt(agent,*args):
            # args after agent: skill,phase,spoken,ctx,proposal,proposals,roster,rounds,note,turns,...
            completed=args[7]
            contexts.append((agent,len(completed),sum(len(r.turns) for r in completed),len(args[9])))
            return agent
        class Fake:
            async def generate(self,prompt,schema,*,stage,system=''):
                nonlocal active,peak
                if schema is ScrumNote: return ScrumNote(summary='Continue',ready_to_wrap=False)
                active+=1; peak=max(peak,active)
                await asyncio.sleep(0.01)
                active-=1
                return AgentTurn(agent_id=prompt,utterances=[Utterance(kind='BUILD_ON',text='A real contribution')])
        rep=SimpleNamespace(note=lambda *a:None,publish=lambda *a:None,warn=lambda *a:None)
        agents=['DEV_1','DEV_2','DEV_3']
        proposals={a:AgentProposal(agent_id=a,thesis='Greeting',components=[]) for a in agents}
        with TemporaryDirectory() as tmp, patch('meetings.conversation.prompts.turn_prompt',side_effect=turn_prompt):
            rounds,_,_=await run_conversation(Fake(),Settings(max_concurrency=3).for_team(3),'brief',proposals,
                                            dict(zip(agents,['FRONTEND','BACKEND','DEVOPS'])),MeetingStore(Path(tmp)),rep)
        self.assertEqual(peak,3)
        self.assertEqual([len(r.turns) for r in rounds],[3,3])
        self.assertEqual([c[1:] for c in contexts],[(0,0,0)]*3+[(1,3,0)]*3)

    async def test_openrouter_request_enables_reasoning(self):
        import httpx, json
        from llm.providers.openrouter import OpenRouterProvider
        from llm.provider import ProviderConfig
        bodies=[]
        async def handle(request):
            bodies.append(json.loads(request.content))
            return httpx.Response(200,text='data: {"choices":[{"delta":{"content":"{}"}}]}\n\ndata: [DONE]\n\n')
        provider=OpenRouterProvider(ProviderConfig(name='openrouter',api_key='fake',model='google/gemini-4-argon'))
        await provider.http.aclose()
        provider.http=httpx.AsyncClient(base_url=provider.base_url,transport=httpx.MockTransport(handle))
        try:
            await provider.complete('test',model=provider.config.model,system='',temperature=0.1,max_tokens=128,json_mode=True,use_schema=False,thoughts=False)
            self.assertEqual(bodies[0].get('reasoning'),{'enabled':True})
        finally:
            await provider.http.aclose(); provider.sync_http.close()

    def test_completed_review_retains_full_messages_after_reset(self):
        from gateway.narrator import Narrator
        from gateway.projection import Projection
        with TemporaryDirectory() as tmp:
            log = Path(tmp) / 'events.jsonl'
            projection = Projection('workspace-demo', log)
            text = 'A long response. ' * 240 + 'Final detail.'
            Narrator(projection).say('01', 'DEV_1', text)
            projection.emit('phase.changed', {'phaseId': 'prd'})
            projection.emit('workspace.reset', {})
            restored = Projection('workspace-demo', log)
            self.assertEqual(restored.messages, [])
            self.assertEqual(restored.previous_review['messages'][0]['text'], text)

    def test_private_browser_launch_and_same_origin_commands(self):
        from fastapi.testclient import TestClient
        from devos.council_live import secure_browser_app
        from gateway.app import create_app
        from gateway.config import GatewaySettings
        from gateway.runner import Deps
        with TemporaryDirectory() as tmp:
            settings=GatewaySettings(meetings_only=True,memory=False,a2a=False,token='test-session',
                                     output_dir=Path(tmp)/'out',data_dir=Path(tmp)/'data',heartbeat_seconds=0)
            app=secure_browser_app(create_app(settings,Deps(lambda:Settings(),lambda s:None)),settings)
            with TestClient(app,base_url='http://127.0.0.1:8000') as client:
                self.assertEqual(client.get('/workspace/workspace-demo/snapshot').status_code,401)
                self.assertEqual(client.get('/launch/test-session').status_code,200)
                self.assertEqual(client.get('/workspace/workspace-demo/snapshot').status_code,200)
                self.assertEqual(client.get('/health',headers={'Host':'evil.example'}).status_code,403)
                self.assertEqual(client.post('/workspace/workspace-demo/commands',headers={'Origin':'https://evil.example'},json={}).status_code,403)
                self.assertEqual(client.post('/workspace/workspace-demo/commands',json={}).status_code,403)
                self.assertEqual(client.post('/workspace/workspace-demo/standup/control',headers={'Origin':'http://127.0.0.1:8000'},json={'mode':'autopilot'}).status_code,409)
                self.assertEqual(client.get('/launch/test-session').status_code,401)

    def test_openrouter_registered_with_correct_endpoint(self):
        from llm import registry
        from llm.provider import ProviderConfig
        entry=registry.entry('openrouter')
        self.assertIn('OPENROUTER_API_KEY',entry.key_env)
        provider=entry.factory(ProviderConfig(name='openrouter',api_key='not-a-real-key',model='google/gemini-4-argon'))
        self.assertEqual(provider.base_url,'https://openrouter.ai/api/v1')
        asyncio.run(provider.http.aclose())
        provider.sync_http.close()

    async def test_meetings_only_never_enters_build(self):
        narrator=SimpleNamespace(system=lambda *a:None, meet=lambda *a:None, agent=lambda *a,**kw:None)
        run=SimpleNamespace(settings=SimpleNamespace(meetings_only=True), narrator=narrator,
                            _meeting=AsyncMock(), _build=AsyncMock(), set_phase=Mock(), p=SimpleNamespace(agents={}), project_name='Test')
        await WorkspaceRun._run(run, object())
        run._meeting.assert_awaited_once()
        run._build.assert_not_awaited()
        self.assertEqual(run.state,'awaiting_artifact_review')
        run.set_phase.assert_called_once_with('prd')

    def test_team_turn_budget_allows_two_rounds(self):
        settings=Settings().for_team(3)
        self.assertGreaterEqual(settings.conversation_max_turns, 3*settings.conversation_min_turns_each)

    async def test_concurrent_round_overlaps_and_preserves_order(self):
        from meetings.conversation import concurrent_round
        active=0; peak=0
        async def speak(agent):
            nonlocal active, peak
            active+=1; peak=max(peak,active)
            await asyncio.sleep(0.01)
            active-=1
            return agent
        result=await concurrent_round(['DEV_1','DEV_2','DEV_3'], speak, 3)
        self.assertEqual(result,['DEV_1','DEV_2','DEV_3'])
        self.assertEqual(peak,3)


if __name__=='__main__': unittest.main()
