from datetime import date,timedelta
from sqlalchemy import select
from db.models import engine,Session,User,Opportunity
from api.services import hasher,update
from api.schemas import Listing
from secrets import token_urlsafe

with Session(engine) as db:
    if db.scalar(select(User).filter_by(role="coordinator")) is None:
        password=token_urlsafe(14)
        admin=User(username="coordinator",role="coordinator",digest=hasher.hash(password))
        db.add(admin)
        db.commit()
        print("Coordinator login — coordinator /",password,flush=True)
        for title,days,desc,required in [
            ("Future Engineers Grant",12,"For undergraduate engineering projects.",["Transcript","Project outline"]),
            ("Community Arts Fellowship",25,"Support for a community arts project.",["Portfolio","Personal statement"]),
            ("Field Research Award",42,"Funding for student fieldwork.",["Research plan","Budget","Supervisor letter"])]:
            update(db,Opportunity(owner=admin.id),Listing(title=title,deadline=date.today()+timedelta(days=days),
                description=desc,required=required,optional=["Reference"]))
