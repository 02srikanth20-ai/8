import os, json, uuid, time, threading, chess, chess.engine, psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from scenarios import S, LEVELS
from validate import check, material

# one long-lived DB connection and engine: opening them per request caused most of the delay
_db=None; dblock=threading.Lock()
def q(sql,*a):
    global _db
    with dblock:
        for attempt in (1,2):
            try:
                if _db is None or _db.closed: _db=psycopg.connect(os.environ["DATABASE_URL"],row_factory=dict_row,autocommit=True)
                cur=_db.execute(sql,a); return cur.fetchall() if cur.description else []
            except psycopg.OperationalError:
                _db=None
                if attempt==2: raise
q("CREATE TABLE IF NOT EXISTS users(id uuid PRIMARY KEY,name text,age int)")
q("CREATE TABLE IF NOT EXISTS scenarios(level int,colour text,fen text,white_points int,black_points int,PRIMARY KEY(level,colour))")
q("CREATE TABLE IF NOT EXISTS games(id uuid PRIMARY KEY,user_id uuid REFERENCES users,level int,colour text,fen text,moves jsonb,result text,started float,ended float,score int)")
for (l,col),f in S.items():
    assert not check(f),(l,col,check(f))
    b=chess.Board(f)
    q("INSERT INTO scenarios VALUES(%s,%s,%s,%s,%s) ON CONFLICT(level,colour) DO UPDATE SET fen=EXCLUDED.fen,white_points=EXCLUDED.white_points,black_points=EXCLUDED.black_points",l,col,f,material(b,True),material(b,False))

app=FastAPI()
app.add_middleware(CORSMiddleware,allow_origins=os.getenv("FRONTEND_ORIGIN","*").split(","),allow_methods=["*"],allow_headers=["*"])
SF=os.getenv("STOCKFISH_PATH","/usr/games/stockfish")

_engine=None; elock=threading.Lock(); movelock=threading.Lock(); cache={}
def engine():
    global _engine
    if _engine is None:
        _engine=chess.engine.SimpleEngine.popen_uci(SF); _engine.configure({"Hash":16})
    return _engine
def use(fn):
    global _engine
    with elock:
        try: return fn(engine())
        except chess.engine.EngineTerminatedError:
            _engine=None; return fn(engine())
def analyse(b):
    key=b.fen()
    if key not in cache:
        i=use(lambda e:e.analyse(b,chess.engine.Limit(nodes=40000,time=0.5)))
        if len(cache)>2000: cache.clear()
        cache[key]=(i["score"].white().score(mate_score=10000),i["pv"][0])
    return cache[key]
def idea(b,m):
    p=chess.piece_name(b.piece_at(m.from_square).piece_type)
    if m.promotion: return "it promotes a pawn."
    if b.gives_check(m): return f"the {p} checks the king and forces a reply."
    if b.is_capture(m): return f"the {p} wins or trades material."
    if p=="king": return "it makes your king more active, which matters in endgames."
    if p=="pawn": return "it pushes a pawn closer to promotion."
    return f"it places your {p} on a more useful square."
def game(gid):
    r=q("SELECT * FROM games WHERE id=%s",gid)
    if not r: raise HTTPException(404,"Game not found")
    return r[0]
def board(g):
    b=chess.Board(S[(g["level"],g["colour"])])
    for m in g["moves"]: b.push_uci(m["uci"])
    return b
def view(g):
    b=board(g)
    return {**g,"elapsed":int((g["ended"] or time.time())-g["started"]),"fen":b.fen(),"check":b.is_check(),"legal":[] if g["result"] else [m.uci() for m in b.legal_moves],
            "user":q("SELECT name,age FROM users WHERE id=%s",g["user_id"])[0]}
def unlocked(uid):
    r=q("SELECT coalesce(max(level),0) n FROM games WHERE user_id=%s AND result='win'",uid)
    return min(r[0]["n"]+1,5)

class User(BaseModel):
    name:str=Field(min_length=2,max_length=80); age:int=Field(ge=4,le=120)
class Start(BaseModel):
    user_id:uuid.UUID; level:int=Field(ge=1,le=5); colour:str
class Move(BaseModel): uci:str

@app.post("/api/register")
def register(u:User):
    i=uuid.uuid4(); q("INSERT INTO users VALUES(%s,%s,%s)",i,u.name,u.age); return {"id":i}
@app.get("/api/dashboard/{uid}")
def dashboard(uid:uuid.UUID):
    u=q("SELECT name,age FROM users WHERE id=%s",uid)
    if not u: raise HTTPException(404,"User not found")
    g=q("SELECT id,level,colour,result,score FROM games WHERE user_id=%s ORDER BY started DESC",uid)
    return {"user":u[0],"unlocked":unlocked(uid),"games":g,"levels":{k:v[0] for k,v in LEVELS.items()}}
