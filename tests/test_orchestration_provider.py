import asyncio
import unittest
from devos.provider_config import ProviderConfig
from devos.orchestration.provider import StructuredProvider


class ProviderTests(unittest.TestCase):
    def test_each_turn_is_authenticated_and_schema_checked(self):
        requests=[]
        def transport(request,timeout):
            requests.append(request)
            return {'choices':[{'finish_reason':'stop','message':{'content':'{"text":"hello"}',
                'reasoning_details':[{'opaque':'signature'}]}}],'usage':{'total_tokens':7}}
        provider=StructuredProvider(ProviderConfig('https://openrouter.ai/api/v1','model','fixture-secret'),transport)
        for _ in range(2):
            result=asyncio.run(provider.generate('instructions',{'brief':'example'},{'text':str}))
            self.assertEqual(result['output']['text'],'hello')
            self.assertNotIn('reasoning_details',result)
        self.assertEqual(len(requests),2)
        self.assertTrue(all(r.get_header('Authorization')=='Bearer fixture-secret' for r in requests))

    def test_truncation_is_not_a_valid_artifact(self):
        provider=StructuredProvider(ProviderConfig('https://openrouter.ai/api/v1','model','fixture-secret'),
            lambda request,timeout: {'choices':[{'finish_reason':'length','message':{'content':'{}'}}]})
        with self.assertRaisesRegex(ValueError,'truncated'):
            asyncio.run(provider.generate('instructions',{},{}))

    def test_received_invalid_output_is_distinct_from_uncertain_transport(self):
        from devos.orchestration.provider import ProviderFailure
        provider=StructuredProvider(ProviderConfig('https://openrouter.ai/api/v1','model','fixture-secret'),
            lambda request,timeout: {'choices':[{'finish_reason':'stop','message':{'content':'not JSON'}}],'usage':{'total_tokens':3}})
        with self.assertRaises(ProviderFailure) as caught:
            asyncio.run(provider.generate('instructions',{},{}))
        self.assertFalse(caught.exception.uncertain)
        self.assertEqual(caught.exception.usage,{'total_tokens':3})
