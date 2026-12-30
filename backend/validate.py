import os, chess, chess.engine
from scenarios import S
V={1:1,2:3,3:3,4:5,5:9}
def material(b,c): return sum(V.get(p.piece_type,0) for p in b.piece_map().values() if p.color==c)
def check(fen):
    b=chess.Board(fen); e=[]
    if not b.is_valid(): e.append("illegal position")
    if len(b.piece_map())<8: e.append("under 8 pieces")
    for c in (True,False):
        if sum(p.color==c for p in b.piece_map().values())<4: e.append("side under 4 pieces")
    if material(b,True)!=material(b,False): e.append("material unequal")
    for m in b.legal_moves:
        b.push(m)
        if b.is_checkmate(): e.append("mate in one")
        b.pop()
    return e
if __name__=="__main__":
    eng=None
    try: eng=chess.engine.SimpleEngine.popen_uci(os.getenv("STOCKFISH_PATH","/usr/games/stockfish"))
    except Exception as x: print("Stockfish unavailable:",x)
    for k,f in S.items():
        b=chess.Board(f); out=check(f) or ["rules OK"]
        if eng:
            i=eng.analyse(b,chess.engine.Limit(depth=20))
            out.append(f"player eval {i['score'].pov(b.turn)} best {b.san(i['pv'][0])}")
            if abs(i["score"].pov(b.turn).score(mate_score=10000))>100: out.append("UNBALANCED")
        print(k,material(b,True),material(b,False),out)
    if eng: eng.quit()
