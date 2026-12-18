"""Account admin CLI for a LibreCrawl server.

There is no admin UI, so approving accounts and changing tiers happens here
rather than through hand-written SQL against data/users.db.

    python manage.py users
    python manage.py approve <username> [--tier user]
    python manage.py set-tier <username> <guest|user|extra|admin>
    python manage.py create-api-key "<name>" --owner <username>
    python manage.py revoke-api-key "<name>"
    python manage.py api-keys

In Docker, run it inside the container:

    docker compose exec librecrawl python manage.py users
"""
import argparse
import sys

from dotenv import load_dotenv

load_dotenv()

from src import auth_db  # noqa: E402
from src import api_keys  # noqa: E402

TIERS = ('guest', 'user', 'extra', 'admin')


def _find(cursor, username):
    cursor.execute('SELECT id, username, verified, tier FROM users WHERE username = ?', (username,))
    user = cursor.fetchone()
    if not user:
        sys.exit(f"no account named '{username}' (see: python manage.py users)")
    return user


def cmd_users(args):
    with auth_db.get_db() as conn:
        rows = conn.execute(
            'SELECT id, username, email, verified, tier, created_at, last_login '
            'FROM users ORDER BY id').fetchall()
    if not rows:
        print('no accounts')
        return
    print(f'{"id":>4} {"username":<22} {"email":<32} {"verified":<9} {"tier":<6} {"last login":<19}')
    for row in rows:
        print(f'{row["id"]:>4} {row["username"][:22]:<22} {row["email"][:32]:<32} '
              f'{"yes" if row["verified"] else "no":<9} {(row["tier"] or "guest"):<6} '
              f'{(row["last_login"] or "never")[:19]:<19}')


def cmd_approve(args):
    with auth_db.get_db() as conn:
        cursor = conn.cursor()
        user = _find(cursor, args.username)
        cursor.execute('UPDATE users SET verified = 1, tier = ? WHERE id = ?', (args.tier, user['id']))
    print(f"approved '{args.username}' with tier {args.tier}")


def cmd_set_tier(args):
    with auth_db.get_db() as conn:
        cursor = conn.cursor()
        user = _find(cursor, args.username)
        cursor.execute('UPDATE users SET tier = ? WHERE id = ?', (args.tier, user['id']))
    note = '' if user['verified'] else " (account is still unverified: use 'approve' to let it log in)"
    print(f"'{args.username}' is now tier {args.tier}{note}")


# Marketwake: read-only API keys for other tools (see src/api_keys.py)
def cmd_create_api_key(args):
    with auth_db.get_db() as conn:
        owner = _find(conn.cursor(), args.owner)
    if not owner['verified']:
        sys.exit(f"'{args.owner}' is not verified, so a key owned by it would not work")
    try:
        key = api_keys.create_key(args.name, owner['id'])
    except ValueError as e:
        sys.exit(str(e))
    print(f"created key '{args.name}', acting as '{args.owner}' (tier {owner['tier'] or 'guest'})")
    print('copy it now; it is not stored and cannot be shown again:')
    print(key)


def cmd_revoke_api_key(args):
    count = api_keys.revoke_key(args.name)
    if not count:
        sys.exit(f"no active key named '{args.name}' (see: python manage.py api-keys)")
    print(f"revoked key '{args.name}'")


def cmd_api_keys(args):
    keys = api_keys.list_keys()
    if not keys:
        print('no API keys')
        return
    print(f'{"name":<24} {"owner":<16} {"created":<19} {"last used":<19} {"status":<8}')
    for k in keys:
        status = 'revoked' if k['revoked_at'] else 'active'
        print(f'{k["name"][:24]:<24} {(k["owner"] or "?")[:16]:<16} {str(k["created_at"])[:19]:<19} '
              f'{str(k["last_used_at"] or "never")[:19]:<19} {status:<8}')


def main(argv=None):
    parser = argparse.ArgumentParser(description='LibreCrawl account admin')
    sub = parser.add_subparsers(dest='command', required=True)

    sub.add_parser('users', help='list accounts').set_defaults(func=cmd_users)

    approve = sub.add_parser('approve', help='verify an account so it can log in')
    approve.add_argument('username')
    approve.add_argument('--tier', choices=TIERS, default='user',
                         help='tier to give the account (default: user)')
    approve.set_defaults(func=cmd_approve)

    set_tier = sub.add_parser('set-tier', help="change an account's tier")
    set_tier.add_argument('username')
    set_tier.add_argument('tier', choices=TIERS)
    set_tier.set_defaults(func=cmd_set_tier)

    create_key = sub.add_parser('create-api-key', help='create a read-only API key for another tool')
    create_key.add_argument('name', help='what the key is for, for example "MW AEO app"')
    create_key.add_argument('--owner', required=True, help='the account the key acts as')
    create_key.set_defaults(func=cmd_create_api_key)

    revoke_key = sub.add_parser('revoke-api-key', help='revoke an API key by name')
    revoke_key.add_argument('name')
    revoke_key.set_defaults(func=cmd_revoke_api_key)

    sub.add_parser('api-keys', help='list API keys').set_defaults(func=cmd_api_keys)

    args = parser.parse_args(argv)
    auth_db.init_db()
    api_keys.init_table()
    args.func(args)


if __name__ == '__main__':
    main()
