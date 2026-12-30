PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS tickets (
 id INTEGER PRIMARY KEY, event TEXT UNIQUE NOT NULL, asset TEXT NOT NULL,
 code TEXT NOT NULL, note TEXT NOT NULL, created REAL NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('queued','review','approved','sent','closed')),
 version INTEGER NOT NULL DEFAULT 1, analysis TEXT, team TEXT, comment TEXT, receipt TEXT
);
CREATE TABLE IF NOT EXISTS jobs (
 ticket INTEGER NOT NULL REFERENCES tickets(id), kind TEXT NOT NULL CHECK(kind IN ('infer','send')),
 status TEXT NOT NULL DEFAULT 'waiting' CHECK(status IN ('waiting','busy','dead','done')),
 due REAL NOT NULL DEFAULT 0, token TEXT, tries INTEGER NOT NULL DEFAULT 0,
 error TEXT, PRIMARY KEY(ticket,kind)
);
CREATE INDEX IF NOT EXISTS runnable ON jobs(status,due);
CREATE TABLE IF NOT EXISTS audit (
 seq INTEGER PRIMARY KEY, ticket INTEGER NOT NULL REFERENCES tickets(id),
 at REAL NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS history ON audit(ticket,seq);
