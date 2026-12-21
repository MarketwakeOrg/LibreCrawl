"""Marketwake: read-only API keys for other tools (the MW AEO app, Claude skills).

A key acts as the account that owns it, for one request at a time, and only on
the read-only routes in READ_ONLY_ENDPOINTS. Only a SHA-256 hash of each key is
stored; the key itself is printed once, by `python manage.py create-api-key`.
"""
import hashlib
import secrets

from src import auth_db

KEY_PREFIX = 'lck_'

# Flask endpoint names (the view function names in main.py) a key may call.
# All read crawls from the database only, so a keyed request never creates
# a crawler instance. Compare and exports wait: both can fall back to the
# crawl held in a browser session's crawler.
READ_ONLY_ENDPOINTS = frozenset({
    'list_crawls',
    'get_crawl',
    'crawl_stats',
    'audit_data',  # Marketwake: the technical SEO audit plugin's data
})


def _hash(raw_key):
    return hashlib.sha256(raw_key.encode('utf-8')).hexdigest()


def init_table():
    with auth_db.get_db() as conn:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS api_keys (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                key_hash TEXT NOT NULL UNIQUE,
                owner_user_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_used_at TIMESTAMP,
                revoked_at TIMESTAMP,
                FOREIGN KEY (owner_user_id) REFERENCES users(id)
            )
        ''')


def create_key(name, owner_user_id):
    """Create a key and return it. The caller shows it once; it is not stored."""
    name = (name or '').strip()
    if not name:
        raise ValueError('a key needs a name')
    init_table()
    with auth_db.get_db() as conn:
        taken = conn.execute(
            'SELECT 1 FROM api_keys WHERE name = ? AND revoked_at IS NULL', (name,)).fetchone()
        if taken:
            raise ValueError(f"an active key named '{name}' already exists")
        raw_key = KEY_PREFIX + secrets.token_urlsafe(32)
        conn.execute('INSERT INTO api_keys (name, key_hash, owner_user_id) VALUES (?, ?, ?)',
                     (name, _hash(raw_key), owner_user_id))
    return raw_key


def revoke_key(name):
    """Revoke every active key with this name. Returns how many were revoked."""
    init_table()
    with auth_db.get_db() as conn:
        cursor = conn.execute(
            'UPDATE api_keys SET revoked_at = CURRENT_TIMESTAMP '
            'WHERE name = ? AND revoked_at IS NULL', (name,))
        return cursor.rowcount


def list_keys():
    init_table()
    with auth_db.get_db() as conn:
        rows = conn.execute('''
            SELECT k.id, k.name, u.username AS owner, k.created_at, k.last_used_at, k.revoked_at
            FROM api_keys k LEFT JOIN users u ON u.id = k.owner_user_id
            ORDER BY k.id
        ''').fetchall()
    return [dict(row) for row in rows]


def identity_for_key(raw_key):
    """The identity a key acts as, or None for an unknown, revoked or orphaned key.

    Returns {'key_id', 'key_name', 'user_id', 'tier'}. The owner must still
    exist and be verified, and acts with their current tier.
    """
    raw_key = (raw_key or '').strip()
    if not raw_key.startswith(KEY_PREFIX):
        return None
    try:
        with auth_db.get_db() as conn:
            row = conn.execute('''
                SELECT k.id, k.name, u.id AS user_id, u.verified, u.tier
                FROM api_keys k JOIN users u ON u.id = k.owner_user_id
                WHERE k.key_hash = ? AND k.revoked_at IS NULL
            ''', (_hash(raw_key),)).fetchone()
            if not row or not row['verified']:
                return None
            conn.execute('UPDATE api_keys SET last_used_at = CURRENT_TIMESTAMP WHERE id = ?',
                         (row['id'],))
    except Exception as e:
        print(f'API key lookup failed: {e}')
        return None
    return {
        'key_id': row['id'],
        'key_name': row['name'],
        'user_id': row['user_id'],
        'tier': row['tier'] or 'guest',
    }


def bearer_token(authorization_header):
    """The token from an 'Authorization: Bearer <token>' header, else None."""
    if not authorization_header:
        return None
    scheme, _, token = authorization_header.partition(' ')
    if scheme.lower() != 'bearer' or not token.strip():
        return None
    return token.strip()
