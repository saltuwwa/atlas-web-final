import os
import re
from datetime import date, datetime, timedelta
from typing import Literal, Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, model_validator
from scraper.matcher import Profile, evaluate
from scraper.schemas import Award

ZONE = ZoneInfo("Asia/Almaty")


def now():
    return datetime.now(ZONE)


def tomorrow():
    return (now()+timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)


class Data(BaseModel, extra="forbid", str_strip_whitespace=True, str_max_length=2000, allow_inf_nan=False):
    pass


Words = Annotated[list[Annotated[str, Field(min_length=1, max_length=100)]], Field(max_length=20)]


class Student(Data):
    goal: str = ""
    university: str = ""
    nationality: str = ""
    residence: str = ""
    field: str = ""
    degree_level: str = ""
    study_year: int | None = Field(None, ge=1, le=15)
    age: int | None = Field(None, ge=1, le=120)
    graduation: date | None = None
    gpa: float | None = Field(None, ge=0, le=100)
    gpa_scale: float | None = Field(None, gt=0, le=100)
    ielts_score: float | None = Field(None, ge=0, le=9)
    toefl_score: float | None = Field(None, ge=0, le=120)
    english_level: str = ""
    research: str = ""
    publications: str = ""
    experience: str = ""
    documents: Words = []
    hours_per_week: int = Field(5, ge=1, le=168)
    interests: Words = []
    preferred_countries: Words = []
    institutions: Words = []
    funding_preference: str = ""
    period: str = ""
    long_term_goal: str = ""

    @model_validator(mode="after")
    def grades(self):
        if self.gpa_scale and self.gpa is not None and self.gpa > self.gpa_scale:
            raise ValueError("GPA exceeds scale")
        return self


class Criteria(Data):
    preferred_countries: Words = []
    institutions: Words = []
    interests: Words = []
    period: str = ""
    funding_preference: str = ""
    kind: str = ""
    strict: list[Literal["country", "institution", "funding", "period", "field", "type"]] = []
    tools: list[Literal["catalogue", "research", "scholarships"]] = ["catalogue"]


class Goal(Data):
    goal: str = Field(min_length=3)


class MissionInput(Goal):
    title: str = Field(min_length=1, max_length=100)
    criteria: Criteria


class Interpretation(Data):
    criteria: Criteria
    profile: Student


def interpret(goal: str) -> Interpretation:
    t = goal.casefold()
    countries = {"Japan": "japan|япони|жапони", "Australia": "australia|австрали",
                 "Switzerland": "switzerland|швейцар", "Germany": "germany|германи",
                 "New Zealand": "new zealand|зеланди", "United States": r"united states|\busa?\b|сша|ақш",
                 "Singapore": "singapore|сингапур", "Canada": "canada|канад", "UK": r"\buk\b|britain"}
    c = Criteria(preferred_countries=[k for k,v in countries.items() if re.search(v,t)],
                 institutions=[s for s in ["Stanford","ETH Zurich","EPFL","Auckland","Sydney","Tokyo",
                                           "CERN","MIT","Oxford","Cambridge","KAIST","Harvard","DAAD"]
                               if re.search(r"\b"+s.lower()+r"\b", t)],
                 interests=[s for s in ["computer vision","machine learning","computer science","engineering",
                                         "biology","medicine","arts","artificial intelligence","AI"]
                            if re.search(r"\b"+s.lower()+r"\b",t)])
    if re.search("research|исследован|зерттеу",t):
        c.kind = "research"
        c.tools = ["research"]
    elif re.search("scholarship|стипенди|шәкіртақы",t):
        c.kind = "scholarship"
    if re.search("full funding|fully funded|полно.{0,3} финанс|толық қаржы",t):
        c.funding_preference = "fully funded"
        if re.search("need|must|only|обязат|только",t):
            c.strict.append("funding")
    if match := re.search(r"(?:(?:summer|spring|winter|fall|лет[оа]|жаз)\s*)?20[2-9]\d",t):
        c.period = match[0]
    p = Student(**c.model_dump(exclude={"strict","kind","tools"}))
    if re.search("citizen of kazakhstan|kazakhstan citizen|граждан(ин|ка) казахстана|қазақстан азаматы", t):
        p.nationality = "Kazakhstan"
    if re.search("computer science student|studying computer science",t):
        p.field = "Computer Science"
    if re.search(r"\b(?:i am|i'm) (?:a |an )?(?:\w+[- ]year )?undergraduate",t):
        p.degree_level = "bachelor"
    if re.search("second.year|2 курс|2-курс", t):
        p.study_year = 2
    if "master" in t:
        p.long_term_goal = "Master's degree"
    return Interpretation(profile=p, criteria=c)


