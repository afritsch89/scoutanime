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
 html=Environment(autoescape=True).from_string(app.TEMPLATE).render(groups={'Unclassified':{'Example':{1:[(r,False,False,True,True)]}}},category_of=lambda p:'Unclassified',category_paths={},view='category',jobs=[],has_english=lambda r:1,counts={},status='Idle',cats=app.CATS,token='test',q='',mode='all',total=1,logs=[])
 assert 'Example' in html and 'English audio 1/1' in html and 'season 01' in html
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
  c.executescript('''CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL); CREATE TABLE media(path TEXT PRIMARY KEY,size INTEGER,mtime INTEGER,sha TEXT,tracks TEXT,show TEXT,season INTEGER,episode INTEGER,error TEXT); CREATE TABLE jobs(id INTEGER PRIMARY KEY, started REAL, ended REAL, state TEXT, done INTEGER, total INTEGER, errors INTEGER); CREATE TABLE assignments(path TEXT PRIMARY KEY,season INTEGER,episode INTEGER); CREATE TABLE health(path TEXT PRIMARY KEY,size INTEGER,mtime INTEGER,level TEXT,result TEXT,detail TEXT); CREATE TABLE log(ts TEXT DEFAULT CURRENT_TIMESTAMP,action TEXT,detail TEXT);''')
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

with tempfile.TemporaryDirectory() as tmp:
 from unittest.mock import patch
 from types import SimpleNamespace
 root=pathlib.Path(tmp);app.ROOT=root/'anime';app.ROOT.mkdir();app.DB=root/'categories.db'
 with app.db() as c:
  c.executescript('''CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL); CREATE TABLE media(path TEXT PRIMARY KEY,size INTEGER,mtime INTEGER,sha TEXT,tracks TEXT,show TEXT,season INTEGER,episode INTEGER,error TEXT); CREATE TABLE assignments(path TEXT PRIMARY KEY,season INTEGER,episode INTEGER); CREATE TABLE log(ts TEXT DEFAULT CURRENT_TIMESTAMP,action TEXT,detail TEXT);''')
  for cat,filename,season,ep in [('Ecchi','special.mkv',0,1),('Ecchi','ep10.mkv',None,None),('Ecchi','ep2.mkv',None,None),('Family','ep1.mkv',1,1)]:
   path=str(app.ROOT/cat/'Example'/filename)
   c.execute('INSERT INTO media VALUES(?,?,?,?,?,?,?,?,?)',(path,1,1,'','[]','Example',season,ep,''))
 with app.db() as c:rows=c.execute('SELECT * FROM media').fetchall()
 groups=app.group_library([(r,False,False,False,False) for r in rows],app.categories())
 assert list(groups['Ecchi']['Example'])==[0,None]
 assert len(groups['Family']['Example'][1])==1
 assert groups['Ecchi']['Example'][None][0][0]['path'].endswith('ep2.mkv')
 html=Environment(autoescape=True).from_string(app.TEMPLATE).render(groups=groups,category_of=app.category_of,category_paths={},view='category',jobs=[],has_english=lambda r:0,counts={},status='Idle',cats=app.CATS,token='test',q='',mode='all',total=4,logs=[])
 assert 'season 00 — Specials' in html and 'S00E01' in html and 'data-assigned hidden' in html and 'Unassigned' in html
 assert '<option selected>Ecchi</option>' in html and '<option selected>Family</option>' in html
 class Form(dict):
  def getlist(self,key):return self[key]
 path=str(app.ROOT/'Ecchi'/'Example'/'ep2.mkv')
 with patch.object(app,'request',SimpleNamespace(form=Form(season='0',episode='1',paths=[path],show='Example'))):
  assert app.assign()[1]==400
 with patch.object(app,'request',SimpleNamespace(form=Form(season='0',episode='2',paths=[path],show='Example'))),patch.object(app,'redirect',lambda x:x):
  assert app.assign()=='/'
 with app.db() as c:assert tuple(c.execute('SELECT season,episode FROM media WHERE path=?',(path,)).fetchone())==(0,2)
 assert app.parse(app.ROOT/'Ecchi'/'Example'/'Season 01'/'[Group]Example_-_02_-_Title.mkv')==('Example',1,2)
 print('PASS: category isolation, numeric ordering, specials, hidden assigned files, category defaults, assignment collision prevention, underscore parser')

