import json,time
from collections import Counter
from datetime import timedelta
from urllib.parse import parse_qs,parse_qsl,urlparse
from uuid import uuid4
import httpx,jwt,pytest
from pydantic import HttpUrl
from sqlalchemy.orm import Session
from test_api import account,client,engine,migrate,body  # noqa: F401
import api.google as gcal
from db.models import User,Opportunity,GoogleToken,CalendarEvent
from scraper.repository import persist
from scout.domain import now
from scout.run import bundled
from api.services import secret

CLIENT="atlas-test.apps.googleusercontent.com"

class Google:
    """Google's token and Calendar endpoints, in memory. A deleted event keeps its ID as cancelled, as at Google."""
    def __init__(self):
        self.events,self.revoked,self.lost,self.down=dict(),[],False,False
        self.scope="openid email "+gcal.CALENDAR
        self.person=dict()
    def __call__(self,request):
        path=request.url.path
        if request.url.host=="oauth2.googleapis.com":
            form=dict(parse_qsl(request.content.decode()))
            if path=="/revoke":
                self.revoked.append(form["token"])
                return httpx.Response(200,json={})
            assert form["client_id"]==CLIENT and form["client_secret"]=="hidden"
            if form["grant_type"]=="authorization_code":
                assert form["redirect_uri"]=="http://testserver/api/auth/google/callback"
                return httpx.Response(200,json=dict(access_token="once",refresh_token="refresh-"+uuid4().hex,
                    scope=self.scope,id_token=jwt.encode(self.person,"g"*32,algorithm="HS256")))
            if self.lost or not form["refresh_token"].startswith("refresh-"):
                return httpx.Response(400,json={"error":"invalid_grant"})
            return httpx.Response(200,json={"access_token":"access"})
        assert request.headers["authorization"]=="Bearer access"
        if self.down:
            return httpx.Response(503,json={})
        eid=path.rsplit("/",1)[-1]
        if request.method=="POST":
            data=json.loads(request.content)
            if data["id"] in self.events:
                return httpx.Response(409,json={})
            self.events[data["id"]]=data
            return httpx.Response(200,json=data)
        if eid not in self.events:
            return httpx.Response(404,json={})
        if request.method=="PUT":
            self.events[eid]=dict(json.loads(request.content),id=eid)
            return httpx.Response(200,json={})
        if self.events[eid]["status"]=="cancelled":
            return httpx.Response(410,json={})
        self.events[eid]["status"]="cancelled"
        return httpx.Response(204)
    def shown(self):
        return [e for e in self.events.values() if e["status"]=="confirmed"]

@pytest.fixture
def google(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID",CLIENT)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET","hidden")
    monkeypatch.delenv("PUBLIC_URL",raising=False)
    fake=Google()
    monkeypatch.setattr(gcal,"transport",httpx.MockTransport(fake))
    client.cookies.clear()
    return fake

def person(**changes):
    return dict(dict(iss="https://accounts.google.com",aud=CLIENT,sub=uuid4().hex,email=uuid4().hex[:12]+"@gmail.com",
        email_verified=True,exp=int(time.time())+600),**changes)

def finish(url,**answer):
    state=parse_qs(urlparse(url).query)["state"][0]
    r=client.get("/api/auth/google/callback",params=dict(dict(code="code",state=state),**answer),follow_redirects=False)
    assert r.status_code==303
    return r.headers["location"]

def signin(fake,who,**answer):
    fake.person=who
    r=client.get("/api/auth/google/login",follow_redirects=False)
    assert r.status_code==303 and r.headers["location"].startswith(gcal.AUTH)
    return finish(r.headers["location"],**answer)

def link(fake,h,email="aigerim@gmail.com"):
    fake.person=person(email=email)
    r=client.post("/api/google/connect",headers=h)
    assert r.status_code==200
    query=parse_qs(urlparse(r.json()["url"]).query)
    assert query["access_type"]==["offline"] and query["prompt"]==["consent"] and gcal.CALENDAR in query["scope"][0]
    return finish(r.json()["url"])

def me(h):
    return int(jwt.decode(h["Authorization"].split()[1],secret,algorithms=["HS256"])["sub"])

def view(h):
    r=client.get("/api/calendar",headers=h)
    assert r.status_code==200
    return r.json()

