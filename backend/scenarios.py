# (level, colour): (starting FEN, player to move). Goal: checkmate Stockfish.
LEVELS={1:("Medium: rook activity",3),2:("Medium to challenging: minor pieces",6),3:("Challenging: rook and minor",9),4:("Hard: queen ending",13),5:("Very hard: rook, minor, pawns",18)}  # name, engine skill
S={
(1,"white"):"6k1/5p1p/8/3r4/8/4R3/PP3K2/8 w - - 0 1",
(1,"black"):"8/2k2pp1/8/7R/1r6/8/2P2PK1/8 b - - 0 1",
(2,"white"):"8/pp3k2/5n1p/8/8/2B3P1/PP3K2/8 w - - 0 1",
(2,"black"):"8/4kpp1/1p6/2b5/8/1N4P1/P4PK1/8 b - - 0 1",
(3,"white"):"3r2k1/5pp1/4n3/8/8/2B5/PP4K1/4R3 w - - 0 1",
(3,"black"):"8/1p3kp1/8/2r2b2/8/5N2/P4PK1/3R4 b - - 0 1",
(4,"white"):"6k1/5pp1/1q6/8/3P4/8/4QPK1/8 w - - 0 1",
(4,"black"):"8/2p2pk1/8/8/4Q3/1q4P1/5PK1/8 b - - 0 1",
(5,"white"):"8/pp3kp1/4b3/3r4/8/5N2/1PP2PK1/4R3 w - - 0 1",
(5,"black"):"2r5/1p2kp1p/1n6/8/P7/4B1P1/5PK1/3R4 b - - 0 1",
}