with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);app.ROOT=root/'anime';app.ROOT.mkdir();app.DB=root/'bulk.db'
 with app.db() as c:
  c.executescript('''CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL); CREATE TABLE media(path TEXT PRIMARY KEY,size INTEGER,mtime INTEGER,sha TEXT,tracks TEXT,show TEXT,season INTEGER,episode INTEGER,error TEXT); CREATE TABLE assignments(path TEXT PRIMARY KEY,season INTEGER,episode INTEGER); CREATE TABLE health(path TEXT PRIMARY KEY,size INTEGER,mtime INTEGER,level TEXT,result TEXT,detail TEXT); CREATE TABLE log(ts TEXT DEFAULT CURRENT_TIMESTAMP,action TEXT,detail TEXT);''')
  c.execute("INSERT INTO settings VALUES('access','ro')")
  for cat,season,ep in [('Ecchi',0,1),('Ecchi',1,1),('Family',1,1)]:
   p=app.ROOT/cat/'Example'/f'raw-{season}-{ep}.mkv';p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'example');st=p.stat()
   c.execute('INSERT INTO media VALUES(?,?,?,?,?,?,?,?,?)',(str(p),st.st_size,st.st_mtime_ns,'hash','[]','Example',season,ep,''))
 rows=app.bulk_rows(Form(category='Ecchi',show='Example',scope='show'));assert len(rows)==2
 assert len(app.bulk_rows(Form(category='Ecchi',show='Example',scope='season:0')))==1
 plan,lines,blocked=app.build_plan(rows,'move','Ecchi','Example','quick','cpu');assert len(plan['actions'])==2 and not blocked
 assert app.validate_plan(app.read_plan(app.sign_plan(plan)))
 try:app.read_plan(app.sign_plan(plan)+'x');raise AssertionError('signature bypass')
 except ValueError:pass
 try:app.apply_one(rows[0],plan);raise AssertionError('RO bypass')
 except ValueError:pass
 dest=pathlib.Path(plan['actions'][0]['dest']);dest.parent.mkdir(parents=True);dest.write_bytes(b'existing')
 assert app.build_plan(rows,'move','Ecchi','Example','quick','cpu')[2]==1
 try:app.validate_plan(plan);raise AssertionError('stale collision bypass')
 except ValueError:pass
 assert dest.read_bytes()==b'existing';dest.unlink()
 with app.db() as c:c.execute("UPDATE settings SET value='rw' WHERE key='access'")
 app.apply_one(rows[0],plan);assert dest.read_bytes()==b'example' and not pathlib.Path(rows[0]['path']).exists()
 with app.db() as c:assert c.execute('SELECT 1 FROM media WHERE path=?',(str(dest),)).fetchone()
 groups=app.group_library([(r,False,False,False,False) for r in rows],app.CATS)
 args=dict(groups=groups,category_of=app.category_of,category_paths={},view='category',jobs=[],has_english=lambda r:0,counts={},status='Idle',cats=app.CATS,token='test',q='',mode='all',total=2,logs=[],show_url=lambda c,n:'/show?example')
 html=Environment(autoescape=True).from_string(app.TEMPLATE).render(**args,detail=True,screen='show')
 assert 'id=bulk-form' in html and 'season 00 — Specials' in html and 'notice-apply' in html
 html=Environment(autoescape=True).from_string(app.TEMPLATE).render(**args,detail=False,screen='library')
 assert 'id=bulk-form' not in html and '/show?example' in html and 'Approve move' not in html
 print('PASS: scoped bulk selection, signed preview, RO enforcement, stale collision rejection, actual safe rename, show/library templates')
