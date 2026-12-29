import io
import zipfile

import docx
import pymupdf
import pytest
from ebooklib import epub

from sonora.errors import SonoraError
from sonora.ingest import read_book
from sonora.manuscript.chapters import SCENE, build_chapters


def chapters_of(name, data):
    return build_chapters(read_book(name, data if isinstance(data, bytes) else data.encode()))


def titles(chapters):
    return [c.title for c in chapters]


def test_text_encodings_are_detected():
    for encoding in ("utf-8", "utf-8-sig", "utf-16", "utf-16-le", "cp1252"):
        document = read_book("a.txt", "“Café,” she said. It was naïve.".encode(encoding))
        assert document.blocks[0].text == "“Café,” she said. It was naïve.", encoding
    assert "accented" in read_book("a.txt", "Café".encode("cp1252")).warnings[0]


def test_hard_wrapped_lines_become_paragraphs_and_dialogue_stays_apart():
    text = ("It was the best of times and it was the worst of times, as\n"
            "everyone who had been there agreed when they were asked\n"
            "about it later.\n\n"
            "“Yes,” he said.\n“No,” she said.\n")
    chapters, _ = chapters_of("a.txt", text)
    assert chapters[0].text.split("\n\n") == [
        "It was the best of times and it was the worst of times, as everyone who had been there agreed when they "
        "were asked about it later.", "“Yes,” he said.", "“No,” she said."]


def test_contents_page_is_set_aside_not_lost():
    body = "Something happened here that took a while to tell, and it went on for some time. " * 5
    text = ("My Book\n\nContents\n\nChapter 1\nChapter 2\nChapter 3\n\n"
            + "".join(f"Chapter {n}\n\n{body}\n\n" for n in (1, 2, 3)))
    chapters, _ = chapters_of("a.txt", text)
    assert titles(chapters) == ["Introduction", "Contents", "Chapter 1", "Chapter 2", "Chapter 3"]
    assert chapters[1].included is False
    assert "Chapter 2" in chapters[1].text


def test_ordinary_sentences_are_not_headings():
    text = "Chapter 1\n\nHe waited.\n\nPart two of the plan had failed.\n\nChapter 2\n\nShe left."
    chapters, _ = chapters_of("a.txt", text)
    assert titles(chapters) == ["Chapter 1", "Chapter 2"]
    assert "Part two of the plan had failed." in chapters[0].text


def test_subtitle_on_the_next_line_joins_the_title():
    chapters, _ = chapters_of("a.txt", "CHAPTER I.\n\nThe Long Road\n\nIt began.\n\nCHAPTER II.\n\nHome\n\nIt ended.")
    assert titles(chapters) == ["CHAPTER I: The Long Road", "CHAPTER II: Home"]


def test_gutenberg_licence_is_kept_but_not_narrated():
    text = ("The Project Gutenberg eBook of X\n\n*** START OF THE PROJECT GUTENBERG EBOOK X ***\n\nChapter 1\n\nHello "
            "there.\n\nChapter 2\n\nGoodbye.\n\n*** END OF THE PROJECT GUTENBERG EBOOK X ***\n\nLicence terms.")
    chapters, _ = chapters_of("a.txt", text)
    assert [(c.title, c.included) for c in chapters] == [
        ("Project Gutenberg notice", False), ("Chapter 1", True), ("Chapter 2", True),
        ("Project Gutenberg notice", False)]
    assert "Licence terms." in chapters[-1].text


def test_long_book_without_chapters_is_divided():
    text = "\n\n".join(f"Paragraph {n}. " + "Words go here and carry on. " * 20 for n in range(120))
    chapters, report = chapters_of("a.txt", text)
    assert titles(chapters)[:2] == ["Part 1", "Part 2"]
    assert "No chapter headings" in report["warnings"][0]
    assert "\n\n".join(c.text for c in chapters).count("Paragraph ") == 120


def test_ocr_repairs_are_counted():
    chapters, report = chapters_of("a.txt", "The ﬁrst of\u00adﬁce was open .\n\n| was there , too.\n\n~^`")
    assert chapters[0].text == "The first office was open .\n\nI was there, too."
    assert {r["what"] for r in report["repairs"]} >= {"joined letters separated", "misread letters corrected"}
    assert report["removed"][0]["text"] == "~^`"


def test_hindi_joiners_survive():
    text = "क्‍या यह ठीक है? र्‍या"
    assert chapters_of("a.txt", text)[0][0].text == text


