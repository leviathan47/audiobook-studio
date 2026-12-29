"""Validated project settings, stored as JSON on each project."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .tts.edge import DEFAULT_VOICE


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Narration(_Model):
    voice: str = Field(DEFAULT_VOICE, max_length=200)
    rate: int = Field(0, ge=-50, le=50, description="Percent faster or slower")
    pitch: int = Field(0, ge=-50, le=50, description="Hertz higher or lower")
    speak_titles: bool = True


class CastMember(_Model):
    name: str = Field(min_length=1, max_length=80)
    voice: str = Field(max_length=200)
    rate: int = Field(0, ge=-50, le=50)
    pitch: int = Field(0, ge=-50, le=50)


class Pronunciation(_Model):
    find: str = Field(min_length=1, max_length=100)
    say: str = Field(max_length=200)


class Audio(_Model):
    loudness: Literal["audiobook", "online"] = "audiobook"
    paragraph_pause: float = Field(0.55, ge=0, le=5)
    scene_pause: float = Field(1.8, ge=0, le=10)
    title_pause: float = Field(1.2, ge=0, le=10)
    chapter_gap: float = Field(2.0, ge=0, le=15)
    ambience_db: int = Field(-24, ge=-50, le=-6)


class Book(_Model):
    subtitle: str = Field("", max_length=300)
    narrator: str = Field("", max_length=200)
    publisher: str = Field("", max_length=200)
    year: str = Field("", max_length=20)
    genre: str = Field("Audiobook", max_length=100)
    description: str = Field("", max_length=4000)
    copyright: str = Field("", max_length=300)


class Publish(_Model):
    title: str = Field("", max_length=300)
    description: str = Field("", max_length=8000)
    tags: str = Field("", max_length=1000)
    mention_ai: bool = True
    moving: bool = True  # use the book's animation in the video, if it has one


class ProjectSettings(_Model):
    narration: Narration = Field(default_factory=Narration)
    cast: list[CastMember] = Field(default_factory=list, max_length=60)
    pronunciations: list[Pronunciation] = Field(default_factory=list, max_length=500)
    audio: Audio = Field(default_factory=Audio)
    book: Book = Field(default_factory=Book)
    publish: Publish = Field(default_factory=Publish)
    size: Literal["best", "small", "smallest"] = "best"  # how much the finished files are compressed
    rights: Literal["", "own", "public_domain", "licensed"] = ""
    assets: dict[str, str] = Field(default_factory=dict)
    painting: str = Field("", max_length=60)  # shown on the cover when the book has no picture of its own


class ChapterSettings(_Model):
    """Overrides for one chapter. None means "same as the book"."""

    voice: str | None = Field(None, max_length=200)
    rate: int | None = Field(None, ge=-50, le=50)
    pitch: int | None = Field(None, ge=-50, le=50)
