import os, uuid, secrets
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import jwt, JWTError
from passlib.context import CryptContext
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings
from sqlalchemy import create_engine, String, Text, Float, Boolean, DateTime, ForeignKey, Enum as SAEnum, select, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session
from geoalchemy2 import Geography, WKTElement

class Settings(BaseSettings):
    database_url: str = 'postgresql+psycopg://civicflow:civicflow@localhost:5432/civicflow'
    secret_key: str = 'development-key-change-before-deploying'
    cors_origins: str = 'http://localhost:5173'
    seed_demo: bool = True
settings=Settings()
engine=create_engine(settings.database_url,pool_pre_ping=True)
SessionLocal=sessionmaker(engine,autoflush=False,expire_on_commit=False)
class Base(DeclarativeBase): pass
class Role(str,Enum): resident='resident'; staff='staff'; admin='admin'
class Status(str,Enum): submitted='submitted'; acknowledged='acknowledged'; assigned='assigned'; in_progress='in_progress'; resolved='resolved'; closed='closed'
class Priority(str,Enum): low='low'; medium='medium'; high='high'; critical='critical'
class User(Base):
    __tablename__='users'
    id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uuid.uuid4)
    name:Mapped[str]=mapped_column(String(120)); email:Mapped[str]=mapped_column(String(255),unique=True,index=True)
    password_hash:Mapped[str]=mapped_column(String(255)); role:Mapped[Role]=mapped_column(SAEnum(Role),default=Role.resident)
class Department(Base):
    __tablename__='departments'
    id:Mapped[int]=mapped_column(primary_key=True); name:Mapped[str]=mapped_column(String(100),unique=True); color:Mapped[str]=mapped_column(String(20),default='#168b72')
class Complaint(Base):
    __tablename__='complaints'
    id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uuid.uuid4)
    reference:Mapped[str]=mapped_column(String(24),unique=True,index=True); title:Mapped[str]=mapped_column(String(180)); description:Mapped[str]=mapped_column(Text)
    category:Mapped[str]=mapped_column(String(60),index=True); status:Mapped[Status]=mapped_column(SAEnum(Status),default=Status.submitted,index=True)
    priority:Mapped[Priority]=mapped_column(SAEnum(Priority),default=Priority.medium,index=True); latitude:Mapped[float]=mapped_column(Float); longitude:Mapped[float]=mapped_column(Float)
    location:Mapped[object]=mapped_column(Geography('POINT',srid=4326)); address:Mapped[str]=mapped_column(String(300),default=''); ward:Mapped[str]=mapped_column(String(80),default='')
    department:Mapped[str]=mapped_column(String(100),default=''); assigned_to:Mapped[str]=mapped_column(String(120),default=''); reporter_id:Mapped[Optional[uuid.UUID]]=mapped_column(ForeignKey('users.id'),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc)); updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))
class Update(Base):
    __tablename__='complaint_updates'
    id:Mapped[uuid.UUID]=mapped_column(UUID(as_uuid=True),primary_key=True,default=uuid.uuid4); complaint_id:Mapped[uuid.UUID]=mapped_column(ForeignKey('complaints.id',ondelete='CASCADE'),index=True)
    message:Mapped[str]=mapped_column(Text); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))

pwd=CryptContext(schemes=['bcrypt'],deprecated='auto'); oauth=OAuth2PasswordBearer(tokenUrl='/api/v1/auth/token',auto_error=False)
def db_session():
    db=SessionLocal()
    try: yield db
    finally: db.close()
def token_for(u): return jwt.encode({'sub':str(u.id),'role':u.role.value,'exp':datetime.now(timezone.utc)+timedelta(hours=8)},settings.secret_key,algorithm='HS256')
def user_from(token:Optional[str]=Depends(oauth),db:Session=Depends(db_session)):
    if not token: return None
    try:
        data=jwt.decode(token,settings.secret_key,algorithms=['HS256']); return db.get(User,uuid.UUID(data['sub']))
    except (JWTError,ValueError,KeyError): return None
