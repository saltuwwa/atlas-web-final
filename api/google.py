"""Google sign-in, the student's calendar of deadlines and start dates, and copies of them in Google Calendar."""
import base64, hashlib, hmac, json, os, re, time
from datetime import date, timedelta
from pathlib import Path
from secrets import token_hex, token_urlsafe
from urllib.parse import urlencode
import httpx, jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError
from db.models import User, GoogleToken, CalendarEvent, database
from api.services import current, hasher, token, check, secret
from scout.context import build
from scout.domain import now
from scout.engine import roadmap

router=APIRouter(prefix="/api")
DB=Depends(database)
AUTH="https://accounts.google.com/o/oauth2/v2/auth"
TOKEN="https://oauth2.googleapis.com/token"
REVOKE="https://oauth2.googleapis.com/revoke"
EVENTS="https://www.googleapis.com/calendar/v3/calendars/primary/events"
CALENDAR="https://www.googleapis.com/auth/calendar.events"
COOKIE="google_nonce"
PATH="/api/auth/google"
transport=None  # tests replace this with httpx.MockTransport

class Lost(Exception):
    """Google no longer accepts the stored refresh token."""

class Keys(BaseModel,extra="forbid"):
    keys:list[str]=Field(min_length=1,max_length=25)

def credentials():
    pair=os.environ.get("GOOGLE_CLIENT_ID"),os.environ.get("GOOGLE_CLIENT_SECRET")
    if all(pair):
        return pair
    path=os.environ.get("GOOGLE_CREDENTIALS_FILE") or Path(__file__).resolve().parent.parent/"credentials.json"
    try:
        web=json.loads(Path(path).read_text(encoding="utf-8"))["web"]
        return web["client_id"],web["client_secret"]
    except (OSError,ValueError,KeyError,TypeError):
        return None

def google():
    pair=credentials()
    if not pair:
        raise HTTPException(404,"Google is not set up on this server")
    return pair

def student(user=Depends(current)):
    check(user,"student")
    return user

ON=Depends(google)
ME=Depends(student)

def http():
    return httpx.Client(transport=transport,timeout=10)

def vault():
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"atlas-google-token:"+secret.encode()).digest()))

def origin(request):
    fixed=os.environ.get("PUBLIC_URL","").rstrip("/")
    if fixed:
        return fixed
    scheme=request.headers.get("x-forwarded-proto",request.url.scheme).split(",")[0].strip()
    host=request.headers.get("x-forwarded-host",request.url.netloc).split(",")[0].strip()
    return ("https" if scheme=="https" else "http")+"://"+host

def mark(nonce):
    return hashlib.sha256(nonce.encode()).hexdigest()

def consent(request,response,purpose,scope,uid=None,**extra):
    """Google consent URL. The state is signed and tied to this browser by a cookie only it holds."""
    base,nonce=origin(request),token_urlsafe(24)
    state=jwt.encode(dict(aud="atlas-google",purpose=purpose,uid=uid,nonce=mark(nonce),exp=int(time.time())+600),secret,algorithm="HS256")
    response.set_cookie(COOKIE,nonce,max_age=600,path=PATH,httponly=True,samesite="lax",secure=base.startswith("https"))
    return AUTH+"?"+urlencode(dict(client_id=credentials()[0],redirect_uri=base+PATH+"/callback",response_type="code",scope=scope,state=state,**extra))

def back(fragment):
    response=RedirectResponse("/#"+fragment,303,headers={"Cache-Control":"no-store"})
    response.delete_cookie(COOKIE,path=PATH)
    return response

def member(db,person):
    """The Atlas student behind a Google account, created on first sign-in. Identity is Google's sub, never the email."""
    sub,email=str(person["sub"]),person["email"].lower()
    full=" ".join(str(person.get("name") or "").split())[:100] or None
    stem=re.sub(r"[^a-z0-9_.-]","",email.split("@")[0])[:30]
    if len(stem)<3:
        stem="student"
    for _ in range(5):
        user=db.scalar(select(User).filter_by(google_sub=sub))
        if user:
            if (user.email,user.name)!=(email,full or user.name):
                user.email,user.name=email,full or user.name
                db.commit()
            return user
        name,n=stem,1
        while db.scalar(select(User.id).filter_by(username=name)):
            n+=1
            name=stem+str(n)
        # No password exists for this account: the digest is of a secret nobody keeps, so /api/login always refuses.
        db.add(User(username=name,digest=hasher.hash(token_hex(32)),email=email,google_sub=sub,name=full))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()

