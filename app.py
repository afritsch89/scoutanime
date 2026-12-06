import hmac, base64, secrets, os, sqlite3, hashlib, json, re, subprocess, threading, time, pathlib, urllib.request, urllib.parse
from flask import Flask, request, redirect, render_template_string, abort, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash
from functools import wraps
app=Flask(__name__)
ROOT=pathlib.Path(os.getenv('LIBRARY','/anime')).resolve(); DATA=pathlib.Path(os.getenv('CONFIG_DIR','/config')); DATA.mkdir(exist_ok=True)
DB=DATA/'scout.db'; LOCK=threading.Lock(); STATUS={'state':'Idle','phase':'idle','done':0,'total':0}; CANCEL=threading.Event(); PAUSE=threading.Event()
CATS=['Kids','Family','Teen','Mature','Ecchi','Adult','Unclassified']
EXT={'.mkv','.mp4','.avi','.m4v','.webm','.mov','.ts'}
def db():
 c=sqlite3.connect(DB,timeout=30); c.row_factory=sqlite3.Row; return c
with db() as c:
 c.executescript('''CREATE TABLE IF NOT EXISTS media(path TEXT PRIMARY KEY,size INTEGER,mtime INTEGER,sha TEXT,tracks TEXT,show TEXT,season INTEGER,episode INTEGER,error TEXT); CREATE TABLE IF NOT EXISTS log(ts TEXT DEFAULT CURRENT_TIMESTAMP, action TEXT, detail TEXT); CREATE TABLE IF NOT EXISTS overrides(show TEXT PRIMARY KEY,title TEXT,category TEXT);''')
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, started REAL, ended REAL, state TEXT, done INTEGER, total INTEGER, errors INTEGER)')
 c.execute("UPDATE jobs SET state='Interrupted',ended=? WHERE ended IS NULL",(time.time(),))
PASSWORD=os.getenv('SCOUT_PASSWORD',''); USER=os.getenv('SCOUT_USER','admin')
if not PASSWORD: raise RuntimeError('Set SCOUT_PASSWORD before starting')
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
 c.execute("INSERT OR IGNORE INTO settings VALUES('access','ro')")
 c.execute("INSERT OR IGNORE INTO settings VALUES('csrf',?)",(secrets.token_hex(32),))
 SECRET=c.execute("SELECT value FROM settings WHERE key='csrf'").fetchone()[0]
with db() as c:
 c.executescript("""CREATE TABLE IF NOT EXISTS metadata(show TEXT PRIMARY KEY, payload TEXT NOT NULL); CREATE TABLE IF NOT EXISTS assignments(path TEXT PRIMARY KEY, season INTEGER NOT NULL, episode INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS health(path TEXT PRIMARY KEY, size INTEGER, mtime INTEGER, level TEXT, result TEXT, detail TEXT);""")
def access_mode():
 with db() as c:return c.execute("SELECT value FROM settings WHERE key='access'").fetchone()[0]
def writable(p=ROOT):
 try:return p.exists() and not (os.statvfs(p).f_flag & os.ST_RDONLY) and os.access(p,os.W_OK)
 except OSError:return False
def require_rw(p):
 if access_mode()!='rw':raise ValueError('Library is in RO mode; enable RW first')
 if not writable(ROOT) or not writable(p):raise ValueError('Filesystem is read-only or permissions deny writing')
@app.post('/access')
def change_access():
 if not LOCK.acquire(False):return 'Job active; try again after completion',409
 try:
  mode=request.form.get('mode')
  if mode not in ('ro','rw'):return 'Invalid access mode',400
  if mode=='rw' and (request.form.get('confirm')!='yes' or not writable()):return 'RW requires confirmation and a writable mount',400
  with db() as c:
   c.execute("UPDATE settings SET value=? WHERE key='access'",(mode,))
   c.execute('INSERT INTO log(action,detail) VALUES(?,?)',('access-mode',mode))
  return redirect('/')
 finally:LOCK.release()
@app.before_request
def auth():
 a=request.authorization
 if not a or a.username!=USER or not __import__('hmac').compare_digest(a.password,PASSWORD): return ('Authentication required',401,{'WWW-Authenticate':'Basic realm="ScoutAnime"'})
 if request.method=='POST' and request.form.get('token')!=SECRET: abort(403)
def safe(p):
 p=pathlib.Path(p).resolve(); p.relative_to(ROOT); return p
def audit(action,detail):
 with db() as c:c.execute('INSERT INTO log(action,detail) VALUES(?,?)',(action,detail))
def probe(p):
 return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(p)],timeout=120))['streams']
def english(t):return t.get('tags',{}).get('language','').lower() in ('eng','en','en-us','en-gb')
def main(t):return not re.search(r'commentary|director|signs|songs|forced',t.get('tags',{}).get('title',''),re.I) and not t.get('disposition',{}).get('comment',0)
def categories():
 with db() as c:
  row=c.execute("SELECT value FROM settings WHERE key='categories'").fetchone()
 return json.loads(row[0]) if row else CATS

def category_of(path, cats=None):
 cats=categories() if cats is None else cats
 try: parts=pathlib.Path(path).relative_to(ROOT).parts
 except ValueError:return 'Unclassified'
 return next((x for x in cats if len(parts)>1 and x.casefold()==parts[0].casefold()),'Unclassified')

def natural(value):
 return [(0,int(x)) if x.isdigit() else (1,x.casefold()) for x in re.split(r'(\d+)',str(value))]

def group_library(items,cats):
 result={}
 for item in items:
  r=item[0]; cat=category_of(r['path'],cats); name=r['show'] or '(Unidentified)'
  result.setdefault(cat,{}).setdefault(name,{}).setdefault(r['season'] if r['episode'] is not None else None,[]).append(item)
 for shows in result.values():
  for name,seasons in shows.items():
   shows[name]={n:sorted(seasons[n],key=lambda x:(x[0]['episode'] is None,x[0]['episode'] or 0,natural(x[0]['path']))) for n in sorted(seasons,key=lambda n:(n is None,n or 0))}
 return {cat:result[cat] for cat in cats if cat in result}

@app.post('/categories')
def save_categories():
 if not LOCK.acquire(False):return 'Job active',409
 try:
  cats=[x.strip() for x in request.form.get('categories','').split(',') if x.strip()]
  if not cats or len(cats)>50 or len({x.casefold() for x in cats})!=len(cats) or any(len(x)>80 or x.startswith(('.', '_')) or '/' in x or chr(92) in x or chr(0) in x for x in cats):return 'Invalid categories',400
  cats=[x for x in cats if x.casefold()!='unclassified']+['Unclassified']
  with db() as c:c.execute("INSERT OR REPLACE INTO settings VALUES('categories',?)",(json.dumps(cats),))
  return redirect('/')
 finally:LOCK.release()

