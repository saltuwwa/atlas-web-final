from scraper.matcher import Profile, evaluate
from scraper.schemas import Award


def test_eligibility():
    a = Award(title="Test", source_name="test", source_id="1", source_url="https://example.org",
              opportunity_type="scholarship", country="Australia", degree_levels=["master"],
              eligible_nationalities=["Kazakhstan"], ielts_minimum=6.5)
    student = Profile(nationality="Kazakhstan", degree_level="bachelor", english_level="B2",
                      preferred_countries=["Japan"])
    rules = {r["rule"]: r for r in evaluate(student, a)}
    assert rules["degree"]["status"] == "not_eligible"
    assert rules["nationality"]["status"] == "matched"
    assert rules["GPA"]["status"] == "needs_verification"
    assert rules["IELTS"]["status"] == "missing_requirement"
    assert rules["country"]["preference"] and rules["country"]["status"] != "not_eligible"
    assert all(r["explanation"] for r in rules.values())
