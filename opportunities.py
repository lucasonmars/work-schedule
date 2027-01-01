"""Small, organization-scoped workspace. No access to task or finance tables."""
import json
from datetime import datetime, timedelta, timezone
from flask import request, jsonify, abort, make_response, render_template

ROLES = {'Dot':'任务分发、协调、复查、汇报','市场':'每周核查机构及招采动态，整理推广材料','商务':'人脉、引荐、报价、商机与老客户回访','专业':'需求、方案、可研、演示、交付与归档'}
LISTS = ('targets','people','deals','logs','work')


def register(app, login_required, get_db, current_user, current_org_id, can_manage_sales, extract_key):
    @app.route('/opportunities')
    @app.route('/api/opportunities', methods=['GET','POST'])
    @app.route('/api/agent/opportunities/<action>', methods=['GET','POST'])
    @login_required
    def opportunities(action=None):
        db = get_db()
        me = current_user(db)
        org = current_org_id(db)
        if not org or not can_manage_sales(me):
            abort(403)
        if action and not extract_key():
            abort(403)
        if request.path == '/opportunities':
            response = make_response(render_template('opportunities.html'))
            response.headers['Cache-Control'] = 'no-store'
            response.headers['X-Frame-Options'] = 'SAMEORIGIN'
            return response
        if request.method == 'POST':
            if not request.is_json or (request.content_length or 0) > 8000000:
                abort(400)
            if not action and request.headers.get('X-Workspace') != 'crm':
                abort(403)
            x = request.get_json()
            if not isinstance(x, dict):
                abort(400)
            db.execute('BEGIN IMMEDIATE')
        db.execute('''CREATE TABLE IF NOT EXISTS crm_state(
            org INTEGER PRIMARY KEY REFERENCES organizations(id) ON DELETE CASCADE,
            revision INTEGER NOT NULL, payload TEXT NOT NULL)''')
        row = db.execute('SELECT revision,payload FROM crm_state WHERE org=?',(org,)).fetchone()
        rev, d = (row[0],json.loads(row[1])) if row else (0,dict(roles=ROLES,**{k:[] for k in LISTS}))
        now = datetime.now(timezone(timedelta(hours=8)))
        if request.method == 'GET':
            if action == 'weekly':
                cutoff = (now.date()-timedelta(days=7)).isoformat()
                return jsonify(targets=[{k:i.get(k,'') for k in ('id','机构','产品','最近核查')} for i in d['targets'] if i.get('最近核查','')<=cutoff])
            if action:
                abort(404)
            return jsonify(rev=rev,data=d)
        if action:
            if not all(isinstance(v,str) for v in x.values()) or not x.get('id'):
                abort(400)
            if action=='log':
                if x.get('岗位') not in ROLES or not x.get('任务编号') or not x.get('任务') or x.get('状态') not in ('待办','进行中','阻塞','完成','日结'):
                    abort(400)
                if any(w['id']==x['id'] for w in d['work']):
                    abort(409)
                x.update(日期=now.date().isoformat(),记录人=me['username'])
                d['work'].append(x)
            elif action=='research':
                target=next((i for i in d['targets'] if i['id']==x['id']),None)
                if not target:
                    abort(404)
                if not x.get('动态事实') or not x.get('来源链接','').startswith(('http://','https://')):
                    abort(400)
                target.update({k:x.get(k,'') for k in ('动态事实','来源链接','机会判断')})
                target['最近核查']=now.date().isoformat()
                d['logs'].append(dict(target,类别='targets',记录人=me['username']))
            else:
                abort(404)
        else:
            if x.get('rev')!=rev:
                return jsonify(error='版本已变化，请刷新'),409
            new=x.get('data')
            if not isinstance(new,dict) or set(new)!=set(d) or not isinstance(new.get('roles'),dict) or set(new['roles'])!=set(ROLES) or not all(isinstance(v,str) for v in new['roles'].values()):
                abort(400)
            for k in LISTS:
                items=new[k]
                if not isinstance(items,list) or not all(isinstance(i,dict) and i.get('id') and all(isinstance(v,str) for v in i.values()) for i in items):
                    abort(400)
                if k in ('work','logs') and items[:len(d[k])]!=d[k]:
                    abort(409)
            d=new
        db.execute('INSERT INTO crm_state VALUES(?,?,?) ON CONFLICT(org) DO UPDATE SET revision=excluded.revision,payload=excluded.payload',(org,rev+1,json.dumps(d,ensure_ascii=False)))
        db.commit()
        return jsonify(rev=rev+1) if action else jsonify(rev=rev+1,data=d)