def parse(p):
 parts=list(p.relative_to(ROOT).parts); parents=[x for x in parts[:-1] if x.casefold() not in {c.casefold() for c in categories()} and not re.fullmatch(r'Season\s*\d+|S\d+|Specials|\d{1,2}',x,re.I)]
 m=re.search(r'\bS(\d+)E(\d+)\b',p.stem,re.I)
 if m and not re.search(r'S\d+E\d+(?:E\d+|-E?\d+)',p.stem,re.I):return (parents[0] if parents else p.stem[:m.start()].strip(' -._'),int(m[1]),int(m[2]))
 name=parents[0] if parents else ''
 if re.search(r'S\d+E\d+(?:E\d+|-E?\d+)',p.stem,re.I):return name,None,None
 m=re.search(r'(?<!\d)(\d{1,3})x(\d{1,4})(?!\d)',p.stem,re.I)
 if m:return name,int(m[1]),int(m[2])
 season=next((int(m[1]) for part in reversed(parts[:-1]) if (m:=re.fullmatch(r'(?:Season\s*|S)?(\d{1,3})',part,re.I))),None)
 if season is None and any(x.casefold()=='specials' for x in parts[:-1]):season=0
 m=re.search(r'(?:^|[ _]-[ _])(\d{1,4})(?:v\d+)?(?:[ _]|$|\[)',p.stem,re.I)
 return name,season,int(m[1]) if m else None
def scan(reserved=False,target=None,force=False,selected=None):
 if not reserved and not LOCK.acquire(False):return
 CANCEL.clear(); PAUSE.clear(); started=time.time(); jid=None
 STATUS.update(state='Discovering files',phase='discovery',done=0,total=0,errors=0,skipped=0,current='',started=started,ended=None)
 try:
  with db() as c:jid=c.execute("INSERT INTO jobs(started,state,done,total,errors) VALUES(?,'Running',0,0,0)",(started,)).lastrowid
  if not ROOT.is_dir():raise RuntimeError('Library is not mounted')
  target=safe(target or ROOT)
  if not target.exists():raise ValueError('Scan target missing')
  paths=[]
  def check():
   while PAUSE.is_set() and not CANCEL.is_set():time.sleep(.2)
   if CANCEL.is_set():raise InterruptedError('Cancelled')
  def walkerror(e):raise e
  source=([(str(p.parent),[],[p.name]) for p in map(safe,selected)] if selected is not None else [(str(target.parent),[],[target.name])] if target.is_file() else os.walk(target,followlinks=False,onerror=walkerror))
  for base,dirs,files in source:
   check(); dirs[:]=[d for d in dirs if not d.startswith(('.', '_')) and not (pathlib.Path(base)/d).is_symlink()]
   for name in files:
    p=pathlib.Path(base)/name
    if p.suffix.lower() in EXT and not p.is_symlink():paths.append(p)
   STATUS['total']=len(paths)
  STATUS.update(state='Scanning',phase='scan',total=len(paths)); seen=set()
  for p in paths:
   check(); key=str(p);seen.add(key); STATUS['current']=str(p.relative_to(ROOT))
   try:
    st=p.stat()
    with db() as c:old=c.execute('SELECT * FROM media WHERE path=?',(key,)).fetchone()
    if not force and old and old['sha'] and old['size']==st.st_size and old['mtime']==st.st_mtime_ns and not old['error']:
     show,s,e=parse(p)
     with db() as c:
      override=c.execute('SELECT season,episode FROM assignments WHERE path=?',(key,)).fetchone()
      if override:s,e=override
      c.execute('UPDATE media SET show=?,season=?,episode=? WHERE path=?',(show,s,e,key))
     STATUS['skipped']+=1;continue
    sha=''; tracks=[]; error=''
    try:
     STATUS['phase']='hashing'; h=hashlib.sha256()
     with p.open('rb') as f:
      for block in iter(lambda:f.read(4*1024*1024),b''):
       check();h.update(block)
     sha=h.hexdigest(); STATUS['phase']='probing';tracks=probe(p);check()
    except InterruptedError:raise
    except Exception as e:error=str(e);STATUS['errors']+=1
    show,s,e=parse(p)
    with db() as c: assignment=c.execute("SELECT season,episode FROM assignments WHERE path=?",(key,)).fetchone()
    if assignment:s,e=assignment
    with db() as c:
     c.execute('INSERT OR REPLACE INTO media (path,size,mtime,sha,tracks,show,season,episode,error) VALUES(?,?,?,?,?,?,?,?,?)',(key,st.st_size,st.st_mtime_ns,sha,json.dumps(tracks),show,s,e,error))
     if not c.execute('SELECT 1 FROM health WHERE path=? AND size=? AND mtime=?',(key,st.st_size,st.st_mtime_ns)).fetchone():
      result='Inconclusive' if error else 'Header passed' if any(t.get('codec_type')=='video' for t in tracks) else 'Failed'
      c.execute('INSERT OR REPLACE INTO health VALUES(?,?,?,?,?,?)',(key,st.st_size,st.st_mtime_ns,'quick',result,error or 'Stream inspection only'))
   except InterruptedError:raise
   except Exception as e:STATUS['errors']+=1;audit('scan-error',f'{p}: {e}')
   finally:
    if not CANCEL.is_set():STATUS['done']+=1
  with db() as c:
   for r in c.execute('SELECT path FROM media').fetchall():
    if selected is None and (pathlib.Path(r['path'])==target or target in pathlib.Path(r['path']).parents) and r['path'] not in seen and not pathlib.Path(r['path']).exists():c.execute('DELETE FROM media WHERE path=?',(r['path'],))
  STATUS['state']='Scan complete'
 except InterruptedError:STATUS['state']='Cancelled'
 except Exception as e:STATUS['state']='Scan failed: '+str(e)
 finally:
  STATUS.update(phase='idle',ended=time.time(),current='')
  try:
   if jid is not None:
    with db() as c:c.execute('UPDATE jobs SET ended=?,state=?,done=?,total=?,errors=? WHERE id=?',(STATUS['ended'],STATUS['state'],STATUS['done'],STATUS['total'],STATUS['errors'],jid))
  finally:LOCK.release()
@app.get('/status')
def status():
 return dict(STATUS,paused=PAUSE.is_set() and STATUS['phase']!='idle',busy=LOCK.locked())
@app.post('/control')
def control():
 if STATUS['phase']=='idle':return redirect('/')
 op=request.form.get('op')
 if op=='pause':PAUSE.set()
 elif op=='resume':PAUSE.clear()
 elif op=='cancel':CANCEL.set();PAUSE.clear()
 return redirect('/')
def flags(r):
 t=json.loads(r['tracks']); a=[x for x in t if x['codec_type']=='audio']; s=[x for x in t if x['codec_type']=='subtitle']; en=[x for x in a if english(x) and main(x)]; sub=[x for x in s if english(x) and main(x)]; return a,s,en,sub

def fresh(r):
 p=safe(r['path']); st=p.stat()
 if st.st_size!=r['size'] or st.st_mtime_ns!=r['mtime']:raise ValueError('File changed; rescan first')
 return p
