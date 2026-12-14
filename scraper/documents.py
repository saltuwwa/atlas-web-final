"""Only classify explicit, short application instructions."""
import re

from .normalizer import clean
from .schemas import Document

NAMES = {
    r"cv|resume|curriculum vitae": "CV",
    r"motivation letter": "Motivation Letter",
    r"academic transcripts?": "Academic Transcript",
    r"(?:recommendation|reference) letters?|letters? of recommendation": "Recommendation Letter",
    r"passport": "Passport",
    r"english language certificate": "English Language Certificate",
    r"research proposal": "Research Proposal",
    r"portfolio": "Portfolio",
    r"personal statement": "Personal Statement",
    r"supporting documents": "Supporting Documents",
}


def documents(soup):
    found = {}
    for node in soup.select("li, p"):
        text = clean(node)
        if not text or len(text) > 400 or node.find(["li", "p"]):
            continue
        line = text.lower()
        if not re.search(r"\b(required|optional|must submit|must provide|must upload|documents:)", line):
            continue
        for pattern, name in NAMES.items():
            result = re.search(r"\b(?:(one|two|three|\d+) )?(?:" + pattern + r")\b", line)
            if not result:
                continue
            count = result[1]
            quantity = {"one": 1, "two": 2, "three": 3}.get(count)
            if count and count.isdigit():
                quantity = int(count) or None
            required = None
            if re.match(r"^optional(?: documents)?:", line) or re.match(
                    r"\s*(?:\(optional\)|is optional|are optional)", line[result.end():]):
                required = False
            elif "optional" not in line and not re.search(r"\b(if|or|unless|not)\b", line):
                if re.match(r"^(?:required documents:|(?:applicants|you|students) must (?:submit|upload|provide))", line):
                    required = True
                elif re.match(r"\s+(is|are) required\b", line[result.end():]):
                    required = True
            if name in found:
                if found[name].is_required != required:
                    found[name].is_required = None
                continue
            found[name] = Document(document_name=name, quantity=quantity,
                                   is_required=required, original_source_text=text)
    return list(found.values()) or None
