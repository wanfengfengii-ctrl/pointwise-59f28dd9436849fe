from dataclasses import dataclass

import common
from common import Problem, number, text, write
from proof.results import read_proof


@dataclass(frozen=True)
class ShowSession:
    session_id: str
    proof_id: int
    edition_id: int
    active_station: str
    ended: bool
    capture: bool


def initialize_sessions(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            proof_id INTEGER NOT NULL REFERENCES proofs(proof_id),
            edition_id INTEGER NOT NULL REFERENCES editions(edition_id),
            active_station TEXT NOT NULL CHECK(active_station IN ('main', 'backup')),
            ended INTEGER NOT NULL CHECK(ended IN (0, 1)),
            capture INTEGER NOT NULL DEFAULT 0 CHECK(capture IN (0, 1))
        )
    ''')
    columns = {
        row[1] for row in db.execute("PRAGMA table_info(sessions)").fetchall()
    }
    if 'capture' not in columns:
        db.execute("ALTER TABLE sessions ADD COLUMN capture INTEGER NOT NULL DEFAULT 0")


def _find_session(db, session_id):
    row = db.execute('''
        SELECT proof_id, edition_id, active_station, ended, capture
        FROM sessions WHERE session_id = ?
    ''', (session_id,)).fetchone()
    if row is None:
        return None
    proof_id, edition_id, station, ended, capture = row
    return ShowSession(session_id, proof_id, edition_id, station, bool(ended), bool(capture))


def load_session(db, session_id):
    session = _find_session(db, session_id)
    if session is None:
        raise Problem('unknown_session', 404)
    return session


def _session_payload(session):
    payload = {
        'session_id': session.session_id,
        'proof_id': session.proof_id,
        'edition_id': session.edition_id,
        'active_station': session.active_station,
        'ended': session.ended,
        'capture': session.capture,
    }
    if session.capture:
        payload['capture_mode'] = common.CAPTURE_MODE
    return payload


def open(db, session_id, proof_id, capture=False):
    session_id = text(session_id)
    proof_id = number(proof_id)
    if not isinstance(capture, bool):
        raise Problem('invalid_capture')
    with write(db):
        prior = _find_session(db, session_id)
        if prior is not None:
            if prior.proof_id != proof_id or prior.capture != capture:
                raise Problem('request_conflict', 409)
            return _session_payload(prior)
        proof = read_proof(db, proof_id)
        db.execute('''
            INSERT INTO sessions(session_id, proof_id, edition_id, active_station, ended, capture)
            VALUES (?, ?, ?, 'main', 0, ?)
        ''', (session_id, proof_id, proof.edition_id, int(capture)))
        return _session_payload(load_session(db, session_id))


def set_active_station(db, session_id, station):
    db.execute('UPDATE sessions SET active_station = ? WHERE session_id = ?', (station, session_id))


def end_session(db, session_id):
    db.execute('UPDATE sessions SET ended = 1 WHERE session_id = ?', (session_id,))