@app.post('/action')
def action():
 op=request.form['op']
 if op=='scan':
  try:target=safe(request.form.get('target') or ROOT)
  except ValueError:return 'Invalid scan target',400
  if not target.exists():return 'Target missing',400
  if LOCK.acquire(False):
   STATUS.update(state='Starting scan',phase='discovery');threading.Thread(target=scan,args=(True,target,request.form.get('force')=='yes'),daemon=True).start()
  else:return 'Scan or operation in progress',409
  return redirect('/')
 if not LOCK.acquire(False):return 'Scan or operation in progress',409
 try:
  with db() as c:r=c.execute('SELECT * FROM media WHERE path=?',(request.form.get('path',''),)).fetchone()
  if not r:raise ValueError('Unknown file')
  p=fresh(r)
  require_rw(p)
  if op=='audio':
   if p.suffix.lower()!='.mkv':raise ValueError('Only MKV editing supported')
   a,s,en,sub=flags(r); cmd=['mkvpropedit',str(p)]
   for group,typ,chosen in [(a,'a',en[0] if en else None),(s,'s',sub[0] if sub and not en else None)]:
    if chosen:
     for i,t in enumerate(group,1):cmd+=['--edit',f'track:{typ}{i}','--set',f'flag-default={int(t==chosen)}']
   if len(cmd)==2:raise ValueError('No suitable English tracks')
   audit('audio-before',json.dumps({'path':str(p),'tracks':json.loads(r['tracks'])}));subprocess.run(cmd,check=True,timeout=120); audit('audio',str(p))
  elif op=='move':
   cat=request.form['category']; title=request.form['title'].strip(); season=int(request.form['season']); ep=int(request.form['episode'])
   if cat not in categories() or not title or any(x in title for x in ('/','\\','\x00')) or title in ('.','..') or title.startswith(('.', '_')) or not 0<=season<=999 or not 1<=ep<=9999:raise ValueError('Invalid destination')
   dest=safe(ROOT/cat/title/f'Season {season:02}'/f'{title} - S{season:02}E{ep:02}{p.suffix.lower()}')
   if dest.exists():raise ValueError('Destination already exists')
   if any(x.is_file() and x!=p and x.name.startswith(p.stem+'.') for x in p.parent.iterdir()):raise ValueError('Possible sidecar files; move manually to preserve them')
   require_rw(p.parent); dest.parent.mkdir(parents=True,exist_ok=True); audit('move-before',json.dumps([str(p),str(dest)]));os.link(p,dest);p.unlink();audit('move',json.dumps([str(p),str(dest)]))
   with db() as c:
    c.execute('UPDATE media SET path=?,show=?,season=?,episode=? WHERE path=?',(str(dest),title,season,ep,str(p)))
    c.execute('DELETE FROM assignments WHERE path=?',(str(p),));c.execute('INSERT OR REPLACE INTO assignments VALUES(?,?,?)',(str(dest),season,ep))
    c.execute('UPDATE OR REPLACE health SET path=? WHERE path=?',(str(dest),str(p)))
  else:raise ValueError('Unknown action')
 except Exception as e:return str(e),400
 finally:LOCK.release()
 return redirect('/')
@app.get('/lookup')
def lookup():
 q=request.args.get('q','').strip()
 if not q:return {'results':[]}
 try:
  url='https://api.jikan.moe/v4/anime?'+urllib.parse.urlencode({'q':q,'limit':5})
  with urllib.request.urlopen(url,timeout=15) as f: rows=json.load(f)['data']
  return {'results':[{'id':x['mal_id'],'title':x['title'],'english':x.get('title_english'),'rating':x.get('rating'),'year':x.get('year'),'genres':[g['name'] for g in x.get('genres',[])+x.get('explicit_genres',[])], 'url':x.get('url')} for x in rows]}
 except Exception as e:return {'error':str(e)},502
@app.get('/')
@app.get('/show')
@app.get('/library')
@app.get('/jobs')
@app.get('/scanner')
@app.get('/settings')
def index():
 q=request.args.get('q',''); page=max(0,request.args.get('page',0,type=int)); mode=request.args.get('mode','all')
 with db() as c:
  rows=c.execute('SELECT * FROM media WHERE path LIKE ? ORDER BY path',('%'+q+'%',)).fetchall(); hashes={r[0] for r in c.execute("SELECT sha FROM media WHERE sha!='' GROUP BY sha HAVING count(*)>1")}; episodes={tuple(r) for r in c.execute("SELECT lower(show),season,episode FROM media WHERE show!='' AND season IS NOT NULL GROUP BY lower(show),season,episode HAVING count(*)>1")}; logs=c.execute('SELECT * FROM log ORDER BY rowid DESC LIMIT 15').fetchall()
 items=[]; counts={'Files':len(rows),'Exact duplicate files':0,'Episode candidates':0,'English default fixes':0,'No embedded English subs':0,'Unparsed episodes':0}
 for r in rows:
  a,s,en,sub=flags(r); d=r['sha'] in hashes; e=(r['show'].lower(),r['season'],r['episode']) in episodes; fix=bool(en and not en[0].get('disposition',{}).get('default')); missing=not sub; unknown=r['episode'] is None or r['season'] is None
  for k,v in zip(list(counts)[1:],[d,e,fix,missing,unknown]):counts[k]+=int(v)
  if mode=='duplicates' and not(d or e) or mode=='audio' and not fix or mode=='subs' and not missing or mode=='unknown' and not unknown:continue
  items.append((r,d,e,fix,missing))
 cats=categories(); groups=group_library(items,cats)
 detail=request.path=='/show'; screen=request.path.strip('/') or 'dashboard'
 if detail:
  cat=request.args.get('category',''); name=request.args.get('show','')
  groups={cat:{name:groups[cat][name]}} if cat in groups and name in groups[cat] else {}
 with db() as c:
  saved=c.execute("SELECT value FROM settings WHERE key='library_view'").fetchone()
 view=request.args.get('view',saved[0] if saved else 'category')
 if view not in ('category','series','issues'):view='category'
 if 'view' in request.args:
  with db() as c:c.execute("INSERT OR REPLACE INTO settings VALUES('library_view',?)",(view,))
 if not detail and view=='issues':groups=group_library([x for x in items if any(x[1:]) or x[0]['error'] or x[0]['season'] is None or x[0]['episode'] is None],cats)
 if not detail and view=='series':
  # Keep category identity even when titles match across folders.
  groups={'All series':{name+' ['+cat+']':seasons for cat,shows in groups.items() for name,seasons in shows.items()}}
 with db() as c: jobs=c.execute('SELECT * FROM jobs ORDER BY id DESC LIMIT 20').fetchall()
 with db() as c:
  metas={r['show']:json.loads(r['payload']) for r in c.execute('SELECT * FROM metadata')}
  health={r['path']:dict(r) for r in c.execute('SELECT * FROM health')}
 return render_template_string(TEMPLATE,screen=screen,detail=detail,show_url=lambda cat,name:'/show?'+urllib.parse.urlencode({'category':cat,'show':name}),root=str(ROOT),metas=metas,health=health,flags=flags,groups=groups,view=view,category_paths={cat:str(ROOT/pathlib.Path(next(iter(next(iter(shows.values())).values()))[0][0]['path']).relative_to(ROOT).parts[0]) for cat,shows in groups.items() if shows},category_of=lambda p:category_of(p,cats),jobs=jobs,has_english=lambda r:int(bool(flags(r)[2])),items=items,counts=counts,status=STATUS['state'],cats=cats,token=SECRET,q=q,mode=mode,page=page,total=len(items),logs=logs,access=access_mode(),mount_rw=writable())
