import json
from dataclasses import asdict

from common import encode
from handoff.manifests import Manifest, ManifestLine
from screen.capture import CaptureReceipt


def initialize_handoff_store(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS handoff_manifests (
            manifest_id INTEGER PRIMARY KEY,
            session_id TEXT NOT NULL UNIQUE REFERENCES sessions(session_id),
            request_id TEXT NOT NULL,
            payload TEXT NOT NULL
        )
    ''')


def _manifest_payload(manifest):
    payload = {
        'session_id': manifest.session_id,
        'lines': [asdict(line) for line in manifest.lines],
    }
    if manifest.capture_enabled:
        payload['capture'] = [asdict(item) for item in manifest.capture]
    return payload


def store_manifest(db, request_id, manifest):
    cursor = db.execute('''
        INSERT INTO handoff_manifests(session_id, request_id, payload) VALUES (?, ?, ?)
    ''', (manifest.session_id, request_id, encode(_manifest_payload(manifest))))
    return cursor.lastrowid


def load_manifest(db, manifest_id):
    row = db.execute('SELECT payload FROM handoff_manifests WHERE manifest_id = ?', (manifest_id,)).fetchone()
    if row is None:
        return None
    payload = json.loads(row[0])
    lines = tuple(ManifestLine.from_data(item) for item in payload['lines'])
    captures = tuple(CaptureReceipt(**item) for item in payload.get('capture', ()))
    return Manifest(payload['session_id'], lines, captures, 'capture' in payload)


def find_close_receipt(db, session_id, request_id):
    row = db.execute('''
        SELECT manifest_id FROM handoff_manifests WHERE session_id = ? AND request_id = ?
    ''', (session_id, request_id)).fetchone()
    return row[0] if row is not None else None
