"""Offline season normalization. No metadata calls or file deletion."""
import re, pathlib, os, ctypes, errno
PATTERN=re.compile(r'(?:season|saison|staffel|temporada|stagione|temporada|seizoen|sezon|säsong|sesong|kausi|сезон|сезон|s)[\s._-]*(\d{1,3})',re.I)
def season_number(name, numeric=True):
 name=name.strip()
 if name.casefold() in ('specials','special','spéciales','especiales','spezialfolgen'):return 0
 m=PATTERN.fullmatch(name) or re.fullmatch(r'第\s*(\d{1,3})\s*期',name)
 if not m and numeric:m=re.fullmatch(r'(\d{1,2})',name)
 return int(m[1]) if m else None

def season_name(n):return f'season {n:02d}'

def rename_noreplace(src,dst):
 # Linux Docker: atomic rename without overwriting even if an external app races us.
 libc=ctypes.CDLL(None,use_errno=True)
 if not hasattr(libc,'renameat2'):raise OSError('renameat2 unavailable; no changes made')
 ret=libc.renameat2(-100,os.fsencode(src),-100,os.fsencode(dst),1)
 if ret:
  e=ctypes.get_errno();raise OSError(e,os.strerror(e),str(dst))

def proposals(root,rows,categories):
 root=pathlib.Path(root); candidates={}
 for r in rows:
  p=pathlib.Path(r['path'])
  try:parts=p.relative_to(root).parts
  except ValueError:continue
  offset=1 if parts[0].casefold() in {x.casefold() for x in categories} else 0
  # Only folders below a series directory; do not interpret a show title as a season.
  for i in range(offset+1,len(parts)-1):
   n=season_number(parts[i])
   if n is None or parts[i]==season_name(n):continue
   src=root.joinpath(*parts[:i+1]); dst=src.with_name(season_name(n))
   entry=candidates.setdefault(str(src),{'src':str(src),'dst':str(dst),'files':0});entry['files']+=1
 counts={}
 for x in candidates.values():counts[x['dst']]=counts.get(x['dst'],0)+1
 for x in candidates.values():
  src,dst=map(pathlib.Path,(x['src'],x['dst']))
  x['problem']=''
  if src.is_symlink() or src.resolve()!=src or not src.is_dir():x['problem']='Source missing or symlink'
  elif os.path.lexists(dst) or counts[x['dst']]>1:x['problem']='Destination conflict; manual merge required'
  elif any(pathlib.Path(y).is_relative_to(src) or src.is_relative_to(pathlib.Path(y)) for y in candidates if y!=str(src)):x['problem']='Nested season candidates; review manually'
 return sorted(candidates.values(),key=lambda x:x['src'].casefold())

def filename_issue(row):
 if row['season'] is None or row['episode'] is None:return False # counted separately as unparsed
 if not row['show']:return True
 stem=pathlib.Path(row['path']).stem
 canonical=f"{row['show']} - S{row['season']:02d}E{row['episode']:02d}"
 return not (stem==canonical or stem.startswith(canonical+' - ') or stem.startswith(canonical+' ['))

def folder_identity(path):
 # Include descendant names, types, sizes and modification timestamps; no file contents read.
 import hashlib,json,stat
 path=pathlib.Path(path); h=hashlib.sha256()
 def add(p):
  st=p.lstat();h.update(json.dumps([str(p.relative_to(path)),st.st_dev,st.st_ino,st.st_mode,st.st_size,st.st_mtime_ns],ensure_ascii=True).encode()+b'\n')
 add(path)
 def walk_error(e):raise e
 for base,dirs,files in os.walk(path,followlinks=False,onerror=walk_error):
  dirs.sort();files.sort()
  for name in dirs+files:add(pathlib.Path(base)/name)
 return h.hexdigest()
