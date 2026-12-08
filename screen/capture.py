from dataclasses import dataclass

from common import CAPTURE_MODE, WINDOW_SPAN, Problem, text as text_, write
from screen.receipts import list_show_receipts
from screen.sessions import load_session


def mark_for_sequence(sequence):
    return f'mark-{sequence}'


def _resolve_mark(db, session_id, mark):
    for receipt in list_show_receipts(db, session_id):
        if mark_for_sequence(receipt.sequence) == mark:
            return receipt
    return None


def _visible_at_tick(db, session_id, sample_tick):
    visible = None
    for receipt in list_show_receipts(db, session_id):
        if receipt.shown_tick is None or receipt.shown_tick > sample_tick:
            continue
        if visible is None or receipt.shown_tick >= visible.shown_tick:
            visible = receipt
    return visible


@dataclass(frozen=True)
class CaptureWindow:
    session_id: str
    window_id: str
    start_tick: int
    end_tick: int


@dataclass(frozen=True)
class CaptureReceipt:
    session_id: str
    capture_id: str
    show_id: str
    sequence: int
    edition_id: int
    text: str
    sample_tick: int
    mark: str | None
    window_id: str | None


def initialize_capture_store(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS capture_windows (
            session_id TEXT PRIMARY KEY REFERENCES sessions(session_id),
            window_id TEXT NOT NULL,
            start_tick INTEGER NOT NULL CHECK(start_tick >= 0),
            end_tick INTEGER NOT NULL CHECK(end_tick > start_tick)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS capture_receipts (
            session_id TEXT PRIMARY KEY,
            capture_id TEXT NOT NULL,
            show_id TEXT NOT NULL,
            sequence INTEGER NOT NULL CHECK(sequence > 0),
            edition_id INTEGER NOT NULL,
            text TEXT NOT NULL,
            sample_tick INTEGER NOT NULL CHECK(sample_tick >= 0),
            mark TEXT,
            window_id TEXT,
            FOREIGN KEY (session_id, show_id) REFERENCES show_receipts(session_id, request_id),
            CHECK((mark IS NOT NULL) <> (window_id IS NOT NULL))
        )
    ''')


def _require_capture_session(db, session_id):
    session = load_session(db, session_id)
    if not session.capture:
        raise Problem('capture_disabled', 409)
    return session


def current_frame(db, session_id):
    session_id = text_(session_id)
    with write(db):
        _require_capture_session(db, session_id)
        receipts = list_show_receipts(db, session_id)
        if not receipts:
            raise Problem('not_shown', 404)
        receipt = receipts[-1]
        frame = {'session_id': session_id, 'text': receipt.text}
        if CAPTURE_MODE == 'mark':
            frame['mark'] = mark_for_sequence(receipt.sequence)
        return frame


def open_window(db, session_id, window_id, clock):
    session_id = text_(session_id)
    window_id = text_(window_id)
    with write(db):
        session = _require_capture_session(db, session_id)
        if CAPTURE_MODE != 'window':
            raise Problem('capture_mode_mismatch', 400)
        if session.ended:
            raise Problem('session_closed', 409)
        start_tick = _tick_value(clock())
        row = db.execute('''
            SELECT window_id, start_tick, end_tick FROM capture_windows WHERE session_id = ?
        ''', (session_id,)).fetchone()
        if row is not None:
            _, old_start, old_end = row
            if start_tick < old_end:
                raise Problem('window_active', 409)
        end_tick = start_tick + WINDOW_SPAN
        db.execute('''
            INSERT INTO capture_windows(session_id, window_id, start_tick, end_tick)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                window_id = excluded.window_id,
                start_tick = excluded.start_tick,
                end_tick = excluded.end_tick
        ''', (session_id, window_id, start_tick, end_tick))
        return CaptureWindow(session_id, window_id, start_tick, end_tick)


def _stored_window(db, session_id):
    row = db.execute('''
        SELECT window_id, start_tick, end_tick FROM capture_windows WHERE session_id = ?
    ''', (session_id,)).fetchone()
    if row is None:
        return None
    return CaptureWindow(session_id, *row)


def _find_capture(db, session_id):
    row = db.execute('''
        SELECT capture_id, show_id, sequence, edition_id, text, sample_tick, mark, window_id
        FROM capture_receipts WHERE session_id = ?
    ''', (session_id,)).fetchone()
    if row is None:
        return None
    return CaptureReceipt(session_id, *row)


def _store_capture(db, receipt):
    db.execute('''
        INSERT INTO capture_receipts(
            session_id, capture_id, show_id, sequence, edition_id, text, sample_tick, mark, window_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        receipt.session_id, receipt.capture_id, receipt.show_id, receipt.sequence,
        receipt.edition_id, receipt.text, receipt.sample_tick, receipt.mark, receipt.window_id,
    ))


def _tick_value(value):
    if type(value) is not int or value < 0:
        raise Problem('invalid_tick')
    return value


def capture_check(db, session_id, capture_id, text, sample_tick, mark=None, window_id=None, *, clock=None):
    session_id = text_(session_id)
    capture_id = text_(capture_id)
    text = text_(text)
    sample_tick = _tick_value(sample_tick)
    if (mark is None) == (window_id is None):
        raise Problem('invalid_capture_evidence')
    if mark is not None:
        mark = text_(mark)
    if window_id is not None:
        window_id = text_(window_id)
    with write(db):
        _require_capture_session(db, session_id)
        # 每场只收一张：已存在截图首执时，只允许同号同参复领。
        prior = _find_capture(db, session_id)
        if prior is not None:
            same_request = (
                prior.capture_id == capture_id
                and prior.text == text
                and prior.sample_tick == sample_tick
                and prior.mark == mark
                and prior.window_id == window_id
            )
            if not same_request:
                raise Problem('request_conflict', 409)
            return prior
        if mark is not None:
            if CAPTURE_MODE != 'mark':
                raise Problem('capture_mode_mismatch', 400)
            receipt = _resolve_mark(db, session_id, mark)
            if receipt is None:
                raise Problem('capture_mismatch', 409)
        else:
            if CAPTURE_MODE != 'window':
                raise Problem('capture_mode_mismatch', 400)
            window = _stored_window(db, session_id)
            if window is None or window.window_id != window_id:
                raise Problem('capture_mismatch', 409)
            if not (window.start_tick <= sample_tick < window.end_tick):
                raise Problem('capture_mismatch', 409)
            receipt = _visible_at_tick(db, session_id, sample_tick)
            if receipt is None:
                raise Problem('capture_mismatch', 409)
            # 截止拍之前提交的首次实显核认先返回 409，截止拍起照常受理。
            if clock is not None and _tick_value(clock()) < window.end_tick:
                raise Problem('capture_mismatch', 409)
        if receipt.text != text:
            raise Problem('capture_mismatch', 409)
        stored = CaptureReceipt(
            session_id, capture_id, receipt.request_id, receipt.sequence,
            receipt.edition_id, text, sample_tick, mark, window_id,
        )
        _store_capture(db, stored)
        return stored


def list_capture_receipts(db, session_id):
    rows = db.execute('''
        SELECT capture_id, show_id, sequence, edition_id, text, sample_tick, mark, window_id
        FROM capture_receipts WHERE session_id = ? ORDER BY rowid
    ''', (session_id,)).fetchall()
    return tuple(CaptureReceipt(session_id, *row) for row in rows)
