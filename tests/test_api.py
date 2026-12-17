import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from fastapi import HTTPException
from fastapi.testclient import TestClient
from alembic.config import Config
from alembic import command

url=os.environ["TEST_DATABASE_URL"]
if make_url(url).get_backend_name()!="postgresql" or make_url(url).database!="folio_test":
    raise RuntimeError("Use a dedicated PostgreSQL folio_test database")
os.environ["DATABASE_URL"]=url
from main import app
from db.models import engine,User,LoginAttempt,Application,Completed

client=TestClient(app)
body=dict(title="Arts award",deadline="2030-01-01",description="Local arts",
          required=["Transcript","Essay"],optional=["Reference"])

@pytest.fixture(scope="session",autouse=True)
def migrate():
    command.upgrade(Config("db/alembic.ini"),"head")

def account(role="student"):
    credentials=dict(username=uuid4().hex,password="testing123")
    r=client.post("/api/register",json=credentials)
    assert r.status_code==201
    if role=="coordinator":
        with Session(engine) as db:
            db.query(User).filter_by(username=credentials["username"]).one().role=role
            db.commit()
    return {"Authorization":"Bearer "+r.json()["token"]}, credentials

@pytest.fixture
def listing():
    h,_=account("coordinator")
    r=client.post("/api/opportunities",headers=h,json=body)
    assert r.status_code==201
    yield h,"/api/opportunities/"+str(r.json())
    assert client.delete("/api/opportunities/"+str(r.json()),headers=h).status_code==200

def view(h,path):
    return next(x for x in client.get("/api/planner",headers=h).json()["listings"]
                if x["id"]==int(path.split("/")[-1]))

def test_register():
    _,c=account()
    assert client.post("/api/register",json=c).status_code==409

def test_login():
    _,c=account()
    assert client.post("/api/login",json=c).status_code==200

def test_protected():
    assert client.get("/api/planner").status_code==401

def test_create(listing):
    assert view(*listing)["title"]==body["title"]

def test_edit_denied(listing):
    _,path=listing
    for role in ["student","coordinator"]:
        assert client.put(path,headers=account(role)[0],json=body).status_code in (403,404)

def test_invalid(listing):
    h,path=listing
    assert client.put(path,headers=h,json=dict(body,required=[])).status_code==422

def test_duplicate(listing):
    _,path=listing
    h,_=account()
    assert [client.post(path+"/save",headers=h).status_code for _ in range(2)]==[201,409]

def test_privacy(listing):
    _,path=listing
    h,_=account()
    other,_=account()
    aid=client.post(path+"/save",headers=h).json()
    iid=view(h,path)["documents"][0]["id"]
    assert view(other,path)["application"] is None
    assert client.put(f"/api/applications/{aid}/{iid}",headers=other,json={"done":True}).status_code==404
    assert client.delete(f"/api/applications/{aid}",headers=other).status_code==404

def test_readiness(listing):
    owner,path=listing
    h,_=account()
    aid=client.post(path+"/save",headers=h).json()
    docs=view(h,path)["documents"]
    for i,done,expected in [(0,True,False),(1,True,True),(0,False,False),(0,True,True)]:
        r=client.put(f"/api/applications/{aid}/{docs[i]['id']}",headers=h,json={"done":done})
        assert r.status_code==200
        assert view(h,path)["ready"] is expected
    assert client.put(path,headers=owner,json=dict(body,required=body["required"]+["CV"])).status_code==200
    assert not view(h,path)["ready"]

def test_move_card(listing):
    _,path=listing
    h,_=account()
    other,_=account()
    aid=client.post(path+"/save",headers=h).json()
    required=[d["id"] for d in view(h,path)["documents"] if d["required"]]
    def move(target,checked,headers=h,reopen=None):
        return client.put(f"/api/applications/{aid}/stage",headers=headers,
            json=dict(target=target,checked=checked,required=required,reopen=reopen)).status_code
    assert move("started",[],other)==404
    assert move("started",[])==200
    assert view(h,path)["started"] and not view(h,path)["ready"]
    assert move("ready",[])==200
    assert view(h,path)["ready"]
    assert move("todo",[])==409
    assert move("started",required,reopen=required[0])==200
    assert not view(h,path)["ready"]
    assert move("todo",required[1:])==200
    row=view(h,path)
    assert not row["started"] and not any(d["done"] for d in row["documents"])

def test_database_url(monkeypatch):
    from db.models import database_url,connect_args
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setenv("POSTGRES_URL","postgres://u:p%40ss@pooler.supabase.com:6543/postgres?sslmode=require&supa=base-pooler.x")
    url=database_url()
    assert url=="postgresql+psycopg://u:p%40ss@pooler.supabase.com:6543/postgres?sslmode=require"
    assert connect_args(url)=={"prepare_threshold":None}
    monkeypatch.setenv("DATABASE_URL","postgresql://u@db.example.com:5432/folio?pgbouncer=true")
    assert database_url()=="postgresql+psycopg://u@db.example.com:5432/folio" and connect_args(database_url())=={}