def staff(u:User=Depends(user_from)):
    if not u or u.role not in (Role.staff,Role.admin): raise HTTPException(401,'Staff sign-in required')
    return u
class Register(BaseModel): name:str=Field(min_length=2,max_length=120); email:str; password:str=Field(min_length=8)
class ReportIn(BaseModel): title:str=Field(min_length=5,max_length=180); description:str=Field(min_length=10); category:str; latitude:float=Field(ge=-90,le=90); longitude:float=Field(ge=-180,le=180); address:str=''; ward:str=''
class Patch(BaseModel): status:Optional[Status]=None; priority:Optional[Priority]=None; department:Optional[str]=None; assignedTo:Optional[str]=None; message:Optional[str]=None
app=FastAPI(title='CivicFlow Municipal Grievance API',version='1.0.0')
app.add_middleware(CORSMiddleware,allow_origins=[x.strip() for x in settings.cors_origins.split(',')],allow_credentials=True,allow_methods=['*'],allow_headers=['*'])
class Hub:
    def __init__(self): self.clients=set()
    async def send(self,event):
        for client in list(self.clients):
            try: await client.send_json(event)
            except Exception: self.clients.discard(client)
hub=Hub()
def serialize(c,db):
    updates=db.scalars(select(Update).where(Update.complaint_id==c.id).order_by(Update.created_at)).all()
    return {'id':str(c.id),'reference':c.reference,'title':c.title,'description':c.description,'category':c.category,'status':c.status.value,'priority':c.priority.value,'latitude':c.latitude,'longitude':c.longitude,'address':c.address,'ward':c.ward,'department':c.department,'assignedTo':c.assigned_to,'createdAt':c.created_at.isoformat(),'updates':[{'id':str(u.id),'message':u.message,'date':u.created_at.isoformat()} for u in updates]}
def seed(db):
    names=['Roads & Transport','Water & Drainage','Sanitation','Electricity','Parks & Public Spaces']
    for name in names:
        if not db.scalar(select(Department).where(Department.name==name)): db.add(Department(name=name))
    admin=db.scalar(select(User).where(User.email=='admin@civicflow.demo'))
    if not admin: db.add(User(name='CivicFlow Admin',email='admin@civicflow.demo',password_hash=pwd.hash('CivicFlowDemo2026!'),role=Role.admin))
    db.commit()
    if not db.scalar(select(Complaint).limit(1)):
        samples=[
            ('Pothole on MG Road','Deep pothole forming beside the bus stop. Two-wheelers are swerving into traffic.','Roads','in_progress','high',12.9716,77.5946,'Mahatma Gandhi Road','Shivajinagar','Roads & Transport','Ravi Kumar'),
            ('Water leak on 12th Cross','A pipe has been leaking since yesterday and water is pooling across the footpath.','Water','assigned','critical',12.9751,77.6012,'12th Cross, Indiranagar','CV Raman Nagar','Water & Drainage','Meera Shah'),
            ('Streetlight not working','Three streetlights are out near the park entrance.','Electricity','acknowledged','medium',12.9684,77.6068,'100 Feet Road, Indiranagar','CV Raman Nagar','Electricity','Arjun Nair'),
            ('Overflowing public bin','The public bin has been overflowing for two days.','Sanitation','submitted','medium',12.9820,77.5900,'Commercial Street','Shivajinagar','Sanitation',''),
            ('Broken footpath tiles','Loose and broken tiles create a trip hazard near the clinic.','Footpath','in_progress','high',12.9641,77.5852,'Residency Road','Shantinagar','Roads & Transport','Ravi Kumar'),
            ('Storm drain blockage','Drain is blocked with debris. Please clear it before the next rain.','Drainage','resolved','low',12.9885,77.6120,'Old Airport Road','CV Raman Nagar','Water & Drainage','Meera Shah'),
            ('Park bench damaged','A bench has a broken frame and exposed metal edge.','Parks','submitted','low',12.9590,77.6003,'Cubbon Park, east gate','Shantinagar','Parks & Public Spaces',''),
        ]
        for i,row in enumerate(samples,1):
            title,description,category,status,priority,lat,lon,address,ward,department,assignee=row
            created=datetime.now(timezone.utc)-timedelta(hours=i*3)
            c=Complaint(reference=f'CF-2026-{i:04d}',title=title,description=description,category=category,status=Status(status),priority=Priority(priority),latitude=lat,longitude=lon,location=WKTElement(f'POINT({lon} {lat})',srid=4326),address=address,ward=ward,department=department,assigned_to=assignee,created_at=created,updated_at=created)
            db.add(c);db.flush();db.add(Update(complaint_id=c.id,message='Your report has been received and added to the municipal queue.',created_at=created))
        db.commit()
