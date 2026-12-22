"""Simple role-based login. Users come from env CIVICPULSE_USERS (JSON, e.g. a Streamlit secret) or users.json.
Each user: {"hash": "salt$pbkdf2", "area": "ALL" or an area name}.
Create an entry:  python -m src.auth NAME PASSWORD AREA"""
import hashlib, hmac, json, os, secrets, sys


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(8)
    return salt + '$' + hashlib.pbkdf2_hmac('sha256', pw.encode(), salt.encode(), 200_000).hex()


def load_users():
    env = os.environ.get('CIVICPULSE_USERS')
    if env:
        return json.loads(env)
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'users.json')
    return json.load(open(here)) if os.path.exists(here) else {}


def check(name, pw):
    u = load_users().get(name.strip())
    if not u:
        hash_pw(pw)                                   # similar timing for unknown users
        return None
    salt = u['hash'].split('$')[0]
    ok = hmac.compare_digest(hash_pw(pw, salt), u['hash'])
    return {'name': name.strip(), 'area': u.get('area', 'ALL').upper()} if ok else None


if __name__ == '__main__':
    n, pw, area = sys.argv[1:4]
    print(json.dumps({n: {'hash': hash_pw(pw), 'area': area.upper()}}, indent=2))
