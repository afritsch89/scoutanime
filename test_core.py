import os,sys,tempfile,types,unittest,pathlib,json,sqlite3
# Minimal HTTP adapter for testing core logic when Flask is unavailable.
from jinja2 import Environment
try:import flask
except ImportError:
 flask=types.ModuleType('flask')
 class Flask:
  def __init__(self,*a):pass
  def route(self,*a):return lambda f:f
  get=post=route
  def before_request(self,f):return f
 flask.Flask=Flask;flask.request=None;flask.redirect=lambda x:x;flask.abort=lambda x:None;flask.render_template_string=lambda t,**kw:Environment(autoescape=True).from_string(t).render(**kw)
 sys.modules['flask']=flask
try:import werkzeug.security
except ImportError:
 w=types.ModuleType('werkzeug.security');w.check_password_hash=w.generate_password_hash=lambda *a:None;sys.modules['werkzeug.security']=w
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp); (root/'config').mkdir(); (root/'anime'/'Example'/'Season 01').mkdir(parents=True)
 os.environ.update(CONFIG_DIR=str(root/'config'),LIBRARY=str(root/'anime'),SCOUT_PASSWORD='test')
 import app
 p=root/'anime'/'Example'/'Season 01'/'Example - S01E01.mkv';p.write_bytes(b'example')
 app.probe=lambda p:[{'codec_type':'audio','tags':{'language':'eng'},'disposition':{'default':0}}]
 app.scan();assert app.STATUS['state']=='Scan complete',app.STATUS
 assert app.STATUS['done']==1
 with app.db() as c:r=c.execute('select * from media').fetchone();assert r['show']=='Example' and r['episode']==1;assert c.execute('select count(*) from jobs').fetchone()[0]==1
 app.scan();assert app.STATUS['skipped']==1
 html=Environment(autoescape=True).from_string(app.TEMPLATE).render(groups={'Example':{1:[(r,False,False,True,True)]}},jobs=[],has_english=lambda r:1,counts={},status='Idle',cats=app.CATS,token='test',q='',mode='all',total=1,logs=[])
 assert 'Example' in html and 'English audio 1/1' in html and 'Season 1' in html
 print('PASS: scan, SQLite insert, incremental skip, job history, grouped template rendering')

# Persistent settings and backend write guard; no media mutation needed.
from unittest.mock import patch
with tempfile.TemporaryDirectory() as tmp:
 app.DB=pathlib.Path(tmp)/'access.db'
 with app.db() as c:
  c.execute('CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
  c.execute("INSERT INTO settings VALUES('access','ro')")
 assert app.access_mode()=='ro'
 try:app.require_rw(pathlib.Path(tmp));raise AssertionError('RO bypass')
 except ValueError:pass
 with app.db() as c:c.execute("UPDATE settings SET value='rw' WHERE key='access'")
 assert app.access_mode()=='rw'
 with patch.object(app,'writable',return_value=False):
  try:app.require_rw(pathlib.Path(tmp));raise AssertionError('mount bypass')
  except ValueError:pass
 with patch.object(app,'writable',return_value=True):app.require_rw(pathlib.Path(tmp))
 print('PASS: persistent access state and backend write guards')