def push(h,keys):
    return client.post("/api/calendar/google",headers=h,json=dict(keys=keys))

@pytest.fixture
def plan(google):
    """A student who saved one verified scholarship due in 20 days."""
    h,_=account()
    with Session(engine) as db,db.begin():
        owner=User(role="coordinator",username=uuid4().hex,digest="test")
        db.add(owner)
        db.flush()
        oid=owner.id
    a=next(a for a in bundled() if a.source_name=="tokyo")
    a.source_name,a.source_id="auckland",uuid4().hex
    a.title=a.organization=a.source_id
    a.source_url=HttpUrl("https://www.auckland.ac.nz/"+a.source_id)
    a.application_deadline=now().date()+timedelta(days=20)
    persist([a],oid,Counter())
    with Session(engine) as db:
        listing=db.query(Opportunity).filter_by(title=a.title).one().id
    assert client.post(f"/api/opportunities/{listing}/save",headers=h).status_code==201
    yield h,listing,google
    with Session(engine) as db,db.begin():
        db.query(Opportunity).filter_by(owner=oid).delete()
        db.delete(db.get(User,oid))

def move(listing,days):
    with Session(engine) as db,db.begin():
        db.get(Opportunity,listing).deadline=now().date()+timedelta(days=days)

def test_google_off(monkeypatch,tmp_path):
    for name in ("GOOGLE_CLIENT_ID","GOOGLE_CLIENT_SECRET"):
        monkeypatch.delenv(name,raising=False)
    monkeypatch.setenv("GOOGLE_CREDENTIALS_FILE",str(tmp_path/"absent.json"))
    h,_=account()
    assert client.get("/api/config").json()=={"google":False}
    assert client.get("/api/auth/google/login",follow_redirects=False).status_code==404
    assert client.get("/api/auth/google/callback",follow_redirects=False).status_code==404
    for method,path in [("POST","/api/google/connect"),("DELETE","/api/google"),("POST","/api/calendar/google/sync"),
                        ("DELETE","/api/calendar/google/d-1")]:
        assert client.request(method,path,headers=h).status_code==404
    assert push(h,["d-1"]).status_code==404
    assert view(h)==dict(google=dict(enabled=False,connected=False,email=None,reconnect=False,pending=0),events=[])
    (tmp_path/"absent.json").write_text(json.dumps({"web":{"client_id":"a","client_secret":"b"}}))
    assert client.get("/api/config").json()=={"google":True}

def test_google_signin(google):
    who=person(email="Aigerim.S+uni@gmail.com",name="Aigerim  Seitkali")
    where=signin(google,who)
    assert where.startswith("/#token=")
    h={"Authorization":"Bearer "+where.split("=",1)[1]}
    mine=client.get("/api/planner",headers=h).json()
    assert mine["role"]=="student" and mine["username"].startswith("aigerim.suni") and mine["name"]=="Aigerim Seitkali"
    # The same Google account is the same student, even after its email changes.
    again=signin(google,dict(who,email="renamed@gmail.com"))
    assert me({"Authorization":"Bearer "+again.split("=",1)[1]})==me(h)
    # Another Google account with the same first part gets its own name.
    other=signin(google,person(email=who["email"]))
    name=client.get("/api/planner",headers={"Authorization":"Bearer "+other.split("=",1)[1]}).json()["username"]
    assert name!=mine["username"] and name.startswith("aigerim.suni")
    with Session(engine) as db:
        assert db.get(User,me(h)).email=="renamed@gmail.com"
    # Google sends the current name at each sign-in; a sign-in without one keeps the stored name.
    signin(google,dict(who,name="Aigerim Seitkali-Nurlan"))
    assert client.get("/api/planner",headers=h).json()["name"]=="Aigerim Seitkali-Nurlan"
    signin(google,{k:v for k,v in who.items() if k!="name"})
    assert client.get("/api/planner",headers=h).json()["name"]=="Aigerim Seitkali-Nurlan"
    assert client.get("/api/planner",headers=account()[0]).json()["name"] is None
    for password in ("testing123","x"*64):
        assert client.post("/api/login",json=dict(username=mine["username"],password=password)).status_code==401

