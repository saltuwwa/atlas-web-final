import os, time, jwt
from datetime import datetime, timedelta, timezone
from math import ceil
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from db.models import User, Item, LoginAttempt, database

secret = os.environ["JWT_SECRET"]
if len(secret)<32:
    raise RuntimeError("Set a random JWT_SECRET of at least 32 characters")
hasher = PasswordHasher()
MAX_FAILURES = 5
LOCK_TIME = timedelta(minutes=15)
# Verified when the username does not exist, so both cases take the same time.
DUMMY_DIGEST = hasher.hash("timing-equaliser-not-a-password")

def token(user):
    return {"token":jwt.encode({"sub":str(user.id),"ver":user.token_version or 0,"exp":int(time.time())+14400},secret,algorithm="HS256")}

def current(auth=Depends(HTTPBearer(auto_error=False)), db=Depends(database)):
    if auth:
        try:
            data=jwt.decode(auth.credentials,secret,algorithms=["HS256"], options={"require":["exp","sub"]})
            user=db.get(User,int(data["sub"]))
            # Tokens issued before the last password change carry an older version.
            if user and data.get("ver",0)==(user.token_version or 0):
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

def utc(value):
    # SQLite returns naive datetimes; PostgreSQL returns aware ones.
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value

def attempts(db, username):
    """Return the username's attempt row, locked FOR UPDATE until the transaction ends."""
    if db.get(LoginAttempt, username) is None:
        try:
            with db.begin_nested():
                db.add(LoginAttempt(username=username, failures=0))
        except IntegrityError:
            pass  # created by a concurrent request; the lock below waits for it
    return db.scalar(select(LoginAttempt).filter_by(username=username)
                     .with_for_update().execution_options(populate_existing=True))

def verify(db, username, user, password):
    """Check a password under the lockout policy. Unknown usernames behave like real ones."""
    row = attempts(db, username)
    now = datetime.now(timezone.utc)
    locked = utc(row.locked_until)
    if locked and locked > now:
        db.rollback()
        minutes = ceil((locked - now).total_seconds() / 60)
        raise HTTPException(429, f"Too many failed attempts. Try again in {minutes} min.")
    if locked:
        row.failures, row.locked_until = 0, None
    try:
        hasher.verify(user.digest if user else DUMMY_DIGEST, password)
        valid = user is not None
    except VerifyMismatchError:
        valid = False
    if valid:
        row.failures, row.locked_until = 0, None
        return True
    row.failures += 1
    if row.failures >= MAX_FAILURES:
        row.failures, row.locked_until = 0, now + LOCK_TIME
    commit(db)
    return False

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
