"""Advisory matching only. No ORM, HTTP or admission probability."""
from pydantic import BaseModel

from .schemas import Award


class Profile(BaseModel):
    nationality: str | None = None
    degree_level: str | None = None
    study_year: int | None = None
    field: str | None = None
    age: int | None = None
    gpa: float | None = None
    gpa_scale: float | None = None
    english_level: str | None = None
    ielts_score: float | None = None
    toefl_score: float | None = None
    interests: list[str] | None = None
    preferred_countries: list[str] | None = None
    goal: str | None = None
    funding_preference: str | None = None


def evaluate(student: Profile, award: Award):
    result = []

    def add(rule, status, explanation, preference=False):
        result.append(dict(rule=rule, status=status, explanation=explanation,
                           preference=preference))

    for rule, actual, allowed in [
        ("degree", student.degree_level, award.degree_levels),
        ("field", student.field, award.fields_of_study),
        ("study year", student.study_year, award.eligible_study_years),
        ("nationality", student.nationality, award.eligible_nationalities),
    ]:
        if rule == "nationality" and actual and actual in (award.excluded_nationalities or []):
            add(rule, "not_eligible", f"{actual} is explicitly excluded.")
        elif not allowed or "international" in allowed:
            add(rule, "needs_verification", f"Verify the {rule} conditions with the provider.")
        elif actual is None:
            add(rule, "missing_requirement", f"Provide your {rule} to compare with {allowed}.")
        else:
            add(rule, "matched" if actual in allowed else "not_eligible",
                f"Your {rule} is {actual}. Eligible values are {allowed}.")

    for rule, score, minimum in [
        ("GPA", student.gpa, award.minimum_gpa),
        ("IELTS", student.ielts_score, award.ielts_minimum),
        ("TOEFL", student.toefl_score, award.toefl_minimum),
    ]:
        if minimum is None:
            add(rule, "needs_verification", f"No confirmed {rule} minimum.")
        elif score is None:
            add(rule, "missing_requirement", f"Provide a {rule} score. Minimum is {minimum}.")
        elif rule == "GPA" and (not award.gpa_scale or student.gpa_scale != award.gpa_scale):
            add(rule, "needs_verification", "Verify the grading scales before comparing GPA.")
        else:
            add(rule, "matched" if score >= minimum else "not_eligible",
                f"Your {rule} is {score}. Minimum is {minimum}.")

    for label, bound in [("minimum age", award.minimum_age), ("maximum age", award.maximum_age)]:
        if bound is not None:
            if student.age is None:
                add(label, "missing_requirement", f"Provide age to check {label} of {bound}.")
            else:
                fits = student.age >= bound if label == "minimum age" else student.age <= bound
                add(label, "matched" if fits else "not_eligible", f"Age {student.age}, {label} {bound}.")

    goal = {"summer_research": ["research_program", "research_internship"]}.get(student.goal, [student.goal])
    for label, actual, preferences in [
        ("country", award.country, student.preferred_countries),
        ("funding", award.funding_type, [student.funding_preference]),
        ("goal", award.opportunity_type, goal),
    ]:
        if preferences and preferences[0]:
            fits = actual in preferences
            add(label, "matched" if fits else "needs_verification",
                f"Listed {label} is {actual or 'unknown'}. Preference {preferences} is flexible.", True)
    return result