TEMPLATE='''<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>ScoutAnime</title><link rel="icon" href="/assets/icon.png"><style>details{margin:8px 0;padding:10px;border:1px solid #503477;border-radius:6px}summary{cursor:pointer;padding:6px}body{font:15px system-ui;background:#080c18;color:#e5e7eb;margin:30px}a{color:#41e8ef}button,input,select{padding:8px;border-radius:5px;border:1px solid #7353a1;background:#11182b;color:white}button{cursor:pointer}section,article{background:#11182b;padding:16px;border-radius:8px;margin:12px 0} .stats{display:flex;flex-wrap:wrap;gap:12px}.stats div{background:#18213a;padding:14px;border-radius:6px}small{color:#a5b4fc}form{display:inline-block;margin:5px}h1{color:#41e8ef}p{overflow-wrap:anywhere}</style><h1 style="display:flex;align-items:center;gap:12px;border-bottom:2px solid #8548d9;padding-bottom:12px"><img src="/assets/icon.png" width="60" height="60" alt="">ScoutAnime <small>v0.4.2</small></h1><nav style="display:flex;gap:18px;flex-wrap:wrap"><a href="/">Dashboard</a><a href="/library">Library</a><a href="/scanner">Scanner</a><a href="/jobs">Jobs &amp; audit</a><a href="/settings">Settings</a></nav><section><strong>Library access: {{access|default('ro')|upper}}</strong> · Mount {{'writable' if mount_rw else 'read-only or unavailable'}}<form method=post action=/access><input type=hidden name=token value="{{token}}"><button name=mode value=ro>Enable RO</button></form><form method=post action=/access onsubmit="return confirm('Enable media modifications? Back up your files first.')"><input type=hidden name=token value="{{token}}"><input type=hidden name=confirm value=yes><button name=mode value=rw {% if not mount_rw %}disabled{% endif %}>Enable RW</button></form></section><section><h2 id="state">{{status}}</h2><progress id="bar" style="width:100%"></progress><p id="telemetry"></p><p id="current"></p><form method=post action=/control><input type=hidden name=token value="{{token}}"><button name=op value=pause>Pause</button> <button name=op value=resume>Resume</button> <button name=op value=cancel>Cancel</button></form><a href="" onclick="location.reload();return false">Refresh this page</a></section><script>async function poll(){try{const r=await fetch('/status',{cache:'no-store'});if(!r.ok)return;const s=await r.json();document.querySelector('#state').textContent=s.state+(s.paused?' (paused)':'');const b=document.querySelector('#bar');if(s.phase==='discovery'){b.removeAttribute('value')}else{b.max=s.total||1;b.value=s.done||0}let elapsed=s.started?Math.max(0,((s.ended||Date.now()/1000)-s.started)):0;let speed=elapsed?(s.done||0)/elapsed:0;let eta=speed&&s.phase!=='idle'?Math.round((s.total-s.done)/speed):null;document.querySelector('#telemetry').textContent=`${s.total?Math.round(100*s.done/s.total):0}% · ${s.done||0} / ${s.total||0} files · ${s.skipped||0} unchanged · ${s.errors||0} errors · ${Math.round(elapsed)}s elapsed · ${speed.toFixed(1)} files/s`+(eta===null?'':` · ETA ${eta}s`);document.querySelector('#current').textContent=(s.phase||'')+' '+(s.current||'')}catch(e){document.querySelector('#state').textContent='Connection lost; retrying'}}poll();setInterval(poll,1000)</script><div {% if screen is defined and screen not in ("scanner","dashboard") %}hidden{% endif %}><form method=post action=/action><input type=hidden name=token value="{{token}}"><button name=op value=scan>Full library scan</button></form><section><h2>Targeted scan / integrity</h2><div id="browser"></div><form method=post action=/action><input type=hidden name=token value="{{token}}"><input name=target id=target value="{{root|default('/anime')}}" size=45><label><input type=checkbox name=force value=yes> Force rescan</label><button name=op value=scan>Scan selected target</button></form><form method=post action=/integrity><input type=hidden name=token value="{{token}}"><input name=target id=integritytarget value="{{root|default('/anime')}}" size=45><select name=level><option>quick</option><option>standard</option><option>deep</option></select><select name=backend><option>cpu</option><option>amd</option><option>intel</option><option>nvidia</option></select><input name=device value="/dev/dri/renderD128"><button>Verify selected files</button></form><script>async function browse(path){const res=await fetch('/browse?path='+encodeURIComponent(path));const d=await res.json();const box=document.getElementById('browser');box.replaceChildren();if(!res.ok){box.textContent=d.error;return}selectPath(d.path);function add(label,fn){let b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=fn;box.append(b)}if(d.parent)add('↑ Parent',()=>browse(d.parent));for(const e of d.entries)add((e.directory?'📁 ':'▶ ')+e.name,()=>e.directory?browse(e.path):selectPath(e.path))}function selectPath(p){document.getElementById('target').value=p;document.getElementById('integritytarget').value=p}browse(document.getElementById('target').value);function previewMove(btn){let f=btn.form;if(!f.reportValidity())return;let t=f.elements.title.value,s=String(f.elements.season.value).padStart(2,'0'),e=String(f.elements.episode.value).padStart(2,'0'),ext=f.elements.path.value.split('.').pop();f.querySelector('output').textContent=' → '+f.elements.category.value+'/'+t+'/Season '+s+'/'+t+' - S'+s+'E'+e+'.'+ext;}async function lookupShow(btn,name){let box=btn.parentElement.querySelector('select');box.replaceChildren();try{let r=await fetch('/lookup?q='+encodeURIComponent(name));let d=await r.json();if(!r.ok)throw Error(d.error);for(let x of d.results){let o=document.createElement('option');o.value=x.id;o.textContent=(x.english||x.title)+' — '+(x.year||'?')+' — '+(x.rating||'Unknown');box.append(o)}if(!box.options.length)throw Error('No matches');}catch(e){notify(e.message)}}</script></section></div><section class=stats {% if screen is defined and screen not in ("dashboard","library") %}hidden{% endif %}>{% for k,v in counts.items() %}<div>{{k}}<h2>{{v}}</h2></div>{% endfor %}</section><div {% if screen is defined and screen not in ("library","dashboard","settings") %}hidden{% endif %}><form><input name=q value="{{q}}" placeholder="Search path"><select name=mode>{% for m in ['all','duplicates','audio','subs','unknown'] %}<option {% if m==mode %}selected{% endif %}>{{m}}</option>{% endfor %}</select><button>Filter</button></form><p>{{groups.values()|map('length')|sum}} shows · {{total}} matching files</p><section><form method=get><input type=hidden name=q value="{{q}}"><input type=hidden name=mode value="{{mode}}"><select name=view><option value=category {% if view=='category' %}selected{% endif %}>Category view</option><option value=series {% if view=='series' %}selected{% endif %}>Series view</option><option value=issues {% if view=='issues' %}selected{% endif %}>Issues view</option></select><button>Change view</button></form><details><summary>Configure categories</summary><form method=post action=/categories><input type=hidden name=token value="{{token}}"><input name=categories size=70 value="{{cats|join(', ')}}"><button>Save categories</button></form><small>Comma-separated top-level folder names. No files are moved.</small></details></section></div><script>function selectCandidates(f,checked){for(const x of f.querySelectorAll('input[name=paths]'))if(!x.closest('[hidden]'))x.checked=checked}function toggleAssigned(f,show){for(const x of f.querySelectorAll('[data-assigned]')){x.hidden=!show;if(!show)x.querySelector('input').checked=false}}document.addEventListener('click',e=>{let x=e.target;if(x.name!=='paths')return;let f=x.form, a=[...f.querySelectorAll('input[name=paths]')].filter(y=>!y.closest('[hidden]'));if(e.shiftKey&&f.lastBox&&a.includes(f.lastBox)){let i=a.indexOf(x),j=a.indexOf(f.lastBox);for(let k=Math.min(i,j);k<=Math.max(i,j);k++)a[k].checked=x.checked}f.lastBox=x});</script>{% if screen is not defined or screen in ("library","show","dashboard") %}{% for cat,shows in groups.items() %}<details class=category {% if detail %}open{% endif %}><summary><strong style="color:#41e8ef">{{cat}}</strong> · {{shows|length}} shows{% set cs=namespace(n=0) %}{% for ss in shows.values() %}{% for ee in ss.values() %}{% set cs.n=cs.n+ee|length %}{% endfor %}{% endfor %} · {{cs.n}} files</summary>{% if not detail and cat!='All series' and cat!='Unclassified' %}<form method=post action=/action><input type=hidden name=token value="{{token}}"><input type=hidden name=target value="{{category_paths.get(cat,root)}}"><button name=op value=scan>Scan category</button></form>{% endif %}{% for display_name,seasons in shows|dictsort %}{% set name=(seasons.values()|first|first)[0].show %}{% set current_category=category_of((seasons.values()|first|first)[0].path) %}{% set ns=namespace(files=0,issues=0,dubs=0,subs=0,dupes=0) %}{% for season,entries in seasons.items() %}{% set ns.files=ns.files+entries|length %}{% for r,d,e,fix,missing in entries %}{% set ns.dubs=ns.dubs+has_english(r) %}{% set ns.subs=ns.subs+(not missing)|int %}{% set ns.dupes=ns.dupes+(d or e)|int %}{% if d or e or fix or missing or r.error %}{% set ns.issues=ns.issues+1 %}{% endif %}{% endfor %}{% endfor %}<details {% if detail %}open{% endif %}><summary><strong>{% if detail is defined %}<a href="{{show_url(current_category,name)}}">{{display_name}}</a>{% else %}{{display_name}}{% endif %}</strong> · {{seasons|length}} season groups · {{ns.files}} files · {{ns.issues}} flagged · EN audio {{ns.dubs}}/{{ns.files}} · {{(metas|default({})).get(name,{}).get("rating","Rating unknown")}}</summary>{% if detail is not defined or detail %}<p><small>English audio {{ns.dubs}}/{{ns.files}} · English subtitles {{ns.subs}}/{{ns.files}} · duplicate candidates {{ns.dupes}}</small></p>{% set m=(metas|default({})).get(name) %}{% if m %}<p><strong>{{m.title}} · {{m.rating}}</strong> · Suggested category: {{m.category|default('Unclassified')}} · {{m.genres|join(', ')}}</p><p>{{m.reasons|join('; ') or 'No specific content reasons reported'}} · Other advisory categories unknown (including drugs unless manually verified).</p>{% else %}<p>Rating unknown — match metadata below.</p>{% endif %}<form method=post action=/metadata><input type=hidden name=token value="{{token}}"><input type=hidden name=show value="{{name}}"><button type=button data-show="{{name}}" onclick="lookupShow(this,this.dataset.show)">Search metadata</button><select name=id required></select><button>Save match</button></form><details><summary>Assign season / episode numbers</summary><form method=post action=/assign><input type=hidden name=token value="{{token}}"><input type=hidden name=show value="{{name}}">Season <input name=season type=number min=0 required> <small>0 = Specials</small> Starting episode <input name=episode type=number min=1 value=1 required><div><label><input type=checkbox onchange="toggleAssigned(this.form,this.checked)"> Include already assigned episodes</label><button type=button onclick="selectCandidates(this.form,true)">Select visible</button><button type=button onclick="selectCandidates(this.form,false)">Clear selection</button></div>{% for sn,files in seasons.items() %}{% for rr,dd,ee,ff,mm in files %}<div {% if rr.season is not none and rr.episode is not none %}data-assigned hidden{% endif %}><label><input type=checkbox name=paths value="{{rr.path}}">{% if rr.season is not none and rr.episode is not none %}S{{'%02d'|format(rr.season)}}E{{'%02d'|format(rr.episode)}} · {% endif %}{{rr.path}}</label></div>{% endfor %}{% endfor %}<button>Save assignments in displayed order</button></form></details>{% if detail %}
<section><h2>Bulk operations</h2><form method=post action=/bulk/preview id=bulk-form><input type=hidden name=token value="{{token}}"><input type=hidden name=show value="{{name}}"><input type=hidden name=category value="{{current_category}}"><label>Scope <select name=scope><option value=show>Entire show</option>{% for sn in seasons %}<option value="season:{{sn if sn is not none else 'unassigned'}}">{{'Unassigned' if sn is none else 'Season %02d'|format(sn)}}</option>{% endfor %}<option value=selected>Checked episodes</option></select></label><label>Operation <select name=operation><option value=scan>Rescan</option><option value=integrity>Integrity verification</option><option value=audio>English audio / subtitle defaults</option><option value=move>Normalize folders and filenames</option></select></label><label>Destination category <select name=destination>{% for c in cats %}<option {% if c==current_category %}selected{% endif %}>{{c}}</option>{% endfor %}</select></label><label>Title <input name=title value="{{name}}"></label><label>Verification <select name=level><option>quick</option><option>standard</option><option>deep</option></select></label><label>Backend <select name=backend><option>cpu</option><option>amd</option><option>intel</option><option>nvidia</option></select></label><button>Preview operation</button></form><small>Use checkboxes below to select individual files. Media modifications require RW mode.</small></section>
{% endif %}{% for season,entries in seasons.items() %}<details><summary>{{'Unassigned' if season is none else 'Season %02d — Specials'|format(season) if season==0 else 'Season %02d'|format(season)}} · {{entries|length}} files{% set sc=namespace(en=0) %}{% for rr,dd,ee,ff,mm in entries %}{% set sc.en=sc.en+has_english(rr) %}{% endfor %} · EN audio {{sc.en}}/{{entries|length}}</summary>{% for r,d,e,fix,missing in entries %}<article>{% if detail %}<label><input form=bulk-form type=checkbox name=paths value="{{r.path}}"> Select episode</label> {% endif %}<strong>{{"S%02dE%02d"|format(r.season,r.episode) if r.season is not none and r.episode is not none else "Unassigned"}}</strong><p>{{r.path}}</p><small>{{'Exact duplicate · ' if d else ''}}{{'Episode duplicate candidate · ' if e else ''}}{{'English default fix · ' if fix else ''}}{{'No embedded English subs · ' if missing else ''}}{{r.error}}</small><p>English audio: {{'Yes' if has_english(r) else 'No suitable tagged track'}} · English subtitles: {{'Yes' if not missing else 'No suitable embedded track'}}</p>{% if flags is defined %}{% set aa,ss,en,su=flags(r) %}<p>{% for t in aa %}Audio {{loop.index}}: {{t.get('tags',{}).get('language','unknown')}} / {{t.get('codec_name','?')}} {{'(default)' if t.get('disposition',{}).get('default') else ''}} · {% endfor %}</p>{% endif %}{% set h=(health|default({})).get(r.path) %}<p>Integrity: {{h.result if h and h.size==r.size and h.mtime==r.mtime else 'Untested or changed'}} {% if h and h.size==r.size and h.mtime==r.mtime %}— {{h.detail}}{% endif %}</p><form method=post action=/action><input type=hidden name=token value="{{token}}"><input type=hidden name=target value="{{r.path}}"><button name=op value=scan>Rescan episode</button></form><form method=post action=/action><input type=hidden name=token value="{{token}}"><input type=hidden name=path value="{{r.path}}"><button name=op value=audio {% if access != 'rw' or not mount_rw %}disabled{% endif %}>Apply English track defaults</button></form><form method=post action=/action onsubmit="return confirm('Move this episode to the selected destination?')"><input type=hidden name=token value="{{token}}"><input type=hidden name=path value="{{r.path}}"><select name=category>{% for c in cats %}<option {% if c==current_category %}selected{% endif %}>{{c}}</option>{% endfor %}</select><input name=title value="{{m.title if m else r.show}}{{' (' ~ m.year ~ ')' if m and m.year else ''}}" required placeholder="Show (year)"><input name=season type=number min=0 value="{{r.season if r.season is not none else ''}}" required placeholder=Season><input name=episode type=number min=1 value="{{r.episode if r.episode is not none else ''}}" required placeholder=Episode><button type=button onclick="previewMove(this)">Preview name</button><output></output><button name=op value=move {% if access != 'rw' or not mount_rw %}disabled{% endif %}>Approve move</button></form></article>{% endfor %}</details>{% endfor %}{% endif %}</details>{% endfor %}</details>{% endfor %}{% endif %}<section {% if screen is defined and screen not in ("jobs","dashboard") %}hidden{% endif %}><h2>Scan history</h2>{% for j in jobs %}<p>#{{j.id}} · {{j.state}} · {{j.done}} / {{j.total}} files · {{j.errors}} errors</p>{% else %}<p>No scans yet.</p>{% endfor %}</section><section {% if screen is defined and screen not in ("jobs","dashboard") %}hidden{% endif %}><h2>Recent actions</h2>{% for l in logs %}<p>{{l.ts}} {{l.action}} {{l.detail[:300]}}</p>{% endfor %}</section><dialog id="notice" style="background:#11182b;color:#e5e7eb;border:1px solid #c084fc;border-radius:10px;max-width:min(850px,90vw);max-height:85vh"><h2 id="notice-title" style="color:#41e8ef">ScoutAnime</h2><pre id="notice-body" style="white-space:pre-wrap;overflow-wrap:anywhere"></pre><button id="notice-apply" hidden>Apply approved operation</button><button type=button onclick="document.getElementById('notice').close()">Dismiss</button></dialog><style>[hidden]{display:none!important}dialog::backdrop{background:#000a}nav{margin:16px 0}button:hover{border-color:#41e8ef}</style><script>
function notify(message,title='ScoutAnime'){let d=document.getElementById('notice');document.getElementById('notice-title').textContent=title;document.getElementById('notice-body').textContent=message;document.getElementById('notice-apply').hidden=true;if(!d.open)d.showModal()}
function refreshHere(message){sessionStorage.setItem('scout-return',JSON.stringify({url:location.href,scroll:scrollY,opened:[...document.querySelectorAll('details')].map(x=>x.open),message}));location.reload()}
try{let v=JSON.parse(sessionStorage.getItem('scout-return')||'null');if(v&&v.url===location.href){sessionStorage.removeItem('scout-return');document.querySelectorAll('details').forEach((x,i)=>x.open=!!v.opened[i]);scrollTo(0,v.scroll);notify(v.message,'Operation accepted')}}catch(e){}
document.addEventListener('submit',async e=>{let f=e.target;if(f.method.toLowerCase()!=='post'||e.defaultPrevented)return;e.preventDefault();let b=e.submitter;if(b)b.disabled=true;try{let data=new FormData(f);if(b&&b.name)data.append(b.name,b.value);let r=await fetch(f.action,{method:'POST',body:data});if(!r.ok){notify((await r.text()).slice(0,2000),'Operation unavailable');return}if(f.id==='bulk-form'){let j=await r.json();notify(j.lines.join('\\n'),'Review proposed changes');let a=document.getElementById('notice-apply');a.hidden=!j.plan||!j.can_apply;a.onclick=async()=>{a.disabled=true;try{let d=new FormData();d.set('token',f.elements.token.value);d.set('plan',j.plan);let result=await fetch('/bulk/apply',{method:'POST',body:d});if(!result.ok){notify(await result.text(),'Operation unavailable');return}refreshHere('Job started. Follow progress above or in Jobs.')}catch(err){notify(err.message,'Connection error')}finally{a.disabled=false}};return}refreshHere('Request accepted. Check job status for background operations.')}catch(err){notify(err.message,'Connection error')}finally{if(b)b.disabled=false}});
</script>'''
def scheduler():
 interval=int(os.getenv('SCAN_INTERVAL_HOURS','0'))
 if interval>0:
  while True:scan();time.sleep(interval*3600)

