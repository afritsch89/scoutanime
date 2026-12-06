"""Regression tests for offline normalization, journal recovery and persistent queue."""
import os,sys,tempfile,types,pathlib,json,time,sqlite3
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
 flask.send_from_directory=lambda *a:None;sys.modules['flask']=flask
try:import werkzeug.security
except ImportError:
 w=types.ModuleType('werkzeug.security');w.check_password_hash=w.generate_password_hash=lambda *a:None;sys.modules['werkzeug.security']=w
with tempfile.TemporaryDirectory() as temp:
 root=pathlib.Path(temp);(root/'config').mkdir();(root/'anime').mkdir()
 os.environ.update(CONFIG_DIR=str(root/'config'),LIBRARY=str(root/'anime'),SCOUT_PASSWORD='test')
 import app,normalization as norm
 for raw,n in [('S1',1),('S01',1),('Season1',1),('Season 01',1),('season_02',2),('Saison 2',2),('Staffel 3',3),('Temporada 4',4),('Stagione 5',5),('Сезон 6',6),('第2期',2),('Specials',0),('00',0)]:assert norm.season_number(raw)==n,(raw,n)
 for raw in ('OVA','Part 2','Extras','2023','Some Show'):assert norm.season_number(raw) is None
 assert norm.season_name(0)=='season 00' and norm.season_name(1)=='season 01'
 p=app.ROOT/'Ecchi'/'Example'/'Saison 2'/'Example - 03.mkv';p.parent.mkdir(parents=True);p.write_bytes(b'example');side=p.with_suffix('.eng.srt');side.write_text('subtitle')
 app.probe=lambda p:[{'codec_type':'video'}];app.scan()
 with app.db() as c:
  r=c.execute('SELECT * FROM media').fetchone();assert (r['show'],r['season'],r['episode'])==('Example',2,3);assert norm.filename_issue(r)
  c.execute('INSERT INTO assignments VALUES(?,?,?)',(str(p),2,3))
 plans=app.folder_plan();assert len(plans)==1 and plans[0]['dst'].endswith('/season 02') and not plans[0]['problem']
 try:app.folder_move(plans[0]['src'],plans[0]['dst']);raise AssertionError('Safe Mode bypass')
 except ValueError:pass
 dst=pathlib.Path(plans[0]['dst']);dst.mkdir();assert app.folder_plan()[0]['problem'];dst.rmdir()
 with app.db() as c:c.execute("UPDATE settings SET value='rw' WHERE key='access'")
 old=p.parent;fingerprint=norm.folder_identity(old);jid=app.folder_move(old,dst);assert not old.exists() and (dst/p.name).read_bytes()==b'example' and (dst/side.name).read_text()=='subtitle';assert norm.folder_identity(dst)==fingerprint
 with app.db() as c:
  for table in ('media','assignments','health'):assert c.execute('SELECT path FROM '+table).fetchone()[0]==str(dst/p.name)
  assert c.execute('SELECT state FROM folder_journal WHERE id=?',(jid,)).fetchone()[0]=='done'
 assert app.folder_plan()==[]
 # Rollback route with a real request context where available; core operation is same in both environments.
 if hasattr(app.app,'test_request_context'):
  with app.app.test_request_context('/cleanup/undo',method='POST',data={'id':jid}):assert app.cleanup_undo()=='Folder rename reversed'
 else:
  from unittest.mock import patch
  with patch.object(app,'request',types.SimpleNamespace(form={'id':str(jid)})):assert app.cleanup_undo()=='Folder rename reversed'
 assert p.exists() and side.exists() and not dst.exists()
 # Simulate a crash after physical rename but before the DB transaction.
 with app.db() as c:crash=c.execute("INSERT INTO folder_journal(src,dst,state,created,detail) VALUES(?,?,'pending',?,?)",(str(old),str(dst),time.time(),norm.folder_identity(old))).lastrowid
 norm.rename_noreplace(old,dst)
 from unittest.mock import patch
 if hasattr(app.app,'test_request_context'):
  with app.app.test_request_context('/cleanup/reconcile',method='POST',data={'id':crash}):assert app.cleanup_reconcile()=='Database reconciled; no media writes performed'
 else:
  with patch.object(app,'request',types.SimpleNamespace(form={'id':str(crash)})):assert app.cleanup_reconcile()=='Database reconciled; no media writes performed'
 with app.db() as c:
  row=c.execute('SELECT * FROM media').fetchone();assert row['path']==str(dst/p.name)
  plan,_,blocked=app.build_plan([row],'scan','Ecchi','Example','quick','cpu');assert not blocked
  q=c.execute("INSERT INTO work_queue(plan,state,created) VALUES(?,'queued',?)",(json.dumps(plan),time.time())).lastrowid
 assert app.dispatch_next()
 with app.db() as c:assert c.execute('SELECT state FROM work_queue WHERE id=?',(q,)).fetchone()[0]=='completed'
 # Stale plan with changed source must fail before execution.
 (dst/side.name).unlink() # synthetic fixture only: individual file moves intentionally block sidecars
 with app.db() as c:
  row=c.execute('SELECT * FROM media').fetchone();plan,_,blocked=app.build_plan([row],'move','Ecchi','Example','quick','cpu');assert not blocked
  q=c.execute("INSERT INTO work_queue(plan,state,created) VALUES(?,'queued',?)",(json.dumps(plan),time.time())).lastrowid
 (dst/p.name).write_bytes(b'changed')
 assert app.dispatch_next()
 with app.db() as c:assert c.execute('SELECT state FROM work_queue WHERE id=?',(q,)).fetchone()[0]=='failed'
 assert (dst/p.name).read_bytes()==b'changed'
 html=Environment(autoescape=True).from_string(app.CLEANUP_HTML).render(plans=[],history=[],access='ro',mount_rw=True,token='x')
 assert 'season 00' in html and 'Apply selected folder changes' in html
 print('PASS: multilingual lowercase season names, conflict blocking, Safe Mode, directory rename, sidecar preservation, database paths, rollback, interrupted rename reconciliation, queue dispatch, stale plan rejection and cleanup rendering')
