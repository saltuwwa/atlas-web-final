"""Find researchers at a university who publish on the student's topic.

Data comes from OpenAlex (open scholarly index). Every person returned has
real recent papers at that institution on the topic; nothing is generated.
Atlas never contacts anyone: the UI only prepares a draft the student sends.
"""

import os
import time
from datetime import date

import httpx

API = "https://api.openalex.org"
SENIOR_H_INDEX = 15  # filters out students and postdocs: we want people who can host
_cache: dict = {}
TTL = 6 * 3600


def short(openalex_id):
    return str(openalex_id).rsplit("/", 1)[-1]


def _get(client, path, **params):
    key = os.getenv("OPENALEX_API_KEY")
    if key:
        params["api_key"] = key
    response = client.get(API + path, params=params)
    response.raise_for_status()
    return response.json()


def institution(client, name):
    found = _get(client, "/institutions", search=name, per_page=1,
                 select="id,display_name,country_code").get("results") or []
    if not found:
        raise LookupError(f"No university called “{name}” in OpenAlex")
    return found[0]


def search(name, topic, limit=6, client=None, years=3):
    # Commas and pipes are OpenAlex filter syntax; keep the topic plain words.
    name, topic = name.strip(), " ".join(topic.replace(",", " ").replace("|", " ").split())
    if len(name) < 2 or len(topic) < 2:
        raise ValueError("Give a university and a research topic")
    key = (name.casefold(), topic.casefold(), limit)
    if key in _cache and time.time() - _cache[key][0] < TTL:
        return _cache[key][1]
    own = client is None
    client = client or httpx.Client(timeout=15, headers={"User-Agent": "Atlas student planner"})
    try:
        inst = institution(client, name)
        iid = short(inst["id"])
        since = date(date.today().year - years, 1, 1).isoformat()
        scope = (f"authorships.institutions.lineage:{iid},"
                 f"title_and_abstract.search:{topic},from_publication_date:{since}")
        groups = _get(client, "/works", filter=scope, group_by="authorships.author.id",
                      per_page=40).get("group_by") or []
        counts = {short(g["key"]): g["count"] for g in groups if g.get("key")}
        if not counts:
            result = dict(institution=inst["display_name"], topic=topic, people=[])
            _cache[key] = (time.time(), result)
            return result
        ids = list(counts)[:40]
        authors = _get(client, "/authors", filter="ids.openalex:" + "|".join(ids), per_page=40,
                       select="id,display_name,orcid,summary_stats,works_count,"
                              "last_known_institutions,topics").get("results") or []
        senior = []
        for a in authors:
            h = (a.get("summary_stats") or {}).get("h_index") or 0
            here = any(short(i.get("id")) == iid or iid in [short(x) for x in i.get("lineage") or []]
                       for i in a.get("last_known_institutions") or [])
            if h >= SENIOR_H_INDEX and here:
                senior.append(a)
        senior.sort(key=lambda a: (-counts.get(short(a["id"]), 0),
                                   -(a.get("summary_stats") or {}).get("h_index", 0)))
        senior = senior[:limit]
        papers = {}
        if senior:
            works = _get(client, "/works", per_page=100, sort="publication_date:desc",
                         filter=scope + ",authorships.author.id:" + "|".join(short(a["id"]) for a in senior),
                         select="id,title,publication_year,doi,authorships").get("results") or []
            for w in works:
                for au in w.get("authorships") or []:
                    aid = short((au.get("author") or {}).get("id", ""))
                    if aid in {short(a["id"]) for a in senior} and len(papers.setdefault(aid, [])) < 3:
                        papers[aid].append(dict(title=w.get("title") or "Untitled", year=w.get("publication_year"),
                                                url=w.get("doi") or w["id"]))
        people = []
        for a in senior:
            aid = short(a["id"])
            stats = a.get("summary_stats") or {}
            people.append(dict(
                id=aid,
                name=a["display_name"],
                orcid=a.get("orcid"),
                profile=f"https://openalex.org/{aid}",
                matched=counts.get(aid, 0),
                h_index=stats.get("h_index"),
                works=a.get("works_count"),
                topics=[t["display_name"] for t in (a.get("topics") or [])[:3]],
                papers=papers.get(aid, []),
            ))
        result = dict(institution=inst["display_name"], topic=topic, people=people,
                      source="OpenAlex", since=since)
        _cache[key] = (time.time(), result)
        return result
    finally:
        if own:
            client.close()
