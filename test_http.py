"""Real Flask HTTP tests, executed in CI with dependencies installed."""
import os, tempfile,pathlib,base64
with tempfile.TemporaryDirectory() as d:
 root=pathlib.Path(d);(root/'anime').mkdir();(root/'config').mkdir();p=root/'anime'/'test.mkv';p.write_bytes(b'media')
 os.environ.update(CONFIG_DIR=str(root/'config'),LIBRARY=str(root/'anime'),SCOUT_PASSWORD='')
 import app
 c=app.app.test_client();assert c.get('/').status_code==302;assert c.get('/setup').status_code==200
 data=dict(code='incorrect',user='admin',password='test-password-123',confirm='test-password-123',library=str(root/'anime'));assert c.post('/setup',data=data).status_code==403
 data['code']=app.setting('setup_token');assert c.post('/setup',data=data).status_code==302
 assert c.get('/').status_code==401
 auth={'Authorization':'Basic '+base64.b64encode(b'admin:test-password-123').decode()}
 for url in ('/','/settings','/scanner','/library','/jobs','/cleanup','/issues?mode=naming'):
  r=c.get(url,headers=auth);assert r.status_code==200,(url,r.status_code)
 assert c.post('/database/reset',headers=auth,data={}).status_code==403
 payload=dict(token=app.SECRET,mode='purge',confirmation='PURGE',password='test-password-123')
 app.LOCK.acquire()
 try:assert c.post('/database/reset',headers=auth,data=payload).status_code==409
 finally:app.LOCK.release()
 assert c.post('/database/reset',headers=auth,data=payload).status_code==302
 assert p.read_bytes()==b'media' and app.access_mode()=='ro'
 payload.update(token=app.SECRET,mode='factory',confirmation='RESET');assert c.post('/database/reset',headers=auth,data=payload).status_code==302
 assert c.get('/').status_code==302 and p.read_bytes()==b'media'
 print('PASS: actual Flask setup, authentication, page rendering, reset CSRF and lock enforcement')