def test_google_signin_refused(google):
    h,_=account()
    assert signin(google,person(email_verified=False))=="/#google_error=unverified"
    assert signin(google,person(aud="someone-else"))=="/#google_error=google"
    assert signin(google,person(iss="https://evil.example"))=="/#google_error=google"
    assert signin(google,person(exp=int(time.time())-5))=="/#google_error=google"
    assert signin(google,person(),error="access_denied")=="/#google_error=denied"
    url=client.get("/api/auth/google/login",follow_redirects=False).headers["location"]
    state=parse_qs(urlparse(url).query)["state"][0]
    late=jwt.encode(dict(jwt.decode(state,secret,algorithms=["HS256"],audience="atlas-google"),exp=1),secret,algorithm="HS256")
    forged=jwt.encode(dict(aud="atlas-google",purpose="login",nonce="",exp=int(time.time())+60),"k"*32,algorithm="HS256")
    for bad in (state[:-2]+"xx",late,forged,h["Authorization"].split()[1],""):
        r=client.get("/api/auth/google/callback",params=dict(code="code",state=bad),follow_redirects=False)
        assert r.headers["location"]=="/#google_error=state"
    # A state started in one browser is useless in another: the cookie is missing there.
    url=client.get("/api/auth/google/login",follow_redirects=False).headers["location"]
    client.cookies.clear()
    assert finish(url)=="/#google_error=state"
    google.person=person()
    url=client.post("/api/google/connect",headers=h).json()["url"]
    client.cookies.clear()
    assert finish(url)=="/#google_error=state"
    assert not view(h)["google"]["connected"]

def test_rank():
    assert [gcal.rank("deadline",d) for d in (0,7,8,30,31)]==["high","high","medium","medium","low"]
    assert [gcal.rank("task",d) for d in (-4,3,4,14,15)]==["high","high","medium","medium","low"]

def test_calendar_events(plan):
    h,listing,_=plan
    data=view(h)["events"]
    tasks=client.get("/api/roadmap",headers=h).json()
    deadline=next(e for e in data if e["kind"]=="deadline")
    app=deadline["application"]
    assert deadline["key"]==f"d-{app}" and deadline["days"]==20 and deadline["priority"]=="medium" and deadline["google"]=="none"
    assert deadline["title"].startswith("Deadline: ") and deadline["url"].startswith("https://www.auckland.ac.nz/")
    starts={e["key"]:e for e in data if e["kind"]=="task"}
    assert tasks and {k:e["date"] for k,e in starts.items()}=={f"t-{app}-{t['id']}":t["start"] for t in tasks}
    assert all(e["title"]==f"Start: {e['label']} — {e['scholarship']}" for e in starts.values())
    order=dict(high=0,medium=1,low=2)
    assert data==sorted(data,key=lambda e:(order[e["priority"]],e["date"],e["title"]))
    # Her own start date decides the priority; a ticked document leaves the calendar.
    first,second=tasks[0],tasks[1]
    soon=(now().date()+timedelta(days=2)).isoformat()
    assert client.patch(f"/api/roadmap/{app}/{first['id']}",headers=h,json=dict(start=soon)).status_code==200
    assert client.put(f"/api/applications/{app}/{second['id']}",headers=h,json=dict(done=True)).status_code==200
    data=view(h)["events"]
    assert data[0]["key"]==f"t-{app}-{first['id']}" and data[0]["priority"]=="high" and data[0]["days"]==2
    assert f"t-{app}-{second['id']}" not in {e["key"] for e in data}
    # A coordinator's own scholarship has no verified documents: its deadline alone appears.
    c,_=account("coordinator")
    manual=client.post("/api/opportunities",headers=c,json=body).json()
    assert client.post(f"/api/opportunities/{manual}/save",headers=h).status_code==201
    extra=[e for e in view(h)["events"] if e["opportunity"]==manual]
    assert [(e["kind"],e["priority"],e["url"]) for e in extra]==[("deadline","low",None)]
    assert client.delete(f"/api/opportunities/{manual}",headers=c).status_code==200
    # Once the deadline has passed only the deadline is left, marked as past.
    move(listing,-1)
    assert [(e["kind"],e["past"],e["priority"]) for e in view(h)["events"]]==[("deadline",True,"low")]
    assert client.get("/api/calendar").status_code==401
    assert client.get("/api/calendar",headers=c).status_code==403
    assert view(account()[0])["events"]==[]

