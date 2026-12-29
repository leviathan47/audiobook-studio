from sonora.manuscript.narration import MAX_SEGMENT, Segment, plan_chapter, sentences, split_long, suggest_cast
from sonora.settings import Audio, CastMember, ChapterSettings, Narration, ProjectSettings, Pronunciation

BOOK = ProjectSettings(narration=Narration(voice="fake:one"))


def plan(text, book=BOOK, chapter=None, title="One"):
    return plan_chapter(title, text, book, chapter or ChapterSettings())


def test_sentences_respect_abbreviations_and_initials():
    assert sentences("Mr. Hall met J. R. Smith at 5 p.m. on Sunday. \"Hello!\" he said. Was it late? Yes.") == [
        "Mr. Hall met J. R. Smith at 5 p.m. on Sunday.", "\"Hello!\" he said.", "Was it late?", "Yes."]
    assert sentences("वह गया। फिर लौटा।") == ["वह गया।", "फिर लौटा।"]


def test_long_text_is_split_without_losing_words():
    text = "This is a sentence that has a fair number of words in it. " * 80 + "word " * 600
    pieces = split_long(text)
    assert max(map(len, pieces)) <= MAX_SEGMENT
    assert " ".join(pieces).split() == text.split()


def test_scene_breaks_become_pauses():
    segments = plan("First.\n\n* * *\n\nSecond.")
    assert [s.text for s in segments] == ["One", "First.", "Second."]
    assert segments[1].pause == Audio().scene_pause
    assert segments[2].pause == Audio().paragraph_pause


def test_chapter_settings_override_the_book():
    segments = plan("Hello.", chapter=ChapterSettings(voice="fake:two", rate=10))
    assert {(s.voice, s.rate) for s in segments} == {("fake:two", 10)}


def test_cast_speaks_only_its_own_lines():
    book = ProjectSettings(narration=Narration(voice="fake:one", speak_titles=False),
                           cast=[CastMember(name="Anna Bell", voice="fake:two")])
    def spoken(text):
        return [(s.text, s.voice[5:]) for s in plan(text, book)]
    assert spoken("“You came,” said Anna, smiling. “At last.”") == [
        ("“You came,”", "two"), ("said Anna, smiling.", "one"), ("“At last.”", "two")]
    assert spoken("Then Mark said, “Go home.”") == [("Then Mark said, “Go home.”", "one")]
    assert spoken("[Anna Bell] “Who is it?”") == [("“Who is it?”", "two")]
    assert spoken("[Editor's note] Not a tag.") == [("[Editor's note] Not a tag.", "one")]


def test_pronunciations_match_whole_words():
    book = ProjectSettings(narration=Narration(voice="fake:one", speak_titles=False),
                           pronunciations=[Pronunciation(find="Hermione", say="Her-my-oh-nee"),
                                           Pronunciation(find="St.", say="Saint")])
    assert plan("Hermione and Hermiones saw St. Ives.", book)[0].text == "Her-my-oh-nee and Hermiones saw Saint Ives."


def test_cast_suggestions_count_speakers():
    text = "“Hi,” said Anna.\n\n“Oh,” Anna said.\n\n“What?” he asked.\n\nMr. Hall replied, “No.”\n\n“So,” said Mr. Hall."
    assert suggest_cast([text]) == [{"name": "Anna", "lines": 2}, {"name": "Mr. Hall", "lines": 2}]


def test_voices_are_balanced(config, provider, tmp_path):
    import threading

    from sonora.audio.render import balance
    from sonora.tts.engine import SpeechEngine
    config.create_folders()
    provider.volume["two"] = 0.25
    engine = SpeechEngine(config, [provider])
    segments = [Segment("A long enough passage to measure, " * 4, f"fake:{name}", 0, 0, 0.5)
                for name in ("one", "two")]
    speech = [engine.speak(s.text, s.voice) for s in segments]
    gains = balance(segments, speech, threading.Event())
    assert gains["fake:two"] == 0 and -12 <= gains["fake:one"] < -9
    assert balance(segments[:1], speech[:1]) == {"fake:one": 0}