@app.get('/assets/<path:name>')
def asset(name):
 return send_from_directory(pathlib.Path(__file__).parent/'assets',name)
@app.get('/browse')
def browse():
 try:
  p=safe(request.args.get('path') or ROOT)
  if not p.is_dir():return {'error':'Not a directory'},400
  return {'path':str(p),'parent':str(p.parent) if p!=ROOT else None,'entries':[{'name':x.name,'path':str(x),'directory':x.is_dir()} for x in sorted(p.iterdir(),key=lambda x:(not x.is_dir(),x.name.lower())) if not x.is_symlink() and (x.is_dir() or x.suffix.lower() in EXT)]}
 except (OSError,ValueError):return {'error':'Unavailable directory'},400
@app.post('/metadata')
def save_metadata():
 show=request.form['show']; ident=request.form.get('id','')
 if not ident.isdigit():return 'Select a provider result first',400
 try:
  with urllib.request.urlopen('https://api.jikan.moe/v4/anime/'+ident,timeout=15) as f:x=json.load(f)['data']
  genres=[g['name'] for g in x.get('genres',[])+x.get('explicit_genres',[])+x.get('themes',[])]
  rating=x.get('rating') or 'Unknown'; reasons=[]
  if 'Ecchi' in genres or 'Nudity' in rating:reasons.append('Sex/nudity: provider genre or rating')
  if 'Violence' in rating or 'Gore' in genres:reasons.append('Violence/gore: provider rating or tag')
  if 'Profanity' in rating:reasons.append('Profanity: provider rating')
  category='Ecchi' if 'Ecchi' in genres else 'Adult' if rating.startswith('Rx') else 'Mature' if rating.startswith(('R -','R+')) else 'Teen' if rating.startswith('PG-13') else 'Unclassified'
  payload={'category':category,'id':ident,'title':x.get('title_english') or x['title'],'rating':rating,'genres':genres,'reasons':reasons,'year':x.get('year'),'episodes':x.get('episodes'),'url':x.get('url')}
  with db() as c:c.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',(show,json.dumps(payload)))
  return redirect('/')
 except Exception as e:return str(e),502
