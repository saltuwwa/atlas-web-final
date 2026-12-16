import os
from uuid import uuid4
import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient
from alembic.config import Config
from alembic import command

url=os.environ["TEST_DATABASE_URL"]
if make_url(url).get_backend_name()!="postgresql" or make_url(url).database!="folio_test":
    raise RuntimeError("Use a dedicated PostgreSQL folio_test database")
os.environ["DATABASE_URL"]=url
from main import app
from models import engine,User

client=TestClient(app)
body=dict(title="Arts award",deadline="2030-01-01",description="Local arts",
          required=["Transcript","Essay"],optional=["Reference"])

@pytest.fixture(scope="session",autouse=True)
def migrate():
    command.upgrade(Config("alembic.ini"),"head")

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
    assert move("ready",[])==409
    assert not any(d["done"] for d in view(h,path)["documents"])
    for item in required:
        assert client.put(f"/api/applications/{aid}/{item}", headers=h, json={"done": True}).status_code == 200
    assert move("ready",required)==200
    assert view(h,path)["ready"]
    assert move("todo",[])==409
    assert move("started",required,reopen=required[0])==200
    assert not view(h,path)["ready"]
    assert move("todo",required[1:])==200
    row=view(h,path)
    assert not row["started"] and not any(d["done"] for d in row["documents"])

def test_role_and_validation_privacy():
    credentials = dict(username=uuid4().hex, password="private-password", role="coordinator")
    response = client.post("/api/register", json=credentials)
    assert response.status_code == 422
    assert credentials["password"] not in response.text
    response = client.post("/api/login", json={"username":"test", "password":"xQ8w"})
    assert response.status_code == 422
    assert "xQ8w" not in response.text
    assert client.get("/api/planner", headers={"Authorization":"Bearer invalid"}).status_code == 401


def test_checklist_isolation(listing):
    owner, path = listing
    student, _ = account()
    other, _ = account()
    assert client.post("/api/opportunities", headers=student, json=body).status_code == 403
    assert client.delete(path, headers=student).status_code == 403
    assert client.post(path+"/save", headers=owner).status_code == 403
    aid = client.post(path+"/save", headers=student).json()
    assert client.post(path+"/save", headers=other).status_code == 201
    item = view(student, path)["documents"][0]["id"]
    assert client.put(f"/api/applications/{aid}/{item}", headers=student, json={"done":True}).status_code == 200
    assert not view(other, path)["documents"][0]["done"]
    assert not view(owner, path)["documents"][0]["done"]
    second = client.post("/api/opportunities", headers=owner, json=body).json()
    second_path = f"/api/opportunities/{second}"
    foreign = view(student, second_path)["documents"][0]["id"]
    assert client.put(f"/api/applications/{aid}/{foreign}", headers=student, json={"done":True}).status_code == 404
    assert client.delete(second_path, headers=owner).status_code == 200


def test_simultaneous_saves(listing):
    from concurrent.futures import ThreadPoolExecutor
    _, path = listing
    student, _ = account()
    def save_once():
        return client.post(path+"/save", headers=student).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(save_once) for _ in range(2)]
        assert sorted(attempt.result() for attempt in attempts) == [201, 409]
    assert view(student, path)["application"] is not None