@app.on_event('startup')
def startup():
    with engine.begin() as conn: conn.exec_driver_sql('CREATE EXTENSION IF NOT EXISTS postgis')
    Base.metadata.create_all(engine)
    if settings.seed_demo:
        with SessionLocal() as db: seed(db)
@app.get('/')
def root(): return {'name':'CivicFlow API','docs':'/docs'}
@app.get('/health')
def health(db:Session=Depends(db_session)): db.execute(select(1)); return {'status':'healthy'}
@app.post('/api/v1/auth/register',status_code=201)
def register(data:Register,db:Session=Depends(db_session)):
    email=data.email.lower()
    if db.scalar(select(User).where(User.email==email)): raise HTTPException(409,'Email already registered')
    u=User(name=data.name,email=email,password_hash=pwd.hash(data.password),role=Role.resident);db.add(u);db.commit();return {'id':str(u.id),'name':u.name,'email':u.email,'role':u.role.value}
@app.post('/api/v1/auth/token')
def login(form:OAuth2PasswordRequestForm=Depends(),db:Session=Depends(db_session)):
    u=db.scalar(select(User).where(User.email==form.username.lower()))
    if not u or not pwd.verify(form.password,u.password_hash): raise HTTPException(401,'Incorrect email or password')
    return {'access_token':token_for(u),'token_type':'bearer','user':{'id':str(u.id),'name':u.name,'email':u.email,'role':u.role.value}}
@app.get('/api/v1/auth/me')
def me(u:User=Depends(staff)): return {'id':str(u.id),'name':u.name,'email':u.email,'role':u.role.value}
@app.get('/api/v1/departments')
def get_departments(db:Session=Depends(db_session)): return [{'id':d.id,'name':d.name,'color':d.color} for d in db.scalars(select(Department).order_by(Department.name))]
@app.get('/api/v1/complaints')
def list_complaints(status:Optional[Status]=None,category:Optional[str]=None,q:Optional[str]=None,db:Session=Depends(db_session),u:Optional[User]=Depends(user_from)):
    stmt=select(Complaint).order_by(Complaint.created_at.desc())
    if status: stmt=stmt.where(Complaint.status==status)
    if category: stmt=stmt.where(Complaint.category.ilike(f'%{category}%'))
    if q: stmt=stmt.where(Complaint.title.ilike(f'%{q}%')|Complaint.reference.ilike(f'%{q}%'))
    return [serialize(c,db) for c in db.scalars(stmt.limit(200))]
@app.post('/api/v1/complaints',status_code=201)
async def create_report(payload:ReportIn,db:Session=Depends(db_session),u:Optional[User]=Depends(user_from)):
    ref=f'CF-{datetime.now().year}-{secrets.token_hex(3).upper()}'
    c=Complaint(reference=ref,title=payload.title,description=payload.description,category=payload.category,latitude=payload.latitude,longitude=payload.longitude,location=WKTElement(f'POINT({payload.longitude} {payload.latitude})',srid=4326),address=payload.address,ward=payload.ward,reporter_id=u.id if u else None)
    db.add(c);db.flush();db.add(Update(complaint_id=c.id,message='Report received and added to the municipal queue.'));db.commit();data=serialize(c,db);await hub.send({'type':'complaint.created','complaint':data});return data