@app.post('/assign')
def assign():
 if not LOCK.acquire(False):return 'Job active',409
 try:
  season=int(request.form['season']); start=int(request.form['episode']); paths=request.form.getlist('paths')
  if not 0<=season<=999 or not 1<=start<=9999 or not paths or start+len(paths)>10000:raise ValueError('Invalid assignment')
  if len(set(paths))!=len(paths):raise ValueError('Duplicate selection')
  with db() as c:
   selected=set(paths); category=category_of(paths[0]); occupied={(r['season'],r['episode']) for r in c.execute('SELECT * FROM media WHERE show=?',(request.form['show'],)) if r['path'] not in selected and category_of(r['path'])==category}
   for i,path in enumerate(paths):
    if category_of(path)!=category or (season,start+i) in occupied:raise ValueError('Episode assignment conflict or mixed category')
    safe(path); r=c.execute('SELECT show FROM media WHERE path=?',(path,)).fetchone()
    if not r or r['show']!=request.form['show']:raise ValueError('Invalid episode selection')
    c.execute('INSERT OR REPLACE INTO assignments VALUES(?,?,?)',(path,season,start+i));c.execute('UPDATE media SET season=?,episode=? WHERE path=?',(season,start+i,path))
  audit('season-assignment',f'{len(paths)} files -> season {season}');return redirect('/')
 except Exception as e:return str(e),400
 finally:LOCK.release()
