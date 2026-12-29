"""The contract every speech engine follows."""

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Capabilities:
    rate: bool = False
    pitch: bool = False
    offline: bool = False
    sentence_times: bool = False


@dataclass(frozen=True)
class Voice:
    id: str  # "provider:name", unique across engines
    name: str
    locale: str
    language: str
    gender: str = ""
    provider: str = ""
    note: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class Mark:
    """When one sentence is spoken, in seconds."""

    start: float
    end: float
    text: str


@dataclass
class Speech:
    audio: bytes
    format: str  # "mp3" or "wav"
    marks: list[Mark] = field(default_factory=list)


class TTSError(Exception):
    """`retry` says whether trying again could help. `offline` means the engine can't be reached at all."""

    def __init__(self, message: str, *, retry: bool = True, offline: bool = False):
        super().__init__(message)
        self.message = message
        self.retry = retry
        self.offline = offline


class TTSProvider(ABC):
    id: str
    label: str
    description: str = ""
    capabilities = Capabilities()
    concurrency = 1

    def at_once(self, voice: str) -> int:
        """How many passages may be asked for at the same time with this voice."""
        return self.concurrency

    def status(self) -> tuple[bool, str]:
        """(ready, explanation when it isn't)"""
        return True, ""

    @abstractmethod
    def voices(self) -> list[Voice]: ...

    @abstractmethod
    def speak(self, text: str, voice: str, rate: int = 0, pitch: int = 0) -> Speech:
        """Blocking. `voice` is the name without the provider prefix. Raises TTSError."""