def make_pdf(pages, header="The Winter Road", toc=None):
    document = pymupdf.open()
    for number, paragraphs in enumerate(pages, start=1):
        page = document.new_page()
        page.insert_text((72, 40), header, fontsize=9)
        y = 110
        for size, text in paragraphs:
            for line in text.split("\n"):
                page.insert_text((72, y), line, fontsize=size)
                y += size * 1.25
            y += 14
        page.insert_text((300, 815), str(number), fontsize=9)
    if toc:
        document.set_toc(toc)
    return document.tobytes()


def test_pdf_headers_page_numbers_and_hyphens():
    data = make_pdf([
        [(20, "Chapter 1"), (11, "The road went on for a very long way and the tra-\nveller was tired. He kept on\nwalking"),],
        [(11, "until the evening came."), (11, "Then he slept.")],
        [(20, "Chapter 2"), (11, "Morning came.")],
        [(11, "It was cold.")],
    ])
    chapters, report = chapters_of("a.pdf", data)
    assert titles(chapters) == ["Chapter 1", "Chapter 2"]
    assert chapters[0].text == ("The road went on for a very long way and the traveller was tired. He kept on walking "
                                "until the evening came.\n\nThen he slept.")
    removed = {(r["reason"], r["text"]) for r in report["removed"]}
    assert ("Repeated page header", "The Winter Road") in removed
    assert any(reason == "Page number" for reason, _ in removed)


@pytest.mark.parametrize("numbers", [("1", "2", "3"), ("I.", "II.", "III.")])
def test_pdf_chapters_headed_only_by_a_number(numbers):
    pages = []
    for number in numbers:
        pages += [[(11, number), (11, "It began here.")], [(11, "It went on."), (11, "And on.")]]
    chapters, report = chapters_of("a.pdf", make_pdf(pages))
    assert titles(chapters) == ["1", "2", "3"]
    assert all("It went on." in c.text for c in chapters)
    assert any(r["reason"] == "Page number" for r in report["removed"])


def test_page_numbers_alone_are_not_chapters():
    chapters, _ = chapters_of("a.pdf", make_pdf([[(11, f"Some words on a page, {w}.")] for w in "abcdef"]))
    assert len(chapters) == 1


def test_copyright_page_before_the_first_chapter_is_not_narrated():
    chapters, _ = chapters_of("a.txt", "Copyright 2020 A. Writer. All rights reserved.\n\n"
                              "Chapter 1\n\nIt began.\n\nChapter 2\n\nIt ended.")
    assert [c.included for c in chapters] == [False, True, True]
    assert "All rights reserved" in chapters[0].text


def test_pdf_chapters_marked_only_by_a_plain_title():
    names = ["The Long Road", "A Quiet Town", "Home Again"]
    pages = []
    for name in names:
        pages += [[(11, name), (11, "It began in the morning, as things do.")], [(11, "Then it was over.")]]
    chapters, report = chapters_of("a.pdf", make_pdf(pages))
    assert titles(chapters) == names
    assert "look like titles" in report["warnings"][0]


def test_pdf_footnotes_are_set_aside_not_lost():
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 100), "Chapter 1", fontsize=18)
    page.insert_text((72, 140), "The river ran east for many miles.", fontsize=11)
    page.insert_text((72, 154), "In 1840 there were 3 bridges.", fontsize=11)
    page.insert_text((72, 700), "1 See the old survey of the river.", fontsize=8)
    page.insert_text((72, 710), "It was printed twice.", fontsize=8)
    chapters, report = chapters_of("a.pdf", document.tobytes())
    assert chapters[0].text == "The river ran east for many miles. In 1840 there were 3 bridges."
    assert ("Footnote", "1 See the old survey of the river. It was printed twice.") in {
        (r["reason"], r["text"]) for r in report["removed"]}


def test_pdf_bookmarks_name_the_chapters():
    data = make_pdf([[(11, "It started quietly.")], [(11, "It ended loudly.")]], header="",
                    toc=[[1, "Quiet", 1], [1, "Loud", 2]])
    chapters, _ = chapters_of("a.pdf", data)
    assert titles(chapters) == ["Quiet", "Loud"]
    assert chapters[1].text == "It ended loudly."


def test_scanned_pages_are_recognised_even_with_an_app_stamp():
    document = pymupdf.open()
    picture = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), False)
    for _ in range(4):
        page = document.new_page()
        page.insert_image(page.rect, pixmap=picture, keep_proportion=False)
        page.insert_text((400, 830), "Scanned by an app", fontsize=8)
    found = read_book("a.pdf", document.tobytes())
    assert found.scanned == [1, 2, 3, 4] and not found.blocks
    lines = [{"text": t, "x0": 70, "x1": 500, "y0": 100 + 30 * i, "y1": 100 + 30 * i + h, "block": i, "notes": [],
              "bold": False, "size": h} for i, (t, h) in enumerate([("Chapter 1", 14), ("It began.", 10), ("Then", 11)])]
    pages = {n: [{**line, "text": line["text"].replace("1", str(n))} for line in lines] for n in range(1, 5)}
    read = read_book("a.pdf", document.tobytes(), ocr=pages)
    assert not read.scanned
    assert titles(build_chapters(read)[0]) == [f"Chapter {n}" for n in range(1, 5)]


