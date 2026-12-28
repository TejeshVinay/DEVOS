"""Backend-only OpenRouter transport for Council meetings."""
from llm.providers.openai_compat import OpenAICompatProvider
from llm.registry import register


class OpenRouterProvider(OpenAICompatProvider):
    default_base_url = 'https://openrouter.ai/api/v1'


register('openrouter', OpenRouterProvider, key_env=('OPENROUTER_API_KEY',),
         model_env=('OPENROUTER_MODEL',), default_model='google/gemini-4-argon')
