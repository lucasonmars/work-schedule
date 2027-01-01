import unittest, tempfile, sqlite3
from pathlib import Path
import app

class Workspace(unittest.TestCase):
 def test_workflow(self):
    tmp=tempfile.TemporaryDirectory()
    old=app.DB_PATH
    self.addCleanup(tmp.cleanup)
    self.addCleanup(setattr,app,'DB_PATH',old)
    app.DB_PATH=Path(tmp.name)/'test.db'
    app.init_db()
    db=sqlite3.connect(app.DB_PATH)
    for i in [1,2,3]:
        db.execute("insert into organizations(id,name,created_at,status) values (?,?,0,'active')",(i,str(i)))
        db.execute("insert into users(id,username,password_hash,display_name,created_at,is_admin,organization_id,status,api_key_hash) values (?,?,'x','x',0,?,?,'active',?)",(i,str(i),int(i!=3),i,app.hash_api_key('jj_test'+str(i))))
    db.commit()
    c=app.app.test_client()
    url='/api/opportunities'
    agent='/api/agent/opportunities/'
    h={'Authorization':'Bearer jj_test1','X-Workspace':'crm'}
    self.assertEqual(c.get(url).status_code,401)
    self.assertEqual(c.get(url,headers={'X-API-Key':'jj_test3'}).status_code,403)
    self.assertEqual(c.get('/opportunities',headers=h).status_code,200)
    x=c.get(url,headers=h).json
    x['data']['targets'].append(dict(id='a',机构='demo'))
    self.assertEqual(c.post(url,headers=h,json=x).status_code,200)
    self.assertEqual(c.post(url,headers=h,json=x).status_code,409)
    self.assertFalse(c.get(url,headers={'X-API-Key':'jj_test2'}).json['data']['targets'])
    self.assertEqual(len(c.get(agent+'weekly',headers=h).json['targets']),1)
    self.assertEqual(c.post(agent+'research',headers=h,json=dict(id='a',动态事实='例',来源链接='https://example.org')).status_code,200)
    self.assertFalse(c.get(agent+'weekly',headers=h).json['targets'])
    log=dict(id='1',岗位='商务',任务编号='1',任务='联系',状态='日结')
    for result in [200,409]:
        self.assertEqual(c.post(agent+'log',headers=h,json=log).status_code,result)
    self.assertEqual(len(c.get(url,headers=h).json['data']['work']),1)
    db.close()