def verify(p,level,backend='cpu',device='/dev/dri/renderD128'):
 try:
  if p.stat().st_size==0:return 'Failed','Empty file'
  pr=subprocess.run(['ffprobe','-v','error','-show_format','-show_streams','-of','json',str(p)],capture_output=True,timeout=120)
  if pr.returncode or pr.stderr:return 'Inconclusive',pr.stderr.decode(errors='replace')[-2000:] or 'Probe failed'
  info=json.loads(pr.stdout)
  if not any(t.get('codec_type')=='video' for t in info.get('streams',[])):return 'Failed','No video stream'
  if level=='quick':return 'Header passed','Container and video stream readable'
  duration=float(info.get('format',{}).get('duration') or 0)
  if level=='standard' and duration<=0:return 'Inconclusive','Duration unavailable for sampling'
  points=[0,max(0,duration/2-3),max(0,duration-6)] if level=='standard' else [None]
  used=backend
  for offset in points:
   args=['ffmpeg','-nostdin','-v','error','-xerror']
   hw=['-hwaccel','cuda'] if backend=='nvidia' else ['-hwaccel','vaapi','-hwaccel_device',device] if backend in ('amd','intel') else []
   tail=(['-ss',str(offset)] if offset is not None else [])+['-i',str(p),'-map','0:v','-map','0:a?']+(['-t','6'] if offset is not None else [])+['-f','null','-']
   run=subprocess.run(args+hw+tail,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=7200)
   if (run.returncode or run.stderr) and hw:
    used='cpu fallback';run=subprocess.run(args+tail,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=7200)
   if run.returncode or run.stderr:return 'Failed',run.stderr.decode(errors='replace')[-2000:]
  return ('Sampled' if level=='standard' else 'Decoded'), 'Backend: '+used+'; completeness not guaranteed'
 except subprocess.TimeoutExpired:return 'Inconclusive','Verification timed out'
 except Exception as e:return 'Inconclusive',str(e)
def integrity_job(target,level,backend,device,selected=None):
 started=time.time();CANCEL.clear();PAUSE.clear();STATUS.update(state='Integrity verification',phase='verify',done=0,total=0,errors=0,skipped=0,started=started,ended=None,current='')
 try:
  with db() as c:rows=c.execute('SELECT * FROM media ORDER BY path').fetchall()
  rows=[r for r in rows if (r['path'] in selected if selected is not None else pathlib.Path(r['path'])==target or target in pathlib.Path(r['path']).parents)];STATUS['total']=len(rows)
  for r in rows:
   while PAUSE.is_set() and not CANCEL.is_set():time.sleep(.2)
   if CANCEL.is_set():break
   STATUS['current']=r['path']
   try:
    p=fresh(r);result,detail=verify(p,level,backend,device);fresh(r)
    with db() as c:c.execute('INSERT OR REPLACE INTO health VALUES(?,?,?,?,?,?)',(r['path'],r['size'],r['mtime'],level,result,detail))
    if result in ('Failed','Inconclusive'):STATUS['errors']+=1
   except Exception as e:STATUS['errors']+=1;audit('integrity-error',str(e))
   STATUS['done']+=1
  STATUS['state']='Cancelled' if CANCEL.is_set() else 'Integrity check complete'
 except Exception as e:STATUS['state']='Integrity check failed: '+str(e)
 finally:STATUS.update(phase='idle',ended=time.time(),current='');LOCK.release()
@app.post('/integrity')
def integrity():
 try:target=safe(request.form.get('target') or ROOT)
 except ValueError:return 'Invalid target',400
 level=request.form.get('level');backend=request.form.get('backend','cpu');device=request.form.get('device','/dev/dri/renderD128')
 if level not in ('quick','standard','deep') or backend not in ('cpu','amd','intel','nvidia') or not re.fullmatch(r'/dev/dri/renderD\d+',device):return 'Invalid settings',400
 if not LOCK.acquire(False):return 'Job active',409
 STATUS.update(state='Starting integrity check',phase='verify');threading.Thread(target=integrity_job,args=(target,level,backend,device),daemon=True).start();return redirect('/')

# Bulk previews are signed and expire; apply revalidates the exact reviewed files.
def bulk_rows(form):
 cat=form.get('category'); show=form.get('show'); scope=form.get('scope','show')
 if cat not in categories() or show is None:raise ValueError('Invalid show scope')
 with db() as c:rows=[r for r in c.execute('SELECT * FROM media WHERE show=? ORDER BY path',(show,)) if category_of(r['path'])==cat]
 if scope=='selected':
  paths=set(form.getlist('paths')); rows=[r for r in rows if r['path'] in paths]
  if len(rows)!=len(paths):raise ValueError('Selection outside show')
 elif scope.startswith('season:'):
  val=scope.split(':',1)[1]; rows=[r for r in rows if r['season'] is None or r['episode'] is None] if val=='unassigned' else [r for r in rows if r['season']==int(val) and r['episode'] is not None]
 elif scope!='show':raise ValueError('Invalid scope')
 if not rows:raise ValueError('No files selected')
 return rows

def bulk_destination(r,title,cat):
 if cat not in categories() or not title or title.startswith(('.','_')) or any(x in title for x in ('/','\\','\x00')):raise ValueError('Invalid destination')
 if r['season'] is None or r['episode'] is None or not 0<=r['season']<=999 or not 1<=r['episode']<=9999:raise ValueError('Assign season and episode first')
 p=fresh(r); dest=safe(ROOT/cat/title/f"Season {r['season']:02}"/f"{title} - S{r['season']:02}E{r['episode']:02}{p.suffix.lower()}")
 if dest==p:return dest
 if dest.exists():raise ValueError('Destination already exists')
 with db() as c:
  if c.execute('SELECT 1 FROM media WHERE path=?',(str(dest),)).fetchone():raise ValueError('Destination already indexed; rescan first')
 if any(x.is_file() and x!=p and x.name.startswith(p.stem+'.') for x in p.parent.iterdir()):raise ValueError('Possible sidecar files; move manually')
 return dest

def audio_command(r,p):
 if p.suffix.lower()!='.mkv':raise ValueError('Only MKV editing supported')
 a,s,en,sub=flags(r);cmd=['mkvpropedit',str(p)]
 for group,typ,chosen in [(a,'a',en[0] if en else None),(s,'s',sub[0] if sub and not en else None)]:
  if chosen:
   for i,t in enumerate(group,1):
    if bool(t.get('disposition',{}).get('default'))!=bool(t==chosen):cmd+=['--edit',f'track:{typ}{i}','--set',f'flag-default={int(t==chosen)}']
 return cmd

