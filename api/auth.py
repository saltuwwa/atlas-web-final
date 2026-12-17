from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from db.models import User, database
from api.schemas import Credentials, PasswordChange
from api.services import current, hasher, token, commit, verify

router=APIRouter(prefix="/api")
DB=Depends(database)
ME=Depends(current)

@router.post("/register",status_code=201)
def register(data:Credentials,db=DB):
    user=User(username=data.username.lower(),digest=hasher.hash(data.password))
    db.add(user)
    commit(db)
    return token(user)

@router.post("/login")
def login(data:Credentials,db=DB):
    name=data.username.lower()
    user=db.scalar(select(User).filter_by(username=name))
    if not verify(db,name,user,data.password):
        raise HTTPException(401,"Incorrect username or password")
    commit(db)
    return token(user)

@router.put("/account/password")
def change_password(data:PasswordChange,user=ME,db=DB):
    # Same lockout as login, so a stolen token cannot brute-force the password.
    # 400, not 401: the session itself is valid and the client must not sign out.
    if not verify(db,user.username,user,data.current):
        raise HTTPException(400,"Current password is incorrect")
    user=db.get(User,user.id,with_for_update=True,populate_existing=True)
    user.digest=hasher.hash(data.new)
    user.token_version+=1  # signs out every other session
    commit(db)
    return token(user)
