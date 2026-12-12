"""One authenticated structured call; ambiguous requests are never auto-retried."""
import asyncio
import json
from urllib.request import Request, build_opener
from urllib.error import HTTPError

from ..meeting_llm import NoRedirect


class ProviderFailure(ValueError):
    def __init__(self,message,*,uncertain,usage=None):
        super().__init__(message)
        self.uncertain=uncertain
        self.usage=usage or {}


class StructuredProvider:
    def __init__(self,config,transport=None):
        self.config=config
        self.transport=transport or self._request

    @staticmethod
    def _request(request,timeout):
        try:
            with build_opener(NoRedirect()).open(request,timeout=timeout) as response:
                raw=response.read(2_000_001)
                if len(raw)>2_000_000:
                    raise ValueError('Provider response exceeds supported size')
                return json.loads(raw)
        except HTTPError as exc:
            raise ProviderFailure(f'Provider HTTP {exc.code}; verify access and model configuration',uncertain=exc.code>=500 or exc.code==408) from None
        except (OSError,ValueError):
            raise ValueError('Provider request failed; outcome may be unknown. Do not blindly replay.') from None

    async def generate(self,instructions,context,schema,*,orchestrator=False):
        schema_hint={name:kind.__name__ for name,kind in schema.items()}
        body=dict(model=(self.config.orchestrator_model or self.config.model) if orchestrator else self.config.model,
                  messages=[dict(role='system',content=instructions+'\nReturn only a JSON object. Required fields/types: '+json.dumps(schema_hint)),
                            dict(role='user',content=json.dumps(context,ensure_ascii=False))],
                  reasoning={'enabled':True},max_tokens=8192)
        request=Request(self.config.base_url+'/chat/completions',data=json.dumps(body).encode(),headers={
            'Authorization':'Bearer '+self.config.api_key,'Content-Type':'application/json','User-Agent':'DevOS/0.2'})
        raw=await asyncio.to_thread(self.transport,request,self.config.timeout)
        if not isinstance(raw,dict):
            raise ProviderFailure('Invalid provider response envelope',uncertain=False)
        choice={}
        try:
            choice=raw['choices'][0]
            if choice.get('finish_reason')!='stop':
                raise ValueError('Provider output truncated or unfinished')
            content=choice['message']['content']
            if not isinstance(content,str):
                raise ValueError('Missing public response')
            cleaned=content.strip()
            if cleaned.startswith('```'):
                cleaned='\n'.join(cleaned.splitlines()[1:-1])
            output=json.loads(cleaned)
            if not isinstance(output,dict) or any(type(output.get(name)) is not kind for name,kind in schema.items()):
                raise ValueError('Invalid structured response schema')
            # Do not collect or distribute private reasoning. Each turn carries
            # explicit public context, not opaque cross-agent reasoning histories.
            return dict(output=output,usage=raw.get('usage') or {},request_id=raw.get('id'))
        except (KeyError,IndexError,TypeError,ValueError) as exc:
            message='Provider output truncated or unfinished' if choice.get('finish_reason')!='stop' else 'Invalid structured provider response; correct and explicitly resume'
            raise ProviderFailure(message,uncertain=False,usage=raw.get('usage') or {}) from None
