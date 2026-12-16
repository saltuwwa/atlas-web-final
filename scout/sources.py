"""Fixed public pages supplement the two catalogue crawlers. Fail closed on layout drift."""

import re
from datetime import datetime
from urllib.parse import urlsplit

from scraper.schemas import Award, Document

PAGES = {
    "kyoto": (
        "https://www.kugd.k.kyoto-u.ac.jp/en/amgenscholars/",
        "Kyoto University Amgen Scholars Program",
        "Kyoto University",
        "Japan",
    ),
    "hungary": (
        "https://stipendiumhungaricum.hu/apply/",
        "Stipendium Hungaricum Scholarship",
        "Tempus Public Foundation",
        "Hungary",
    ),
    "tokyo": (
        "https://www.u-tokyo.ac.jp/en/prospective-students/amgen_program.html",
        "UTokyo Amgen Scholars Program",
        "The University of Tokyo",
        "Japan",
    ),
    "eth": (
        "https://ethz.ch/en/studies/non-degree-courses/summer-offers/summer-projects/amgen-scholars/apply.html",
        "Amgen Scholars Program at ETH Zurich",
        "ETH Zurich",
        "Switzerland",
    ),
    "epfl": ("https://summer.epfl.ch/apply.html", "Summer@EPFL", "EPFL", "Switzerland"),
    "ethcs": (
        "https://inf.ethz.ch/studies/summer-research-fellowship/how-to-apply.html",
        "Student Summer Research Fellowship",
        "ETH Zurich",
        "Switzerland",
    ),
    "rise": (
        "https://www.daad.de/rise/en/rise-germany/find-an-internship/what-applicants-need-to-know/",
        "RISE Germany",
        "DAAD",
        "Germany",
    ),
}


def approved(a: Award) -> bool:
    if a.source_name in PAGES:
        return str(a.source_url) == PAGES[a.source_name][0]
    domains = {"sydney": "www.sydney.edu.au", "auckland": "www.auckland.ac.nz"}
    url = urlsplit(str(a.source_url))
    return url.scheme == "https" and url.netloc == domains.get(a.source_name)


def extract(name: str, text: str) -> Award:
    url, title, institution, country = PAGES[name]
    text = " ".join(text.split())
    facts, docs, fields = {}, [], {}

    def quote(key, pattern):
        found = re.search(pattern, text, re.I)
        if not found:
            raise ValueError("Source layout changed: " + key)
        facts[key] = found[0]
        return found

    def document(label, pattern):
        evidence = quote(label, pattern)[0]
        docs.append(
            Document(
                document_name=label, is_required=True, original_source_text=evidence
            )
        )

    fmt = "%d %B %Y"
    if name == "kyoto":
        quote("program", title)
        deadline = quote(
            "closing", r"Application Deadline: (\w+ \d+, \d{4}) at.{0,22}"
        )[1]
        fmt = "%B %d, %Y"
        start = quote("period", r"Program Period: (\w+ \d+, \d{4}).{0,19}")
        fields["program_start_date"] = datetime.strptime(start[1], fmt).date()
        quote(
            "eligibility", r"The applicants must be undergraduate students who:.{0,310}"
        )
        fields["degree_levels"] = ["bachelor"]
        quote("funding", r"Scholarship [\d,]+ yen will be provided to Amgen Scholars.")
        document(
            "Recommendation letters",
            r".{0,25}persons nominated to submit their letters of recommendation.{0,63}",
        )
    elif name == "hungary":
        quote("program", title)
        deadline = quote(
            "closing",
            r"Application timeline (\d{4}-\d+-\d+) Submitting application.{0,35}",
        )[1]
        fmt = "%Y-%m-%d"
    elif name == "tokyo":
        quote("program", title)
        dates = quote(
            "closing",
            r"Online Application Period ([A-Z]+ \d+, \d{4}) - ([A-Z]+ \d+, \d{4}).{0,42}",
        )
        fields["application_open_date"] = datetime.strptime(
            dates[1], "%B %d, %Y"
        ).date()
        deadline, fmt = dates[2], "%B %d, %Y"
        start = quote(
            "period", r"Program Period ([A-Za-z]+ \d+) - [A-Za-z]+ \d+, (\d{4})"
        )
        fields["program_start_date"] = datetime.strptime(
            start[1] + ", " + start[2], fmt
        ).date()
        quote("eligibility", r"applicants must be undergraduate students who:.{0,380}")
        fields["degree_levels"] = ["bachelor"]
        quote("funding", r"A stipend of JPY [\d,]+.{0,84}")
        quote("language", r"a minimum TOEFL iBT score.{0,190}")
        quote("conditional", r"Proof of English Proficiency If English.{0,155}")
        document("Academic transcript", r"1 Academic Transcript Submit.{0,110}")
        document(
            "Certificate of enrollment", r"2 Certificate of Enrollment Submit.{0,115}"
        )
        document("CV", r"4 CV Provide.{0,95}")
        document(
            "Two recommendation letters", r"5 Recommendation Letters Submitted.{0,115}"
        )
    elif name == "epfl":
        quote("program", title)
        dates = quote(
            "closing", r"next deadline is \w+ (\d+)(?:st|nd|rd|th) (\w+ \d{4}).{0,60}"
        )
        deadline = dates[1] + " " + dates[2]
        if "Applications are now CLOSED" in text:
            fields["availability"] = "closed"
        for label in ("CV", "University transcripts", "Letter of motivation"):
            document(
                label,
                r"You will need to upload a CV.{0,100}letter of motivation.{0,55}",
            )
    elif name == "eth":
        quote("program", r"Amgen Scholars Program Apply at ETH Zurich")
        dates = quote(
            "closing",
            r"Application Open: (\d+ \w+ \d{4}) Deadline: (\d+ \w+ \d{4}).{0,20}",
        )
        fields["application_open_date"] = datetime.strptime(dates[1], fmt).date()
        deadline = dates[2]
    elif name == "ethcs":
        deadline = quote(
            "closing", r"Application period: .{0,25}?(\d+ \w+ \d{4}) at.{0,38}"
        )[1]
        quote("funding", r"Fellows will receive a stipend.{0,78}")
        document("CV", r"Your CV in English.{0,55}")
        if "CLOSED" in facts["closing"]:
            fields["availability"] = "closed"
    else:
        deadline = quote("closing", r"Deadline : .{0,20}?(\w+ \d+, \d{4}),.{0,35}")[1]
        fmt = "%B %d, %Y"
        quote("eligibility", r"currently be enrolled in a bachelor.{0,320}")
        fields["degree_levels"] = ["bachelor"]
        document(
            "Motivation letter",
            r"You are required to write one motivation letter.{0,85}",
        )
    return Award(
        source_name=name,
        source_id=name,
        source_url=url,
        title=title,
        opportunity_type="scholarship" if name == "hungary" else "research_internship",
        country=country,
        organization=institution,
        university=institution if name not in ("rise", "hungary") else None,
        evidence=facts,
        application_deadline=datetime.strptime(deadline, fmt).date(),
        description=facts.get("eligibility", facts["closing"]),
        documents=docs or None,
        **fields,
    )
