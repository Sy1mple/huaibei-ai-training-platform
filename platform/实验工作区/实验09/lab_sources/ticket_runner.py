"""SQLite ticket ledger and one-time redemption. No external Python dependencies."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import secrets
import sqlite3
from threading import Barrier


CODE = re.compile(r'[A-Z0-9][A-Z0-9-]{3,39}')
SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    code TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    session_name TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    expires_at TEXT,
    used_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    operation TEXT NOT NULL,
    status TEXT NOT NULL,
    code TEXT,
    method TEXT NOT NULL,
    session_name TEXT,
    race_id TEXT,
    time TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS races (
    id TEXT PRIMARY KEY,
    code TEXT NOT NULL UNIQUE REFERENCES tickets(code),
    attempts INTEGER NOT NULL,
    time TEXT NOT NULL
);
"""


def timestamp(value=None):
    moment = value or datetime.now(timezone.utc)
    return moment.astimezone(timezone.utc).isoformat(timespec='milliseconds')


def ticket_code(value):
    if not isinstance(value, str) or not CODE.fullmatch(value.strip()):
        raise ValueError('票号须为 4–40 个大写英文字母、数字或短横线，并以字母或数字开头。')
    return value.strip()


def field(value, label, maximum=60):
    if not isinstance(value, str) or len(value) > maximum or any(ord(char) < 32 for char in value):
        raise ValueError(f'{label}须为不超过 {maximum} 字的单行文本。')
    return value.strip()


def expiry(value):
    if value is None or value == '':
        return None
    if not isinstance(value, str) or not 10 <= len(value) <= 40:
        raise ValueError('有效期须为含时区的 ISO 8601 时间。')
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError
        return timestamp(parsed)
    except (ValueError, OverflowError):
        raise ValueError('有效期须为含时区的 ISO 8601 时间。') from None


@contextmanager
def connection(path):
    with_db = sqlite3.connect(str(path), timeout=12)
    with_db.row_factory = sqlite3.Row
    try:
        with with_db:
            yield with_db
    finally:
        with_db.close()