# --- Account security: password change, login lockout, withdrawal ---

def login(c,password=None):
    return client.post("/api/login",json=dict(username=c["username"],password=password or c["password"])).status_code

def fail(c,times):
    return [login(c,"wrong-password") for _ in range(times)]

def lock_row(name):
    with Session(engine) as db:
        return db.get(LoginAttempt,name)

def test_change_password():
    h,c=account()
    r=client.put("/api/account/password",headers=h,json=dict(current=c["password"],new="brand-new-pass"))
    assert r.status_code==200
    fresh={"Authorization":"Bearer "+r.json()["token"]}
    assert client.get("/api/planner",headers=h).status_code==401  # old token revoked
    assert client.get("/api/planner",headers=fresh).status_code==200
    assert login(c)==401 and login(c,"brand-new-pass")==200
    with Session(engine) as db:
        digest=db.query(User).filter_by(username=c["username"]).one().digest
    assert digest.startswith("$argon2") and "brand-new-pass" not in digest

def test_change_password_rejected():
    h,c=account()
    change=lambda current,new,headers=h:client.put("/api/account/password",headers=headers,
        json=dict(current=current,new=new)).status_code
    assert change("not-my-password","brand-new-pass")==400
    assert change(c["password"],"short")==422
    assert change(c["password"],c["password"])==422
    assert change(c["password"],"brand-new-pass",{})==401
    assert login(c)==200  # nothing changed

def test_success_resets_failures():
    _,c=account()
    assert fail(c,4)==[401]*4
    assert login(c)==200
    assert lock_row(c["username"]).failures==0
    assert fail(c,4)==[401]*4 and login(c)==200  # 8 failures in total, never 5 in a row

def test_lockout():
    _,c=account()
    assert fail(c,5)==[401]*5
    r=client.post("/api/login",json=c)
    assert r.status_code==429 and "Try again" in r.json()["detail"]
    assert fail(c,1)==[429]

def test_lock_expires():
    _,c=account()
    fail(c,5)
    assert login(c)==429
    with Session(engine) as db:
        db.get(LoginAttempt,c["username"]).locked_until=datetime.now(timezone.utc)-timedelta(seconds=1)
        db.commit()
    assert login(c)==200
    row=lock_row(c["username"])
    assert row.failures==0 and row.locked_until is None

def test_unknown_username_looks_the_same():
    ghost=dict(username=uuid4().hex,password="testing123")
    assert fail(ghost,5)==[401]*5 and login(ghost)==429

def test_concurrent_failures():
    from api.services import verify
    _,c=account()
    def attempt(_):
        with Session(engine) as db:
            user=db.query(User).filter_by(username=c["username"]).one()
            try:
                return verify(db,c["username"],user,"wrong-password")
            except HTTPException as e:
                return e.status_code
    with ThreadPoolExecutor(8) as pool:
        results=list(pool.map(attempt,range(8)))
    assert sorted(results,key=str)==sorted([False]*5+[429]*3,key=str)  # no lost updates
    assert login(c)==429

def test_withdraw(listing):
    coordinator,path=listing
    h,_=account()
    aid=client.post(path+"/save",headers=h).json()
    iid=view(h,path)["documents"][0]["id"]
    assert client.put(f"/api/applications/{aid}/{iid}",headers=h,json={"done":True}).status_code==200
    assert client.delete(f"/api/applications/{aid}",headers=coordinator).status_code==403
    assert client.delete(f"/api/applications/{aid}",headers=h).status_code==200
    assert client.delete(f"/api/applications/{aid}",headers=h).status_code==409
    assert view(h,path)["application"] is None and not view(h,path)["ready"]
    assert client.put(f"/api/applications/{aid}/{iid}",headers=h,json={"done":False}).status_code==409
    with Session(engine) as db:
        assert db.get(Application,aid).withdrawn_at is not None
        assert db.get(Completed,(aid,iid))  # history kept
    r=client.post(path+"/save",headers=h)
    assert r.status_code==201 and r.json()==aid
    assert view(h,path)["documents"][0]["done"]  # restored with its checklist
    assert client.post(path+"/save",headers=h).status_code==409

def test_withdraw_privacy(listing):
    _,path=listing
    h,_=account()
    other,_=account()
    aid=client.post(path+"/save",headers=h).json()
    assert client.delete(f"/api/applications/{aid}",headers=other).status_code==404
    assert client.delete(f"/api/applications/{aid}").status_code==401
    assert view(h,path)["application"]==aid
