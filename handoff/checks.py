from common import Problem
from screen.attempts import has_open_attempts
from screen.capture import list_capture_receipts
from screen.sessions import load_session


def check_close_eligibility(db, session_id):
    session = load_session(db, session_id)
    if session.ended:
        raise Problem('session_closed', 409)
    if has_open_attempts(db, session_id):
        raise Problem('pending_show', 409)
    # 欠首执不能散场：核认场必须先落一张截图首执（每场只收一张）。
    if session.capture and not list_capture_receipts(db, session_id):
        raise Problem('capture_pending', 409)
    return session
