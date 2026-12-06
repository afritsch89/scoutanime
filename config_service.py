"""Persistent configuration and database-only maintenance."""
import hashlib, hmac, secrets, sqlite3, time, pathlib, os

LIBRARY_TABLES=('media','metadata','assignments','health','jobs','log','overrides','folder_journal','work_queue')
def hash_password(password):
 salt=secrets.token_hex(16)
 return salt+':'+hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()
def verify_password(password,stored):
 try:
  salt,digest=stored.split(':',1)
  return hmac.compare_digest(digest,hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex())
 except (ValueError,AttributeError):return False

def get_setting(conn,key,default=None):
 row=conn.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
 return row[0] if row else default

def put(conn,key,value):conn.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(key,value))

def initialize(conn,user,password):
 if not get_setting(conn,'admin_hash') and not get_setting(conn,'setup_token'):
  if password:
   put(conn,'admin_user',user);put(conn,'admin_hash',hash_password(password))
  else:put(conn,'setup_token',secrets.token_urlsafe(24))

def reset(conn,factory=False):
 # Explicit database tables only; no media filesystem access.
 for table in LIBRARY_TABLES:conn.execute('DELETE FROM '+table)
 if factory:
  conn.execute('DELETE FROM settings')
  put(conn,'setup_token',secrets.token_urlsafe(24))
 put(conn,'access','ro');put(conn,'csrf',secrets.token_hex(32))

def backup(db_path,folder,retention=7):
 folder.mkdir(mode=0o700,parents=True,exist_ok=True)
 dest=folder/('scout-'+time.strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)+'.db')
 tmp=dest.with_suffix('.tmp')
 try:
  with sqlite3.connect(db_path) as source, sqlite3.connect(tmp) as target:
   source.backup(target)
   if target.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('Backup integrity check failed')
  os.chmod(tmp,0o600);tmp.replace(dest)
 finally:
  if tmp.exists():tmp.unlink()
 for old in sorted(folder.glob('scout-*.db'),key=lambda p:p.stat().st_mtime,reverse=True)[retention:]:old.unlink()
 return dest