def test_google_add_and_remove(plan):
    h,listing,google=plan
    uid,keys=me(h),[e["key"] for e in view(h)["events"]]
    deadline=next(k for k in keys if k.startswith("d-"))
    assert push(h,[deadline]).status_code==409
    assert link(google,h)=="/#calendar=connected"
    with Session(engine) as db:
        stored=db.get(GoogleToken,uid).refresh_token
        assert "refresh-" not in stored and gcal.vault().decrypt(stored.encode()).decode().startswith("refresh-")
    state=view(h)
    assert state["google"]==dict(enabled=True,connected=True,email="aigerim@gmail.com",reconnect=False,pending=0)
    assert "refresh" not in json.dumps(state)
    assert push(h,[deadline]).json()==dict(added=[deadline],failed=[])
    eid=gcal.event_id(uid,deadline)
    day=now().date()+timedelta(days=20)
    event=google.events[eid]
    assert event["start"]=={"date":day.isoformat()} and event["end"]=={"date":(day+timedelta(days=1)).isoformat()}
    assert event["transparency"]=="transparent" and event["summary"].startswith("Deadline: ")
    assert "https://www.auckland.ac.nz/" in event["description"] and "http://testserver/" in event["description"]
    # 1, 3, 7 and 14 days before at 09:00; the 30-day reminder is beyond what Google accepts.
    assert [r["minutes"] for r in event["reminders"]["overrides"]]==[900,3780,9540,19620]
    assert len(eid)==45 and set(eid)<=set("0123456789abcdefghijklmnopqrstuv")
    # Adding twice changes nothing.
    assert push(h,[deadline,deadline]).json()["added"]==[deadline] and len(google.events)==1
    assert next(e for e in view(h)["events"] if e["key"]==deadline)["google"]=="added"
    # Removing, then adding again: Google answers 409 for the cancelled event and it is brought back.
    assert client.delete("/api/calendar/google/"+deadline,headers=h).status_code==200
    assert google.shown()==[] and client.delete("/api/calendar/google/"+deadline,headers=h).status_code==404
    assert push(h,[deadline]).status_code==200 and [e["id"] for e in google.shown()]==[eid]
    # Removing something already deleted in Google itself still succeeds.
    google.events[eid]["status"]="cancelled"
    assert client.delete("/api/calendar/google/"+deadline,headers=h).status_code==200
    # A task uses the calendar's default reminders.
    task=next(k for k in keys if k.startswith("t-"))
    assert push(h,[task]).status_code==200 and google.events[gcal.event_id(uid,task)]["reminders"]=={"useDefault":True}
    # Another student's keys do not exist for you; neither do made-up ones, and a batch is at most 25.
    stranger,_=account()
    assert link(google,stranger,"other@gmail.com")=="/#calendar=connected"
    assert push(stranger,[deadline]).status_code==404
    assert client.delete("/api/calendar/google/"+task,headers=stranger).status_code==404
    assert push(h,["d-0"]).status_code==404 and push(h,[]).status_code==422
    assert push(h,[f"d-{n}" for n in range(26)]).status_code==422
    assert client.post("/api/calendar/google",headers=h,json=dict(keys=[deadline],extra=1)).status_code==422
    # When Google is unreachable nothing is recorded as added.
    google.down=True
    assert push(h,[deadline]).json()==dict(added=[],failed=[deadline])
    assert next(e for e in view(h)["events"] if e["key"]==deadline)["google"]=="none"
    # A passed deadline cannot be added.
    move(listing,-1)
    assert push(h,[deadline]).status_code==404