@router.get("/config")
def config():
    return {"google":bool(credentials())}

@router.get("/auth/google/login")
def login(request:Request,_=ON):
    response=RedirectResponse("/",303)
    response.headers["location"]=consent(request,response,"login","openid email profile",prompt="select_account")
    return response

@router.post("/google/connect")
def connect(request:Request,response:Response,user=ME,db=DB,_=ON):
    row=db.get(GoogleToken,user.id)
    extra=dict(access_type="offline",prompt="consent",include_granted_scopes="true")
    hint=row.email if row else user.email
    if hint:
        extra["login_hint"]=hint
    return {"url":consent(request,response,"calendar","openid email "+CALENDAR,user.id,**extra)}

@router.get("/auth/google/callback")
def callback(request:Request,code:str="",state:str="",error:str="",db=DB,pair=ON):
    try:
        claim=jwt.decode(state,secret,algorithms=["HS256"],audience="atlas-google",options={"require":["exp","aud"]})
    except jwt.InvalidTokenError:
        return back("google_error=state")
    purpose=claim.get("purpose")
    if purpose not in ("login","calendar") or not hmac.compare_digest(mark(request.cookies.get(COOKIE,"")),str(claim.get("nonce"))):
        return back("google_error=state")
    fail=lambda reason:back("google_error="+reason+("&flow=calendar" if purpose=="calendar" else ""))
    if error or not code:
        return fail("denied")
    cid,key=pair
    try:
        with http() as web:
            r=web.post(TOKEN,data=dict(code=code,client_id=cid,client_secret=key,grant_type="authorization_code",
                redirect_uri=origin(request)+PATH+"/callback"))
        r.raise_for_status()
        grant=r.json()
        # Straight from Google over TLS, so OpenID Connect does not require checking the signature.
        person=jwt.decode(grant["id_token"],options={"verify_signature":False})
        fresh=float(person["exp"])>time.time()
    except (httpx.HTTPError,jwt.InvalidTokenError,ValueError,KeyError,TypeError):
        return fail("google")
    if not fresh or person.get("aud")!=cid or not person.get("sub") or person.get("iss") not in ("https://accounts.google.com","accounts.google.com"):
        return fail("google")
    if purpose=="login":
        if not person.get("email") or person.get("email_verified") not in (True,"true"):
            return fail("unverified")
        user=member(db,person)
        return back("token="+token(user)["token"]) if user else fail("google")
    user=db.get(User,claim["uid"]) if isinstance(claim.get("uid"),int) else None
    if not user or user.role!="student":
        return fail("state")
    if CALENDAR not in str(grant.get("scope","")).split():
        return fail("scope")
    if not grant.get("refresh_token"):
        return fail("google")
    email=str(person.get("email") or "your Google account").lower()
    row=db.get(GoogleToken,user.id)
    if not row:
        row=GoogleToken(student=user.id)
        db.add(row)
    elif row.email!=email:
        # Another Google account: what was added lives in the old calendar, so nothing counts as added here.
        db.execute(delete(CalendarEvent).where(CalendarEvent.student==user.id))
    row.email,row.scopes,row.created=email,grant["scope"],now()
    row.refresh_token=vault().encrypt(grant["refresh_token"].encode()).decode()
    db.commit()
    return back("calendar=connected")

def rank(kind,days):
    soon,later=(7,30) if kind=="deadline" else (3,14)
    return "high" if days<=soon else "medium" if days<=later else "low"

