"""Parse terminal commands and project-relative file mentions."""
from dataclasses import dataclass
import re


MENTION = re.compile(r'(?:^|\s)@(?:"([^"\r\n]+)"|([^\s"]+))(?=\s|$)')


@dataclass(frozen=True)
class Prompt:
    command: str | None
    text: str
    mentions: tuple[str, ...]


def parse_prompt(value):
    value = value.strip()
    name, _, remainder = value.partition(" ")
    command = name[1:] if name.startswith("/") else None
    body = remainder if command is not None else value
    mentions = tuple(match.group(1) or match.group(2) for match in MENTION.finditer(body))
    return Prompt(command, MENTION.sub("", body).strip(), mentions)

