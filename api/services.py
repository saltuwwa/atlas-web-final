import os, time, jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from argon2 import PasswordHasher
from db.models import User, Item, database

secret = os.environ["JWT_SECRET"]
if len(secret)<32:
    raise RuntimeError("Set a random JWT_SECRET of at least 32 characters")
hasher = PasswordHasher()

def token(user):
    return {"token":jwt.encode({"sub":str(user.id),"exp":int(time.time())+14400},secret,algorithm="HS256")}

def current(auth=Depends(HTTPBearer(auto_error=False)), db=Depends(database)):
    if auth:
        try:
            data=jwt.decode(auth.credentials,secret,algorithms=["HS256"], options={"require":["exp","sub"]})
            user=db.get(User,int(data["sub"]))
            if user:
                return user
        except (jwt.InvalidTokenError, ValueError):
            pass
    raise HTTPException(401,"Please sign in again")

def commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,"Already exists or the record changed. Refresh and try again.")

def check(user, role):
    if user.role != role:
        raise HTTPException(403,"Access denied")

def items(db, oid):
    return db.scalars(select(Item).filter_by(opportunity=oid).order_by(Item.id)).all()

def update(db, listing, data):
    listing.title, listing.description, listing.deadline = data.title,data.description,data.deadline
    db.add(listing)
    db.flush()
    desired = {name:name in data.required for name in data.required+data.optional}
    for item in items(db,listing.id):
        if item.label in desired:
            item.mandatory=desired.pop(item.label)
        else:
            db.delete(item)
    for label, mandatory in desired.items():
        db.add(Item(opportunity=listing.id,label=label,mandatory=mandatory))
    commit(db)
    return listing.id