def test_locked_pdfs_are_explained():
    locked = pymupdf.open()
    locked.new_page().insert_text((72, 72), "Secret")
    data = locked.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    with pytest.raises(SonoraError, match="password"):
        read_book("a.pdf", data)


def make_epub(parts, toc=True):
    book = epub.EpubBook()
    book.set_identifier("x")
    book.set_title("Two Roads")
    book.set_language("en")
    book.add_author("A. Writer")
    items = []
    for name, title, html in parts:
        item = epub.EpubHtml(title=title or name, file_name=f"{name}.xhtml")
        item.content = f"<html><body>{html}</body></html>"
        book.add_item(item)
        items.append((item, title))
    book.toc = [epub.Link(f"{i.file_name}", t, f"id{n}") for n, (i, t) in enumerate(items) if t] if toc else []
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav"] + [i for i, _ in items]
    output = io.BytesIO()
    epub.write_epub(output, book)
    return output.getvalue()


def test_epub_uses_its_contents_list_and_joins_split_files():
    data = make_epub([("a", "The Start", "<h1>The Start</h1><p>One<sup><a href='#n1'>1</a></sup> day.</p><hr/><p>Then.</p>"),
                      ("b", None, "<p>More of the start.</p>"),
                      ("c", "The End", "<h2>The End</h2><p>Over &amp; done.<br/>Truly.</p>")])
    document = read_book("a.epub", data)
    assert (document.title, document.author, document.language) == ("Two Roads", "A. Writer", "en")
    chapters, report = build_chapters(document)
    assert [(c.title, c.text) for c in chapters] == [
        ("The Start", f"One day.\n\n{SCENE}\n\nThen.\n\nMore of the start."),
        ("The End", "Over & done.\n\nTruly.")]
    assert {r["reason"] for r in report["removed"]} == {"Contents page", "Footnote numbers"}


def test_epub_without_contents_uses_headings():
    data = make_epub([("a", None, "<h1>One</h1><p>First.</p>"), ("b", None, "<h1>Two</h1><p>Second.</p>")], toc=False)
    assert titles(chapters_of("a.epub", data)[0]) == ["One", "Two"]


def test_docx_headings_tables_and_headers():
    source = docx.Document()
    source.core_properties.author = "B. Writer"
    source.sections[0].header.paragraphs[0].text = "Draft 3"
    source.add_heading("The Whole Book", 0)
    for name in ("Morning", "Evening"):
        source.add_heading(name, 1)
        source.add_paragraph(f"{name} text.")
    table = source.add_table(1, 2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Left", "Right"
    output = io.BytesIO()
    source.save(output)
    chapters, report = chapters_of("a.docx", output.getvalue())
    assert titles(chapters) == ["Introduction", "Morning", "Evening"]
    assert chapters[2].text == "Evening text.\n\nLeft, Right"
    assert report["removed"][0] == {"text": "Draft 3", "reason": "Page header", "where": ""}


def test_html_ignores_scripts_and_menus():
    html = ("<html lang='en'><head><title>Tale</title><meta name='author' content='C. Writer'><style>p{}</style></head>"
            "<body><nav>Home</nav><h1>Tale</h1><h2>One</h2><p>First <em>part</em>.</p><script>x()</script>"
            "<h2>Two</h2><div>Second part.</div></body></html>")
    document = read_book("a.html", html.encode())
    assert (document.title, document.author) == ("Tale", "C. Writer")
    chapters, report = build_chapters(document)
    assert titles(chapters)[-2:] == ["One", "Two"]
    assert chapters[-2].text == "First part."
    assert report["removed"][0]["reason"] == "Navigation menu"


@pytest.mark.parametrize("name,data,message", [
    ("a.exe", b"MZ", "none of those"), ("a.txt", b"  \n", "empty"), ("a.pdf", b"hello", "isn't a PDF"),
    ("a.epub", b"hello", "damaged"), ("a.docx", b"PK\x03\x04junk", "damaged"),
])
def test_bad_files_are_explained(name, data, message):
    with pytest.raises(SonoraError, match=message):
        read_book(name, data)


def test_zip_bombs_are_refused():
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b"0" * 5_000_000)
    with pytest.raises(SonoraError, match="unpacks"):
        read_book("a.docx", output.getvalue(), max_unpacked=1_000_000)