def setup(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # The schema has no optional migrations; existing ledgers need no DDL on scan or redemption.
    if path.is_file():
        with connection(path) as db:
            ready = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='races'").fetchone()
            if ready:
                return
    with connection(path) as db:
        db.executescript(SCHEMA)


def fetch_ticket(db, code):
    row = db.execute('SELECT * FROM tickets WHERE code=?', (code,)).fetchone()
    return dict(row) if row else None


def ticket_status(ticket, when, session_name=''):
    if not ticket:
        return 'unknown'
    if ticket['used_at']:
        return 'already_used'
    if ticket['expires_at'] and ticket['expires_at'] <= when:
        return 'expired'
    if session_name and ticket['session_name'] != session_name:
        return 'wrong_session'
    return 'available'


def log(db, operation, status, code, method, time, session_name=None, race_id=None):
    cursor = db.execute('INSERT INTO events(operation,status,code,method,time,session_name,race_id) VALUES (?,?,?,?,?,?,?)',
                        (operation, status, code, method, time, session_name, race_id))
    return {'id': cursor.lastrowid, 'operation': operation, 'status': status, 'code': code, 'method': method,
            'time': time, 'session_name': session_name, 'race_id': race_id}


def issue(path, code, category='', session_name='', expires_at=None, method='manual'):
    code = ticket_code(code)
    category = field(category, '票种')
    session_name = field(session_name, '场次')
    expires_at = expiry(expires_at)
    when = timestamp()
    with connection(path) as db:
        cursor = db.execute('INSERT OR IGNORE INTO tickets(code,category,session_name,issued_at,expires_at) VALUES (?,?,?,?,?)',
                            (code, category, session_name, when, expires_at))
        status = 'issued' if cursor.rowcount == 1 else 'already_exists'
        event = log(db, 'issue', status, code, method, when)
        return {'status': status, 'ticket': fetch_ticket(db, code), 'event': event}


def lookup(path, code, session_name=''):
    code = ticket_code(code)
    session_name = field(session_name, '当前核销场次')
    with connection(path) as db:
        ticket = fetch_ticket(db, code)
        return {'code': code, 'status': ticket_status(ticket, timestamp(), session_name), 'ticket': ticket}


def scan(path, content, method):
    if method not in ('demo_qr', 'image', 'camera'):
        raise ValueError('无法识别扫码来源。')
    if content is not None and (not isinstance(content, str) or len(content) > 512):
        raise ValueError('二维码内容超过教学平台长度限制。')
    code = content if content and CODE.fullmatch(content) else None
    result = 'decoded' if code else 'invalid_ticket' if content else 'unreadable'
    when = timestamp()
    with connection(path) as db:
        event = log(db, 'scan', result, code, method, when)
        ticket = fetch_ticket(db, code) if code else None
        return {'status': result, 'code': code, 'ticket_status': ticket_status(ticket, when) if code else None,
                'ticket': ticket, 'event': event}


def redeem(path, code, session_name='', method='manual', race_id=None, ready=None):
    code = ticket_code(code)
    session_name = field(session_name, '当前核销场次')
    with connection(path) as db:
        if ready:
            ready.wait(timeout=8)
        db.execute('BEGIN IMMEDIATE')
        when = timestamp()
        cursor = db.execute("""
            UPDATE tickets SET used_at=?
            WHERE code=? AND used_at IS NULL
              AND (expires_at IS NULL OR expires_at>?)
              AND (?='' OR session_name=?)
        """, (when, code, when, session_name, session_name))
        ticket = fetch_ticket(db, code)
        status = 'accepted' if cursor.rowcount == 1 else ticket_status(ticket, when, session_name)
        event = log(db, 'redeem', status, code, method, when, session_name or None, race_id)
        return {'status': status, 'code': code, 'ticket': ticket, 'event': event}


def unused_demo(path):
    # This randomly generated ID has no corresponding registration in the teaching ledger.
    return redeem(path, 'LAB-UNKNOWN-' + secrets.token_hex(8).upper(), method='unknown_demo')


def race(path, attempts):
    if type(attempts) is not int or not 2 <= attempts <= 8:
        raise ValueError('并发请求数须为 2–8 的整数。')
    identifier = secrets.token_hex(12)
    code = 'LAB-RACE-' + identifier.upper()
    issued = issue(path, code, '并发练习票', '并发工位', method='race')
    if issued['status'] != 'issued':
        raise ValueError('练习票号已存在，请重新运行。')
    with connection(path) as db:
        db.execute('INSERT INTO races(id,code,attempts,time) VALUES (?,?,?,?)', (identifier, code, attempts, timestamp()))
    barrier = Barrier(attempts)
    with ThreadPoolExecutor(max_workers=attempts) as pool:
        futures = [pool.submit(redeem, path, code, '并发工位', 'race', identifier, barrier) for _ in range(attempts)]
        results = [future.result() for future in futures]
    return {'id': identifier, 'code': code, 'attempts': attempts, 'results': results,
            'accepted': sum(result['status'] == 'accepted' for result in results),
            'duplicates': sum(result['status'] == 'already_used' for result in results)}


def ledger(path, full=False):
    when = timestamp()
    with connection(path) as db:
        db.execute('BEGIN')
        counts = dict(db.execute('SELECT COUNT(*) AS issued, COUNT(used_at) AS used FROM tickets').fetchone())
        totals = {row['status']: row['amount'] for row in db.execute(
            'SELECT status,COUNT(*) AS amount FROM events GROUP BY status')}
        ordinary = {row['status']: row['amount'] for row in db.execute(
            "SELECT status,COUNT(*) AS amount FROM events WHERE operation='redeem' AND race_id IS NULL GROUP BY status")}
        counts.update(events=sum(totals.values()), unknown=totals.get('unknown', 0))
        rows = db.execute('SELECT * FROM tickets ORDER BY issued_at DESC,code' + ('' if full else ' LIMIT 100'))
        tickets = [{**dict(row), 'status': ticket_status(dict(row), when)} for row in rows]
        rows = db.execute('SELECT * FROM events ORDER BY id DESC' + ('' if full else ' LIMIT 150'))
        events = [dict(row) for row in rows]
        races = [dict(row) for row in db.execute("""
            SELECT r.*,
              COUNT(e.id) AS completed,
              SUM(CASE WHEN e.status='accepted' THEN 1 ELSE 0 END) AS accepted,
              SUM(CASE WHEN e.status='already_used' THEN 1 ELSE 0 END) AS duplicates
            FROM races r LEFT JOIN events e ON r.id=e.race_id
            GROUP BY r.id ORDER BY r.time DESC
        """)]
        for item in races:
            item['passed'] = item['completed'] == item['attempts'] and item['accepted'] == 1 and item['duplicates'] == item['attempts'] - 1
            item['events'] = [dict(row) for row in db.execute(
                'SELECT * FROM events WHERE race_id=? ORDER BY id', (item['id'],))]
    return {'tickets': tickets, 'events': events, 'races': races, 'counts': counts, 'totals': totals, 'ordinary': ordinary,
            'event_version': events[0]['id'] if events else 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    operations = parser.add_subparsers(dest='operation', required=True)
    issue_cmd = operations.add_parser('issue')
    issue_cmd.add_argument('--code', required=True)
    issue_cmd.add_argument('--category', default='')
    issue_cmd.add_argument('--session', default='')
    issue_cmd.add_argument('--expires-at')
    for name in ('lookup', 'redeem'):
        command = operations.add_parser(name)
        command.add_argument('--code', required=True)
        command.add_argument('--session', default='')
    operations.add_parser('list')
    race_cmd = operations.add_parser('race')
    race_cmd.add_argument('--attempts', type=int, default=2)
    args = parser.parse_args()
    try:
        setup(args.db)
        if args.operation == 'issue':
            answer = issue(args.db, args.code, args.category, args.session, args.expires_at)
        elif args.operation == 'list':
            answer = ledger(args.db, full=True)
        elif args.operation == 'race':
            answer = race(args.db, args.attempts)
        elif args.operation == 'redeem':
            answer = redeem(args.db, args.code, args.session)
        else:
            answer = lookup(args.db, args.code, args.session)
        print(json.dumps(answer, ensure_ascii=False, indent=2))
    except (ValueError, sqlite3.Error, OSError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