def events(db,uid):
    """Deadlines of every saved scholarship and the start date of every unfinished document, most pressing first."""
    context=build(db,uid,"plan")
    today=now().date()
    result=[]
    for app,o in context["saved"]:
        url=((o.discovery or {}).get("source") or {}).get("source_url")
        result.append(dict(key=f"d-{app.id}",kind="deadline",title="Deadline: "+o.title,date=o.deadline,
            scholarship=o.title,label=None,application=app.id,opportunity=o.id,url=url))
    for t in roadmap(db,uid,context):
        if t["done"] or date.fromisoformat(t["deadline"])<today:
            continue
        result.append(dict(key=f"t-{t['application']}-{t['id']}",kind="task",title=f"Start: {t['label']} — {t['title']}",
            date=date.fromisoformat(t["start"]),scholarship=t["title"],label=t["label"],application=t["application"],
            opportunity=t["opportunity"],url=t["url"]))
    for e in result:
        e["days"]=(e["date"]-today).days
        e["past"]=e["kind"]=="deadline" and e["days"]<0
        e["priority"]="low" if e["past"] else rank(e["kind"],e["days"])
    order=dict(high=0,medium=1,low=2)
    result.sort(key=lambda e:(e["past"],order[e["priority"]],e["date"],e["title"]))
    return result,context["student"]

def reminders(e,person):
    if e["kind"]!="deadline":
        return {"useDefault":True}
    # An all-day event counts back from midnight: N days before at 09:00 is N*1440-540 minutes. Google allows at most 40320.
    minutes=sorted({n*1440-540 for n in person.reminders if n*1440-540<=40320})
    return {"useDefault":False,"overrides":[{"method":"popup","minutes":m} for m in minutes]}

def fingerprint(e,person):
    return hashlib.sha256(json.dumps([e["date"].isoformat(),e["title"],e["url"],reminders(e,person)]).encode()).hexdigest()

def body(e,person,home):
    lines=["Official page: "+e["url"]] if e["url"] else []
    lines.append("Dates can change. Atlas updates this event when you open your plan: "+home)
    return dict(summary=e["title"],description="\n".join(lines),start={"date":e["date"].isoformat()},
        end={"date":(e["date"]+timedelta(days=1)).isoformat()},transparency="transparent",status="confirmed",
        reminders=reminders(e,person))

def event_id(uid,key):
    return "atlas"+hashlib.sha256(f"{uid}:{key}".encode()).hexdigest()[:40]

def write(web,headers,eid,data,known):
    """Create or overwrite one event. Google keeps a deleted event's ID as cancelled, so a 409 on insert becomes an update."""
    if not known:
        r=web.post(EVENTS,headers=headers,json=dict(data,id=eid))
        if r.status_code!=409:
            return r.raise_for_status()
    r=web.put(EVENTS+"/"+eid,headers=headers,json=data)
    if known and r.status_code in (404,410):
        r=web.post(EVENTS,headers=headers,json=dict(data,id=eid))
    r.raise_for_status()

def erase(web,headers,eid):
    r=web.delete(EVENTS+"/"+eid,headers=headers)
    if r.status_code not in (404,410):
        r.raise_for_status()

def linked(db,uid):
    row=db.get(GoogleToken,uid)
    if not row or not row.refresh_token:
        raise HTTPException(409,"Connect Google Calendar first")
    return row

def reach(db,row,work):
    """Run work(web,headers) with a fresh access token. Access tokens are never stored."""
    cid,key=credentials()
    try:
        with http() as web:
            try:
                refresh=vault().decrypt(row.refresh_token.encode()).decode()
            except InvalidToken:
                raise Lost
            r=web.post(TOKEN,data=dict(grant_type="refresh_token",refresh_token=refresh,client_id=cid,client_secret=key))
            if r.status_code in (400,401) and "invalid_grant" in r.text:
                raise Lost
            r.raise_for_status()
            return work(web,{"Authorization":"Bearer "+r.json()["access_token"]})
    except Lost:
        row.refresh_token=None
        db.commit()
        raise HTTPException(409,"Google Calendar disconnected. Reconnect to continue.")
    except (httpx.HTTPError,ValueError,KeyError):
        db.rollback()
        raise HTTPException(502,"Google Calendar did not respond. Try again.")

def recorded(db,uid):
    return db.scalars(select(CalendarEvent).filter_by(student=uid).order_by(CalendarEvent.key)).all()