def match(c: Criteria, p: Student, a: Award):
    text = " ".join([a.title, a.description or "", *(a.fields_of_study or [])]).casefold()
    values = {"country":a.country, "institution":a.organization, "field":text,
              "funding":a.funding_type or a.evidence.get("funding"), "type":a.opportunity_type,
              "period":str(a.program_start_date or "")}
    wanted = {"country":c.preferred_countries, "institution":c.institutions, "field":c.interests,
              "funding":[c.funding_preference], "type":[c.kind], "period":[c.period]}
    reasons, gaps = [], []
    for key, terms in wanted.items():
        if not any(terms):
            continue
        value = (values[key] or "").replace("_"," ").casefold()
        def fits(term):
            if key == "period":
                start = a.program_start_date
                return start and str(start.year) in term and (
                    not re.search("summer|лет|жаз",term,re.I) or 6 <= start.month <= 8)
            return bool(re.search(r"(?<!\w)"+re.escape(term.casefold())+r"(?!\w)",value))
        hit = next((term for term in terms if fits(term)), None)
        if hit:
            reasons.append(f"{key.title()}: {hit}")
        elif key in c.strict:
            return None
        else:
            gaps.append(f"Check {key}: {', '.join(terms)}")
    if gaps and (not reasons or (all(r.startswith("Type:") for r in reasons)
                                 and (c.preferred_countries or c.institutions or c.interests))):
        return None
    if p.field and p.field.casefold() in text:
        reasons.append("Field: "+p.field)
    return dict(why=reasons or ["Upcoming catalogue deadline"], preferences=gaps)


def eligibility(p: Student, a: Award):
    result = dict(matched=[], missing=[], unknown=[], excluded=[])
    for rule in evaluate(Profile(**{k:v or None if isinstance(v,str) else v for k,v in
                                    p.model_dump().items() if k != "goal"}), a):
        if rule["preference"]:
            continue
        status = rule["status"]
        if rule["rule"] in ("GPA","IELTS","TOEFL"):
            key = {"not_eligible":"missing","missing_requirement":"missing"}.get(status)
        else:
            key = "excluded" if status == "not_eligible" else None
        result[key or ("matched" if status=="matched" else "unknown")].append(
            rule["explanation"].replace("['","").replace("']","").replace("', '",", "))
    if a.evidence.get("language"):
        result["unknown"].append("Check accepted language alternatives and exemptions.")
    if a.source_name=="tokyo":
        result["unknown"].append("Check university region and remaining enrolment after the programme.")
        if p.graduation and a.program_start_date and p.graduation < a.program_start_date:
            result["excluded"].append("Graduation before the programme starts.")
    result["status"] = ("not_eligible" if result["excluded"] else "missing_qualifications"
                        if result["missing"] else "needs_verification" if result["unknown"]
                        else "meets_known_requirements")
    return result


def tasks(p: Student, deadline: date, documents: list[dict], overrides: dict):
    result = []
    for doc in documents or [dict(label="Review official instructions",id=0,mandatory=False,done=False)]:
        label = doc["label"]
        base = int(os.getenv("SCOUT_PREP_DAYS","7"))
        days = max(1, round(base*5/p.hours_per_week))
        if "recommend" in label.lower():
            days = max(days,14)
        if label.casefold() in {x.casefold() for x in p.documents}:
            days = 1
            label = "Check existing "+label
        start = deadline-timedelta(days=days)
        result.append({**doc,"label":label,"start":overrides.get(str(doc["id"]),start.isoformat()),
                       "slack":(start-now().date()).days,"days":days})
    return result
