import hashlib, hmac, math, os, secrets, time

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session as DB

from .config import settings
from .database import Base, engine, get_db
from .models import Session, User

Base.metadata.create_all(engine)
app = FastAPI(title="Friend Distance Tracker API")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   allow_headers=["Authorization", "Content-Type"])


class Login(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(min_length=8, max_length=100)


class Register(Login):
    name: str = Field(min_length=2, max_length=80)
    age: int = Field(ge=18, le=100)
    college: str = Field(min_length=2, max_length=120)


class Profile(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=80)
    age: int = Field(ge=18, le=100)
    college: str = Field(min_length=2, max_length=120)


class Location(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class Sharing(BaseModel):
    enabled: bool


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def hash_password(password: str, salt: bytes) -> str:
    return salt.hex() + ":" + hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def new_token(db: DB, user: User):
    token = secrets.token_urlsafe(32)
    db.add(Session(token_hash=digest(token), user_id=user.id, expires=time.time() + 7 * 86400))
    db.commit()
    return {"access_token": token}


def session(authorization: str = Header(""), db: DB = Depends(get_db)) -> Session:
    row = db.get(Session, digest(authorization.removeprefix("Bearer ")))
    if not row or row.expires < time.time():
        raise HTTPException(401, "Please log in again")
    return row


def current(s: Session = Depends(session), db: DB = Depends(get_db)) -> User:
    return db.get(User, s.user_id)


def mine(u: User):
    return {"id": u.id, "name": u.name, "email": u.email, "age": u.age, "college": u.college,
            "sharing": u.sharing, "has_location": u.latitude is not None}


def distance(a: User, b: User):
    """Whole kilometres, rounded up, so exact positions are not revealed."""
    if a.latitude is None or b.latitude is None:
        return None
    p1, p2 = math.radians(a.latitude), math.radians(b.latitude)
    dl = math.radians(b.longitude - a.longitude)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return max(1, math.ceil(12742 * math.asin(min(1, math.sqrt(h)))))


def public(me: User, u: User):
    return {"id": u.id, "name": u.name, "age": u.age, "college": u.college, "distance_km": distance(me, u)}


def visible(db: DB, me: User):
    return db.scalars(select(User).where(User.sharing, User.latitude.is_not(None), User.id != me.id))


def nearest(rows):
    return sorted(rows, key=lambda r: (r["distance_km"] is None, r["distance_km"] or 0, r["name"]))


@app.get("/api/health")
def health(db: DB = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(503, "Database unavailable")
    return {"status": "ok", "database": "connected"}


@app.post("/api/auth/register")
def register(body: Register, db: DB = Depends(get_db)):
    data = body.model_dump()
    data["email"] = data["email"].lower()
    data["password"] = hash_password(data["password"], os.urandom(16))
    user = User(**data)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "That email is already registered")
    return new_token(db, user)


@app.post("/api/auth/login")
def login(body: Login, db: DB = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not hmac.compare_digest(
            user.password, hash_password(body.password, bytes.fromhex(user.password.split(":")[0]))):
        raise HTTPException(401, "Wrong email or password")
    return new_token(db, user)


@app.post("/api/auth/logout", status_code=204)
def logout(s: Session = Depends(session), db: DB = Depends(get_db)):
    db.delete(s)
    db.commit()
    return Response(status_code=204)


@app.get("/api/users/me")
def me(u: User = Depends(current)):
    return mine(u)


@app.patch("/api/users/me")
def update_me(body: Profile, u: User = Depends(current), db: DB = Depends(get_db)):
    for key, value in body.model_dump().items():
        setattr(u, key, value)
    db.commit()
    return mine(u)


@app.delete("/api/users/me", status_code=204)
def delete_me(u: User = Depends(current), db: DB = Depends(get_db)):
    db.execute(delete(Session).where(Session.user_id == u.id))
    db.delete(u)
    db.commit()
    return Response(status_code=204)


@app.put("/api/users/me/location")
def set_location(body: Location, u: User = Depends(current), db: DB = Depends(get_db)):
    u.latitude, u.longitude = round(body.latitude, 2), round(body.longitude, 2)  # about 1 km
    db.commit()
    return mine(u)


@app.delete("/api/users/me/location")
def remove_location(u: User = Depends(current), db: DB = Depends(get_db)):
    u.latitude = u.longitude = None
    u.sharing = False
    db.commit()
    return mine(u)


@app.patch("/api/users/me/sharing")
def set_sharing(body: Sharing, u: User = Depends(current), db: DB = Depends(get_db)):
    u.sharing = body.enabled
    db.commit()
    return mine(u)


@app.get("/api/users")
def users(q: str = "", college: str = "", min_age: int = 18, max_age: int = 100,
          max_km: float | None = None, limit: int = 50,
          u: User = Depends(current), db: DB = Depends(get_db)):
    rows = [public(u, x) for x in visible(db, u)
            if q.lower() in x.name.lower() and college.lower() in x.college.lower()
            and min_age <= x.age <= max_age]
    if max_km is not None:
        rows = [r for r in rows if r["distance_km"] is not None and r["distance_km"] <= max_km]
    return nearest(rows)[: max(1, min(limit, 100))]


@app.get("/api/users/{user_id}")
def user(user_id: int, u: User = Depends(current), db: DB = Depends(get_db)):
    other = db.get(User, user_id)
    if not other or not other.sharing:
        raise HTTPException(404, "User not found")
    return public(u, other)


@app.get("/api/dashboard")
def dashboard(u: User = Depends(current), db: DB = Depends(get_db)):
    rows = [public(u, x) for x in visible(db, u)]
    return {"me": mine(u), "sharing_users": len(rows), "nearest": nearest(rows)[:5]}