@app.get('/api/v1/complaints/track/{reference}')
def track(reference:str,db:Session=Depends(db_session)):
    c=db.scalar(select(Complaint).where(Complaint.reference==reference.upper()))
    if not c: raise HTTPException(404,'Report not found')
    return serialize(c,db)
@app.get('/api/v1/complaints/{ref}')
def detail(ref:str,db:Session=Depends(db_session)):
    c=db.scalar(select(Complaint).where(Complaint.reference==ref.upper()))
    if not c:
        try: c=db.get(Complaint,uuid.UUID(ref))
        except ValueError: c=None
    if not c: raise HTTPException(404,'Report not found')
    return serialize(c,db)
@app.patch('/api/v1/complaints/{ref}')
async def update(ref:str,data:Patch,db:Session=Depends(db_session),u:User=Depends(staff)):
    c=db.scalar(select(Complaint).where(Complaint.reference==ref.upper()))
    if not c:
        try: c=db.get(Complaint,uuid.UUID(ref))
        except ValueError: c=None
    if not c: raise HTTPException(404,'Report not found')
    fields=data.model_dump(exclude_unset=True);message=fields.pop('message',None)
    for k,v in fields.items():
        if v is not None: setattr(c,{'assignedTo':'assigned_to'}.get(k,k),v)
    c.updated_at=datetime.now(timezone.utc);db.add(Update(complaint_id=c.id,message=message or 'Case updated by the municipal team.'));db.commit();result=serialize(c,db);await hub.send({'type':'complaint.updated','complaint':result});return result
@app.get('/api/v1/dashboard')
def dashboard(db:Session=Depends(db_session),u:User=Depends(staff)):
    all_cases=db.scalars(select(Complaint)).all();counts={s.value:sum(c.status==s for c in all_cases) for s in Status};done=counts['resolved']+counts['closed'];total=len(all_cases)
    categories={}
    for c in all_cases: categories[c.category]=categories.get(c.category,0)+1
    return {'total':total,'open':total-done,'resolved':done,'overdue':0,'resolution_rate':round(done/total*100) if total else 0,'status_counts':counts,'category_counts':[{'category':k,'count':v} for k,v in categories.items()],'recent':[serialize(c,db) for c in sorted(all_cases,key=lambda x:x.created_at,reverse=True)[:8]]}
@app.get('/api/v1/geo/nearby')
def nearby(lat:float,lon:float,radius_m:int=1500,db:Session=Depends(db_session)):
    point=func.ST_SetSRID(func.ST_MakePoint(lon,lat),4326).cast(Geography(geometry_type='POINT',srid=4326))
    stmt=select(Complaint).where(func.ST_DWithin(Complaint.location,point,min(max(radius_m,50),20000))).limit(100)
    return [serialize(c,db) for c in db.scalars(stmt)]
@app.get('/api/v1/geo/complaints')
def geojson(db:Session=Depends(db_session)):
    return {'type':'FeatureCollection','features':[{'type':'Feature','geometry':{'type':'Point','coordinates':[c.longitude,c.latitude]},'properties':{'id':str(c.id),'reference':c.reference,'title':c.title,'status':c.status.value,'priority':c.priority.value}} for c in db.scalars(select(Complaint))]}
@app.websocket('/api/v1/ws/dashboard')
async def websocket(ws:WebSocket):
    await ws.accept();hub.clients.add(ws)
    try:
        while True: await ws.receive_text()
    except WebSocketDisconnect: hub.clients.discard(ws)
