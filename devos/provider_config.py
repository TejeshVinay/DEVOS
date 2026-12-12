"""Explicit external-provider configuration; secrets never exported to workers."""
from dataclasses import dataclass, field
import os
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True)
class ProviderConfig:
    base_url: str
    model: str
    api_key: str = field(repr=False)
    orchestrator_model: str | None = None
    timeout: int = 120


def load_provider_config(env_file=None, environment=None):
    environment=os.environ if environment is None else environment
    path=Path(env_file) if env_file else Path(__file__).resolve().parents[1]/'.env'
    settings={}
    if path.exists():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            name,sep,value=line.strip().partition('=')
            if sep and not name.startswith('#'):
                settings[name.strip()]=value.strip().strip('\"\'')
    def get(name,default=None):
        return environment.get(name,settings.get(name,default))
    key=get('DEVOS_MEETING_API_KEY') or get('OPENROUTER_API_KEY')
    model=get('DEVOS_MEETING_MODEL','google/gemini-4-argon')
    base=get('DEVOS_MEETING_BASE_URL','https://openrouter.ai/api/v1')
    url=urlsplit(base)
    if url.scheme!='https' or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError('Use a credential-free HTTPS provider endpoint')
    if not key or not model:
        raise ValueError('CONFIGURATION_REQUIRED: set OPENROUTER_API_KEY and DEVOS_MEETING_MODEL locally')
    return ProviderConfig(base.rstrip('/'),model,key,get('DEVOS_ORCHESTRATOR_MODEL'))
