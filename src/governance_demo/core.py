"""Local teaching ledger for release reviews and estimated showback, not a security boundary.

Actual runtime admission, throttling and token quotas are enforced by APIM policies.
"""
import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Policy:
    input_per_million: float
    output_per_million: float

    @classmethod
    def from_env(cls):
        return cls(
            input_per_million=float(os.getenv('INPUT_USD_PER_MILLION_TOKENS', '0.25')),
            output_per_million=float(os.getenv('OUTPUT_USD_PER_MILLION_TOKENS', '2.00')),
        )


class Governance:
    def __init__(self, path):
        self.path = str(Path(path))
        self._init()

    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    def _init(self):
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS versions (
                  version TEXT PRIMARY KEY, status TEXT NOT NULL,
                  created_at INTEGER NOT NULL, approved_by TEXT,
                  approved_at INTEGER, retired_at INTEGER);
                CREATE TABLE IF NOT EXISTS events (
                  id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL,
                  kind TEXT NOT NULL, version TEXT, team TEXT, detail TEXT);
                CREATE TABLE IF NOT EXISTS usage (
                  id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL,
                  version TEXT NOT NULL, team TEXT NOT NULL,
                  input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
                  estimated_cost_usd REAL NOT NULL);
            ''')

    def log(self, kind, version='', team='', detail=''):
        with self.connect() as db:
            db.execute('INSERT INTO events(at,kind,version,team,detail) VALUES(?,?,?,?,?)',
                       (int(time.time()), kind, str(version), team, detail))

    def register(self, version):
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO versions VALUES(?, 'pending', ?, NULL, NULL, NULL)",
                       (str(version), int(time.time())))
        self.log('version_registered', version=str(version))

    def approve(self, version, approver):
        if not approver.strip():
            raise ValueError('Reviewer is required')
        with self.connect() as db:
            row = db.execute('SELECT status FROM versions WHERE version=?', (str(version),)).fetchone()
            if row is None or row['status'] != 'pending':
                raise ValueError('Only registered pending versions may be approved')
            db.execute("UPDATE versions SET status='approved', approved_by=?, approved_at=? WHERE version=?",
                       (approver, int(time.time()), str(version)))
        self.log('version_approved', version=str(version), detail=f'reviewer={approver}')

    def retire(self, version):
        with self.connect() as db:
            cur = db.execute("UPDATE versions SET status='retired', retired_at=? WHERE version=? AND status='approved'",
                             (int(time.time()), str(version)))
            if cur.rowcount != 1:
                raise ValueError('Only approved versions can be retired')
        self.log('version_retired', version=str(version))

    def versions(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute('SELECT * FROM versions ORDER BY created_at DESC, version DESC')]

    def usage(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute('''
                SELECT team, version, SUM(input_tokens) input_tokens,
                  SUM(output_tokens) output_tokens, SUM(estimated_cost_usd) estimated_cost_usd
                FROM usage GROUP BY team, version ORDER BY team, version''')]

    def events(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute('SELECT * FROM events ORDER BY id DESC LIMIT 100')]

    def record_usage(self, version, team, input_tokens, output_tokens, policy):
        if input_tokens < 0 or output_tokens < 0:
            raise ValueError('Token counts must be nonnegative')
        cost = (input_tokens * policy.input_per_million + output_tokens * policy.output_per_million) / 1_000_000
        with self.connect() as db:
            db.execute('INSERT INTO usage(at,version,team,input_tokens,output_tokens,estimated_cost_usd) VALUES(?,?,?,?,?,?)',
                       (int(time.time()), str(version), team, input_tokens, output_tokens, cost))
        self.log('usage_recorded', version=version, team=team, detail=f'estimated_usd={cost:.8f}')
        return cost