def build_plan(rows,operation,cat,title,level,backend):
 if operation not in ('scan','integrity','audio','move') or level not in ('quick','standard','deep') or backend not in ('cpu','amd','intel','nvidia'):raise ValueError('Invalid operation settings')
 actions=[];lines=[];destinations=set();blocked=0
 for r in rows:
  try:
   p=fresh(r) if operation!='scan' else safe(r['path'])
   if not p.is_file():raise ValueError('File missing')
   entry={'path':str(p),'size':r['size'],'mtime':r['mtime'],'season':r['season'],'episode':r['episode'],'show':r['show']}
   if operation=='move':
    dest=bulk_destination(r,title,cat)
    if dest==p:lines.append('SKIP (already named): '+str(p));continue
    if str(dest) in destinations:raise ValueError('Conflicting destination within selection')
    destinations.add(str(dest));entry['dest']=str(dest);lines.append(str(p)+' → '+str(dest))
   elif operation=='audio':
    if len(audio_command(r,p))==2:lines.append('SKIP (no eligible change): '+str(p));continue
    lines.append('Set English defaults: '+str(p))
   else:lines.append(operation+' '+str(p))
   actions.append(entry)
  except (ValueError,OSError) as e:blocked+=1;lines.append('BLOCKED: '+r['path']+' — '+str(e))
 return {'operation':operation,'category':cat,'title':title,'level':level,'backend':backend,'actions':actions},lines,blocked

def sign_plan(plan):
 raw=base64.urlsafe_b64encode(json.dumps(dict(plan,expires=time.time()+900),separators=(',',':')).encode()).decode()
 return raw+'.'+hmac.new(SECRET.encode(),raw.encode(),hashlib.sha256).hexdigest()

def read_plan(token):
 raw,sig=token.rsplit('.',1)
 if not hmac.compare_digest(sig,hmac.new(SECRET.encode(),raw.encode(),hashlib.sha256).hexdigest()):raise ValueError('Invalid preview signature')
 plan=json.loads(base64.urlsafe_b64decode(raw))
 if plan['expires']<time.time():raise ValueError('Preview expired; create a new preview')
 return plan

@app.post('/bulk/preview')
def bulk_preview():
 try:
  f=request.form;plan,lines,blocked=build_plan(bulk_rows(f),f.get('operation'),f.get('destination'),f.get('title','').strip(),f.get('level','quick'),f.get('backend','cpu'))
  rw=plan['operation'] in ('audio','move');can=bool(plan['actions']) and not blocked and (not rw or access_mode()=='rw' and writable())
  return {'lines':[f"{len(plan['actions'])} actions · {blocked} blocked" ]+(['Enable RW mode before applying media changes.'] if rw and not can and not blocked else [])+lines,'plan':sign_plan(plan) if can else None,'can_apply':can}
 except Exception as e:return str(e),400

def validate_plan(plan):
 with db() as c:
  rows=[]
  for entry in plan['actions']:
   r=c.execute('SELECT * FROM media WHERE path=?',(entry['path'],)).fetchone()
   if not r or any(r[k]!=entry[k] for k in ('size','mtime','season','episode','show')):raise ValueError('Library changed; create a new preview')
   rows.append(r)
 new,_,blocked=build_plan(rows,plan['operation'],plan['category'],plan['title'],plan['level'],plan['backend'])
 if blocked or new['actions']!=plan['actions']:raise ValueError('Files or destinations changed; create a new preview')
 return rows

def apply_one(r,plan):
 p=fresh(r);require_rw(p)
 if plan['operation']=='audio':
  cmd=audio_command(r,p)
  if len(cmd)==2:return
  audit('audio-before',json.dumps({'path':str(p),'tracks':json.loads(r['tracks'])}))
  subprocess.run(cmd,check=True,timeout=120)
  st=p.stat();tracks=probe(p)
  # A changed file must be rehashed before it can participate in exact duplicate detection.
  with db() as c:c.execute("UPDATE media SET size=?,mtime=?,sha='',tracks=? WHERE path=?",(st.st_size,st.st_mtime_ns,json.dumps(tracks),str(p)))
  audit('audio',str(p));return
 dest=bulk_destination(r,plan['title'],plan['category']);require_rw(p.parent)
 if dest==p:return
 dest.parent.mkdir(parents=True,exist_ok=True);require_rw(dest.parent)
 audit('move-before',json.dumps([str(p),str(dest)]));os.link(p,dest)
 try:
  # Keep original until the database transaction commits; never overwrite another file.
  with db() as c:
   c.execute('UPDATE media SET path=?,show=? WHERE path=?',(str(dest),plan['title'],str(p)))
   c.execute('DELETE FROM assignments WHERE path=?',(str(p),));c.execute('INSERT OR REPLACE INTO assignments VALUES(?,?,?)',(str(dest),r['season'],r['episode']))
   c.execute('UPDATE OR REPLACE health SET path=? WHERE path=?',(str(dest),str(p)))
 except Exception:
  dest.unlink();raise
 p.unlink();audit('move',json.dumps([str(p),str(dest)]))

def bulk_worker(plan):
 started=time.time();jid=None;CANCEL.clear();PAUSE.clear();STATUS.update(state='Bulk '+plan['operation'],phase='bulk',started=started,ended=None,done=0,total=len(plan['actions']),errors=0,skipped=0,current='')
 try:
  with db() as c:jid=c.execute("INSERT INTO jobs(started,state,done,total,errors) VALUES(?,'Running',0,?,0)",(started,len(plan['actions']))).lastrowid
  for entry in plan['actions']:
   while PAUSE.is_set() and not CANCEL.is_set():time.sleep(.2)
   if CANCEL.is_set():break
   STATUS['current']=entry['path']
   try:
    with db() as c:r=c.execute('SELECT * FROM media WHERE path=?',(entry['path'],)).fetchone()
    if not r or any(r[k]!=entry[k] for k in ('size','mtime','season','episode','show')):raise ValueError('Record changed since preview')
    apply_one(r,plan)
   except Exception as e:STATUS['errors']+=1;audit('bulk-error',entry['path']+': '+str(e))
   STATUS['done']+=1
  STATUS['state']='Cancelled' if CANCEL.is_set() else 'Bulk job complete' if not STATUS['errors'] else 'Bulk job complete with errors'
 except Exception as e:STATUS['state']='Bulk job failed: '+str(e)
 finally:
  STATUS.update(phase='idle',ended=time.time(),current='')
  try:
   if jid is not None:
    with db() as c:c.execute('UPDATE jobs SET ended=?,state=?,done=?,total=?,errors=? WHERE id=?',(STATUS['ended'],STATUS['state'],STATUS['done'],STATUS['total'],STATUS['errors'],jid))
  finally:LOCK.release()

@app.post('/bulk/apply')
def bulk_apply():
 if not LOCK.acquire(False):return 'Scan or operation in progress',409
 try:
  plan=read_plan(request.form.get('plan',''));validate_plan(plan)
  op=plan['operation'];paths=[x['path'] for x in plan['actions']]
  if op in ('audio','move'):require_rw(ROOT)
  target,args=(scan,(True,ROOT,True,paths)) if op=='scan' else (integrity_job,(ROOT,plan['level'],plan['backend'],'/dev/dri/renderD128',set(paths))) if op=='integrity' else (bulk_worker,(plan,))
  STATUS.update(state='Starting '+op,phase='starting',done=0,total=len(paths),errors=0)
  threading.Thread(target=target,args=args,daemon=True).start()
 except Exception as e:LOCK.release();STATUS.update(phase='idle');return str(e),400
 return {'started':True}

if __name__=='__main__':
 threading.Thread(target=scheduler,daemon=True).start();app.run(host='0.0.0.0',port=8099,threaded=True)
