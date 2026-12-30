"""responses.xml: reading it, and adding to it without touching what the student wrote."""
import re

import pytest

from llmgrader_lab import responses
from llmgrader_lab.rules import RuleError

HEAD = '<responses portal="https://p.example" course="a" unit="U">'
MINE = f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- mine -->
{HEAD}
  <question qtag="A &amp; B"><response_file> a.md </response_file> <!-- my best -->
     <model>complex</model><timeout>300</timeout></question>
\t<question   qtag='Two'/>
  <!-- the end -->
</responses>
<!-- after -->
"""


def course(*qtags, head=HEAD):
    entries = "".join(f"<question qtag=\"{q}\"><response_file>{q.lower()}.md</response_file></question>" for q in qtags)
    return responses.parse(f"{head}{entries}</responses>".encode())


def test_reading():
    r = responses.parse(MINE.encode())
    a, two = r.entries
    assert (r.portal, r.course, r.unit) == ("https://p.example", "a", "U")
    assert (a.qtag, a.kind, a.value, a.model, a.timeout, a.line) == ("A & B", "response_file", "a.md", "complex", 300, 4)
    assert (two.qtag, two.kind, two.value) == ("Two", "", "")


@pytest.mark.parametrize("mine", [MINE.encode(), MINE.replace("\n", "\r\n").encode(), b"\xef\xbb\xbf" + MINE.encode()])
def test_a_missing_question_is_added_and_no_byte_is_changed(mine):
    same, added = responses.updated(mine, course("Two", "A &amp; B"))
    assert (same, added) == (mine, [])
    new, added = responses.updated(mine, course("Two", "Three", "Four"))
    assert [e.qtag for e in added] == ["Three", "Four"]
    assert [e.qtag for e in responses.parse(new).entries] == ["A & B", "Two", "Three", "Four"]
    start = new.index(b'  <question qtag="Three">')
    end = new.index(b"</responses>")
    assert new[:start] + new[end:] == mine and (b"\r\n" in mine) == (b"\r\n" in new[start:end])


def test_a_portal_that_moved():
    moved = HEAD.replace("p.example", "q.example")
    new, _ = responses.updated(MINE.encode(), course("Two", head=moved))
    assert new == MINE.replace(HEAD, moved).encode()


def test_an_empty_file_of_the_students():
    new, _ = responses.updated(HEAD.replace(">", " />").encode(), course("Two"))
    assert [e.qtag for e in responses.parse(new).entries] == ["Two"]


@pytest.mark.parametrize("text, says", [
    (f"{HEAD}\n<question qtag='x'>\n</responses>", "line 3: this is not valid XML"),
    (f"{HEAD}\n<question qtag='x'><link>https://a?b&c=1</link></question></responses>", "write & as &amp;"),
    (f"{HEAD}<question/></responses>", 'needs qtag="..."'),
    (f"{HEAD}\n<question qtag='x'/>\n<question qtag='x'/></responses>", "line 3: the question 'x' is here twice"),
    (f"{HEAD}<question qtag='x'><link/><folder/></question></responses>", "and another answer. Keep one"),
    (f"{HEAD}<question qtag='x'><model/><model/></question></responses>", "twice"),
    (f"{HEAD}<question qtag='x'><modle>a</modle></question></responses>", "<modle> is not known"),
    (f"{HEAD}<question qtag='x'><timeout>soon</timeout></question></responses>", "in seconds, from 1 to 1800, and not 'soon'"),
    (f"{HEAD}<question qtag='x'><timeout>nan</timeout></question></responses>", "in seconds"),
    (f"{HEAD}<api_key>x</api_key></responses>", "Only <question> goes in"),
    ("<responses portal='https://p' course='a'/>", 'needs unit="..."'), ("<unit/>", "starts with <unit>"),
    (f"<!DOCTYPE x [<!ENTITY a 'aaa'>]>{HEAD}</responses>", "<!DOCTYPE> is not allowed"),
    (f"<?xml version='1.0' encoding='latin-1'?>{HEAD}</responses>", "Save it as UTF-8")])
def test_mistakes_name_the_line(text, says):
    with pytest.raises(RuleError, match=re.escape(says)) as e:
        responses.parse(text.encode())
    assert str(e.value).startswith("responses.xml, line ")


def test_utf_16():
    with pytest.raises(RuleError, match="UTF-16"):
        responses.parse(MINE.encode("utf-16"))