@router.get("/calendar")
def calendar(user=ME,db=DB):
    listing,person=events(db,user.id)
    row=db.get(GoogleToken,user.id)
    rows={r.key:r for r in recorded(db,user.id)}
    pending=0
    for e in listing:
        rec=rows.pop(e["key"],None)
        e["google"]="none" if not rec else "added" if rec.digest==fingerprint(e,person) else "stale"
        pending+=e["google"]=="stale"
    return dict(google=dict(enabled=bool(credentials()),connected=bool(row and row.refresh_token),
        email=row.email if row else None,reconnect=bool(row and not row.refresh_token),pending=pending+len(rows)),events=listing)

@router.post("/calendar/google")
def add(data:Keys,request:Request,user=ME,db=DB,_=ON):
    row=linked(db,user.id)
    listing,person=events(db,user.id)
    wanted={e["key"]:e for e in listing if not e["past"]}
    keys=list(dict.fromkeys(data.keys))
    if any(k not in wanted for k in keys):
        raise HTTPException(404,"Event unavailable")
    rows={r.key:r for r in recorded(db,user.id)}
    uid,home=user.id,origin(request)+"/"
    def work(web,headers):
        added,failed=[],[]
        for key in keys:
            e,rec,eid=wanted[key],rows.get(key),event_id(uid,key)
            try:
                write(web,headers,eid,body(e,person,home),bool(rec))
            except httpx.HTTPError:
                failed.append(key)
                continue
            if not rec:
                rec=CalendarEvent(student=uid,key=key,event_id=eid)
                db.add(rec)
            rec.digest,rec.synced=fingerprint(e,person),now()
            try:
                db.commit()
            except IntegrityError:
                db.rollback()  # a parallel request recorded the same event
            added.append(key)
        return dict(added=added,failed=failed)
    return reach(db,row,work)

@router.post("/calendar/google/sync")
def sync(request:Request,user=ME,db=DB,_=ON):
    """Make Google match Atlas for events she added: update changed ones, remove leftovers. Never adds."""
    row=linked(db,user.id)
    listing,person=events(db,user.id)
    live={e["key"]:e for e in listing}
    rows=recorded(db,user.id)
    jobs=[r for r in rows if r.key in live and r.digest!=fingerprint(live[r.key],person)]+[r for r in rows if r.key not in live]
    if not jobs:
        return dict(updated=0,removed=0,more=False)
    home=origin(request)+"/"
    def work(web,headers):
        updated=removed=0
        for rec in jobs[:25]:
            e=live.get(rec.key)
            if e:
                write(web,headers,rec.event_id,body(e,person,home),True)
                rec.digest,rec.synced=fingerprint(e,person),now()
                updated+=1
            else:
                erase(web,headers,rec.event_id)
                db.delete(rec)
                removed+=1
            db.commit()
        return dict(updated=updated,removed=removed,more=len(jobs)>25)
    return reach(db,row,work)

@router.delete("/calendar/google/{key}")
def remove(key:str,user=ME,db=DB,_=ON):
    rec=db.get(CalendarEvent,(user.id,key))
    if not rec:
        raise HTTPException(404,"Event unavailable")
    def work(web,headers):
        erase(web,headers,rec.event_id)
        db.delete(rec)
        db.commit()
    reach(db,linked(db,user.id),work)

@router.delete("/google")
def disconnect(user=ME,db=DB,_=ON):
    """Forget the connection. Events already in her Google Calendar stay there."""
    row=db.get(GoogleToken,user.id)
    if row:
        # Revoking cancels the whole grant for that Google account, so only when no other student relies on it.
        shared=db.scalar(select(GoogleToken.student).where(GoogleToken.email==row.email,GoogleToken.student!=user.id).limit(1))
        if row.refresh_token and not shared:
            try:
                with http() as web:
                    web.post(REVOKE,data={"token":vault().decrypt(row.refresh_token.encode()).decode()})
            except (httpx.HTTPError,InvalidToken):
                pass
        db.delete(row)
    db.execute(delete(CalendarEvent).where(CalendarEvent.student==user.id))
    db.commit()
