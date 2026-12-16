from fastapi import APIRouter, Depends, HTTPException
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select
from db.models import User, database
from api.schemas import Credentials
from api.services import hasher, token, commit

router=APIRouter(prefix="/api")
DB=Depends(database)

@router.post("/register",status_code=201)
def register(data:Credentials,db=DB):
    user=User(username=data.username.lower(),digest=hasher.hash(data.password))
    db.add(user)
    commit(db)
    return token(user)

@router.post("/login")
def login(data:Credentials,db=DB):
    user=db.scalar(select(User).filter_by(username=data.username.lower()))
    try:
        if user and hasher.verify(user.digest,data.password):
            return token(user)
    except VerifyMismatchError:
        pass
    raise HTTPException(401,"Incorrect username or password")
