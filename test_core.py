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
 flask.send_from_directory=lambda *a:None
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

with tempfile.TemporaryDirectory() as tmp:
 import subprocess, shutil
 root=pathlib.Path(tmp); app.ROOT=root/'anime'; app.ROOT.mkdir(); app.DB=root/'new.db'
 with app.db() as c:
  c.executescript('''CREATE TABLE media(path TEXT PRIMARY KEY,size INTEGER,mtime INTEGER,sha TEXT,tracks TEXT,show TEXT,season INTEGER,episode INTEGER,error TEXT); CREATE TABLE jobs(id INTEGER PRIMARY KEY, started REAL, ended REAL, state TEXT, done INTEGER, total INTEGER, errors INTEGER); CREATE TABLE assignments(path TEXT PRIMARY KEY,season INTEGER,episode INTEGER); CREATE TABLE health(path TEXT PRIMARY KEY,size INTEGER,mtime INTEGER,level TEXT,result TEXT,detail TEXT); CREATE TABLE log(ts TEXT DEFAULT CURRENT_TIMESTAMP,action TEXT,detail TEXT);''')
 p=app.ROOT/'A'/'Season 01'/'A - 01v2.mkv';p.parent.mkdir(parents=True);p.write_bytes(b'a')
 q=app.ROOT/'B'/'B - S01E01.mkv';q.parent.mkdir();q.write_bytes(b'b')
 app.scan();assert app.STATUS['done']==2,app.STATUS
 with app.db() as c:c.execute('INSERT INTO assignments VALUES(?,?,?)',(str(p),3,4))
 app.scan(target=p,force=True);assert app.STATUS['done']==1,app.STATUS
 with app.db() as c:
  assert c.execute('SELECT count(*) FROM media').fetchone()[0]==2
  assert tuple(c.execute('SELECT season,episode FROM media WHERE path=?',(str(p),)).fetchone())==(3,4)
 try:app.safe(root/'outside');raise AssertionError('scope escape')
 except ValueError:pass
 print('PASS: targeted scan, scope isolation, forced refresh, assignment preservation, path restriction')
 if shutil.which('ffmpeg') and shutil.which('ffprobe'):
  media=root/'valid.mkv';subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=blue:s=64x64:r=10','-t','1','-c:v','mpeg4',str(media)],check=True)
  assert app.verify(media,'quick')[0]=='Header passed',app.verify(media,'quick')
  assert app.verify(media,'standard')[0]=='Sampled',app.verify(media,'standard')
  assert app.verify(media,'deep')[0]=='Decoded',app.verify(media,'deep')
  p.write_bytes(b'');assert app.verify(p,'quick')[0]=='Failed'
  print('PASS: real FFmpeg quick, sample, full decode and empty file detection')
