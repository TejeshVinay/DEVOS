from pydantic import BaseModel, ConfigDict, Field


class Input(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)


class Session(Input):
    token: str=Field(min_length=1,max_length=256)


class Project(Input):
    name: str=Field(min_length=1,max_length=160)
    location: str=Field(min_length=1,max_length=4096)
    description: str=Field(min_length=1,max_length=32000)
    attachments: list[str]=Field(default_factory=list,max_length=20)
    repo_url: str | None=None
    command_id: str=Field(default='',max_length=128)


class Command(Input):
    command_id: str=Field(min_length=1,max_length=128)


class EpochCommand(Command):
    epoch: int=Field(ge=1,strict=True)


class Interaction(EpochCommand):
    kind: str=Field(pattern='^(question|insight|change|stop)$')
    text: str=Field(min_length=1,max_length=32000)


class Answer(EpochCommand):
    question_id: str=Field(min_length=1,max_length=128)
    text: str=Field(min_length=1,max_length=32000)


class Recovery(Command):
    choice: str=Field(pattern='^(continue|new)$')


class Artifact(EpochCommand):
    name: str=Field(min_length=1,max_length=128)
    digest: str=Field(pattern='^[0-9a-f]{64}$')


class ArtifactName(Command):
    name: str=Field(min_length=1,max_length=128)
