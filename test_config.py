import os,pathlib,sqlite3,tempfile,unittest
import config_service as cfg
class ConfigurationTests(unittest.TestCase):
 def test_purge_factory_backup(self):
  with tempfile.TemporaryDirectory() as temp:
   root=pathlib.Path(temp);media=root/'anime';media.mkdir();p=media/'episode.mkv';p.write_bytes(b'original-media');db=root/'scout.db'
   with sqlite3.connect(db) as c:
    c.execute('CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
    for table in cfg.LIBRARY_TABLES:
     c.execute('CREATE TABLE '+table+'(value TEXT)');c.execute('INSERT INTO '+table+' VALUES (?)',('old',))
    cfg.initialize(c,'admin','test-password');cfg.put(c,'access','rw');cfg.put(c,'categories','custom')
    stored=cfg.get_setting(c,'admin_hash');assert stored!='test-password' and cfg.verify_password('test-password',stored)
   backup=cfg.backup(db,root/'backups');assert backup.exists()
   with sqlite3.connect(db) as c:
    cfg.reset(c)
    for table in cfg.LIBRARY_TABLES:assert c.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]==0
    assert cfg.get_setting(c,'admin_hash')==stored and cfg.get_setting(c,'categories')=='custom' and cfg.get_setting(c,'access')=='ro'
    cfg.reset(c,True);assert not cfg.get_setting(c,'admin_hash') and cfg.get_setting(c,'setup_token')
    cfg.initialize(c,'admin','old-env-password');assert not cfg.get_setting(c,'admin_hash')
   with sqlite3.connect(backup) as c:assert c.execute('SELECT count(*) FROM media').fetchone()[0]==1
   assert p.read_bytes()==b'original-media' and list(media.iterdir())==[p]
 def test_setup_token(self):
  c=sqlite3.connect(':memory:');c.execute('CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)');cfg.initialize(c,'admin','');assert cfg.get_setting(c,'setup_token');assert not cfg.get_setting(c,'admin_hash')
if __name__=='__main__':unittest.main()