def test_google_sync(plan):
    h,listing,google=plan
    uid=me(h)
    link(google,h)
    assert client.post("/api/calendar/google/sync",headers=h).json()==dict(updated=0,removed=0,more=False)
    events=view(h)["events"]
    deadline=next(e for e in events if e["kind"]=="deadline")
    tasks=[e for e in events if e["kind"]=="task"]
    left=tasks[-1]["key"]
    added=[e["key"] for e in events if e["key"]!=left]
    assert push(h,added).json()["failed"]==[]
    # The deadline moves: everything she added is stale until the sync, which never adds the one she left out.
    move(listing,40)
    state=view(h)
    assert state["google"]["pending"]==len(added)
    assert {e["key"]:e["google"] for e in state["events"]}=={**{k:"stale" for k in added},left:"none"}
    assert client.post("/api/calendar/google/sync",headers=h).json()==dict(updated=len(added),removed=0,more=False)
    assert google.events[gcal.event_id(uid,deadline["key"])]["start"]["date"]==(now().date()+timedelta(days=40)).isoformat()
    assert len(google.shown())==len(added) and view(h)["google"]["pending"]==0
    # A ticked document disappears from Google.
    done=tasks[0]
    item=done["key"].split("-")[2]
    assert client.put(f"/api/applications/{deadline['application']}/{item}",headers=h,json=dict(done=True)).status_code==200
    assert view(h)["google"]["pending"]==1
    assert client.post("/api/calendar/google/sync",headers=h).json()==dict(updated=0,removed=1,more=False)
    assert google.events[gcal.event_id(uid,done["key"])]["status"]=="cancelled"
    # A scholarship removed from the plan takes its remaining events with it.
    assert client.delete(f"/api/applications/{deadline['application']}",headers=h).status_code==200
    assert client.post("/api/calendar/google/sync",headers=h).json()==dict(updated=0,removed=len(added)-1,more=False)
    assert google.shown()==[]
    with Session(engine) as db:
        assert not db.query(CalendarEvent).filter_by(student=uid).count()

def test_google_reconnect(plan):
    h,listing,google=plan
    uid=me(h)
    link(google,h)
    keys=[e["key"] for e in view(h)["events"]]
    assert push(h,keys).status_code==200
    # Google refuses the stored token (revoked, or seven days passed in Testing mode).
    google.lost=True
    move(listing,25)
    assert client.post("/api/calendar/google/sync",headers=h).status_code==409
    state=view(h)
    assert state["google"]==dict(enabled=True,connected=False,email="aigerim@gmail.com",reconnect=True,pending=len(keys))
    assert {e["google"] for e in state["events"]}=={"stale"}
    with Session(engine) as db:
        assert db.get(GoogleToken,uid).refresh_token is None
        assert db.query(CalendarEvent).filter_by(student=uid).count()==len(keys)
    assert push(h,keys[:1]).status_code==409
    google.lost=False
    assert link(google,h)=="/#calendar=connected"
    assert client.post("/api/calendar/google/sync",headers=h).json()["updated"]==len(keys)
    # Connecting a different Google account starts clean: nothing is in that calendar yet.
    assert link(google,h,"second@gmail.com")=="/#calendar=connected"
    state=view(h)
    assert state["google"]["email"]=="second@gmail.com" and {e["google"] for e in state["events"]}=={"none"}

def test_google_disconnect(plan):
    h,_,google=plan
    uid,shared=me(h),uuid4().hex+"@gmail.com"
    link(google,h,shared)
    keys=[e["key"] for e in view(h)["events"]]
    assert push(h,keys).status_code==200
    twin,_=account()
    link(google,twin,shared)
    # Two students share this Google account, so leaving does not revoke the other's access.
    assert client.delete("/api/google",headers=h).status_code==200
    assert google.revoked==[] and len(google.shown())==len(keys)
    state=view(h)
    assert not state["google"]["connected"] and not state["google"]["reconnect"]
    assert {e["google"] for e in state["events"]}=={"none"}
    with Session(engine) as db:
        assert db.get(GoogleToken,uid) is None and not db.query(CalendarEvent).filter_by(student=uid).count()
    assert client.delete("/api/google",headers=twin).status_code==200
    assert len(google.revoked)==1 and google.revoked[0].startswith("refresh-")
    assert client.delete("/api/google",headers=twin).status_code==200

def test_google_calendar_refused(plan):
    h,_,google=plan
    # She left the calendar box unticked on Google's screen.
    google.scope="openid email"
    assert link(google,h)=="/#google_error=scope&flow=calendar"
    google.scope="openid email "+gcal.CALENDAR
    google.person=person()
    url=client.post("/api/google/connect",headers=h).json()["url"]
    assert finish(url,error="access_denied")=="/#google_error=denied&flow=calendar"
    assert not view(h)["google"]["connected"]
    c,_=account("coordinator")
    assert client.post("/api/google/connect",headers=c).status_code==403