@app.post("/api/games")
def start(s:Start):
    if s.colour not in ("white","black") or s.level>unlocked(s.user_id): raise HTTPException(400,"Level locked or bad colour")
    i=uuid.uuid4()
    q("INSERT INTO games VALUES(%s,%s,%s,%s,%s,'[]',NULL,%s,NULL,NULL)",i,s.user_id,s.level,s.colour,S[(s.level,s.colour)],time.time())
    return view(game(i))
@app.get("/api/games/{gid}")
def get(gid:uuid.UUID): return view(game(gid))
def save(g,result):
    pen={"good":0,"inaccurate":8,"mistake":20,"blunder":40}
    mine=[pen[m["label"]] for m in g["moves"] if "label" in m]
    score=max(0,round(100-sum(mine)/max(1,len(mine))*4-(0 if result=="win" else 20))) if mine else 0
    q("UPDATE games SET moves=%s,result=%s,ended=%s,score=%s WHERE id=%s",json.dumps(g["moves"]),result,time.time() if result else None,score if result else None,g["id"])
def result_of(b,g):
    o=b.outcome(claim_draw=True)
    if not o: return None
    return "draw" if o.winner is None else "win" if o.winner==(g["colour"]=="white") else "loss"
@app.post("/api/games/{gid}/move")
def move(gid:uuid.UUID,m:Move,tasks:BackgroundTasks):
    with movelock: play_turn(gid,m)
    g=game(gid)
    if not g["result"]: tasks.add_task(analyse,board(g))  # prepare the next move in advance
    return view(g)
def play_turn(gid,m):
    g=game(gid); b=board(g)
    if g["result"]: raise HTTPException(400,"Game is over")
    try: mv=chess.Move.from_uci(m.uci)
    except ValueError: raise HTTPException(400,"Bad move")
    if mv not in b.legal_moves: raise HTTPException(400,"Illegal move")
    sign=1 if b.turn else -1
    before,best=analyse(b); san,bsan,why=b.san(mv),b.san(best),idea(b,mv); b.push(mv)
    if b.is_game_over(): after=sign*10000 if b.is_checkmate() else 0
    else: after=analyse(b)[0]
    loss=0 if mv==best else max(0,(before-after)*sign)
    label="good" if loss<50 else "inaccurate" if loss<100 else "mistake" if loss<250 else "blunder"
    text=f"Good: {why}" if label=="good" else f"{label.title()}: this gave up about {min(loss,2000)/100:.1f} pawns of advantage. Stockfish preferred {bsan}."
    g["moves"].append({"uci":mv.uci(),"san":san,"label":label,"loss":loss,"best":bsan,"eval":after/100,"text":text})
    if not result_of(b,g):
        skill=LEVELS[g["level"]][1]
        r=use(lambda en:en.play(b,chess.engine.Limit(nodes=2000+skill*1500,time=0.3),options={"Skill Level":skill})).move
        g["moves"].append({"uci":r.uci(),"san":b.san(r)}); b.push(r)
    save(g,result_of(b,g))
@app.post("/api/games/{gid}/hint")
def hint(gid:uuid.UUID):
    g=game(gid); b=board(g)
    if g["result"]: raise HTTPException(400,"Game is over")
    best=analyse(b)[1]
    return {"uci":best.uci(),"text":f"Try {b.san(best)}: {idea(b,best)}"}
@app.post("/api/games/{gid}/resign")
def resign(gid:uuid.UUID):
    g=game(gid)
    if not g["result"]: save(g,"loss")
    return view(game(gid))

@app.get("/api/leaderboard")
def leaderboard():
    rows=q("SELECT u.id,u.name,g.level,g.result,g.moves FROM games g JOIN users u ON u.id=g.user_id")
    p={}
    for r in rows:
        x=p.setdefault(r["id"],{"name":r["name"],"loss":[],"wins":0,"losses":0,"draws":0,"top":0})
        x["loss"]+=[min(m["loss"],300) for m in r["moves"] if "label" in m]
        if r["result"]:
            x[{"win":"wins","loss":"losses","draw":"draws"}[r["result"]]]+=1
            if r["result"]=="win": x["top"]=max(x["top"],r["level"])
    out=[]
    for x in p.values():
        l=x.pop("loss")
        if not l: continue
        acc=100-sum(l)/len(l)/3
        out.append({**x,"moves":len(l),"accuracy":round(acc),"rating":round(600+acc*8+x["top"]*100+x["wins"]*20)})
    return sorted(out,key=lambda x:-x["rating"])[:20]
