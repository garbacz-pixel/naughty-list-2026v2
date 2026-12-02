import os, json,  secrets, hmac
import psycopg
from psycopg.rows import dict_row
from flask import Flask, request, jsonify, send_from_directory, session
app=Flask(__name__); app.secret_key=os.environ['SECRET_KEY']
PIN=os.environ['HOST_PIN']; DB=os.environ['DATABASE_URL']
Q=json.load(open(os.path.join(os.path.dirname(__file__),'questions.json')))
def db():
 return psycopg.connect(DB,row_factory=dict_row)
def init():
 with db() as c:
  c.execute('CREATE TABLE IF NOT EXISTS players (id TEXT PRIMARY KEY,name TEXT NOT NULL, answers TEXT)')
  c.execute('CREATE UNIQUE INDEX IF NOT EXISTS player_name ON players (lower(name))')
  c.execute('CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY,revealed INTEGER)')
  c.execute('INSERT INTO state VALUES (1,0) ON CONFLICT DO NOTHING')
init()
@app.get('/')
def player(): return send_from_directory('.', 'player.html')
@app.get('/host')
def host(): return send_from_directory('.', 'host.html')
@app.get('/style.css')
def style(): return send_from_directory('.', 'style.css')
@app.post('/api/login')
def login():
 if not hmac.compare_digest(str(request.json.get('pin','')),PIN): return jsonify(error='Wrong PIN'),403
 session['host']=True; return jsonify(ok=True)
@app.get('/api/state')
def state():
 with db() as c:
  revealed=bool(c.execute('SELECT revealed FROM state').fetchone()['revealed']); rows=c.execute('SELECT * FROM players').fetchall()
  me=next((r for r in rows if r['id']==session.get('player')),None)
  result=dict(revealed=revealed,questions=[q[:3] for q in Q],name=me['name'] if me else None,submitted=bool(me and me['answers']),joined=len(rows),count=sum(bool(r['answers']) for r in rows))
  if session.get('host'): result['players']=[dict(name=r['name'],submitted=bool(r['answers'])) for r in rows]
  if revealed:
   result['key']=[q[3:] for q in Q]; result['scores']=sorted([dict(name=r['name'],score=sum(a==q[3] for a,q in zip(json.loads(r['answers']),Q))) for r in rows if r['answers']],key=lambda r:-r['score']); result['answers']=json.loads(me['answers']) if me and me['answers'] else None
  return jsonify(result)
@app.post('/api/join')
def join():
 name=str(request.json.get('name','')).strip()[:40]
 if not name:return jsonify(error='Enter a name'),400
 with db() as c:
  c.execute('SELECT id FROM state WHERE id=1 FOR UPDATE')
  if c.execute('SELECT revealed FROM state').fetchone()['revealed']:return jsonify(error='Game finished'),409
  if c.execute('SELECT id FROM players WHERE id=%s',(session.get('player',''),)).fetchone():return jsonify(ok=True)
  token=secrets.token_hex(16)
  try:c.execute('INSERT INTO players VALUES (%s,%s,NULL)',(token,name))
  except psycopg.IntegrityError:c.rollback();return jsonify(error='Name already taken'),409
  session['player']=token
 return jsonify(ok=True)
@app.post('/api/submit')
def submit():
 a=request.json.get('answers');
 if not isinstance(a,list) or len(a)!=30 or any(type(x)!=int or not 0<=x<=3 for x in a):return jsonify(error='Answer all 30 questions'),400
 with db() as c:
  c.execute('SELECT id FROM state WHERE id=1 FOR UPDATE')
  if c.execute('SELECT revealed FROM state').fetchone()['revealed']:return jsonify(error='Game finished'),409
  n=c.execute('UPDATE players SET answers=%s WHERE id=%s AND answers IS NULL',(json.dumps(a),session.get('player',''))).rowcount
  if not n:return jsonify(error='Already submitted or not joined'),409
 return jsonify(ok=True)
@app.post('/api/reveal')
def reveal():
 if not session.get('host'):return jsonify(error='Host only'),403
 with db() as c:
  c.execute('SELECT id FROM state WHERE id=1 FOR UPDATE')
  if not c.execute('SELECT COUNT(*) AS n FROM players WHERE answers IS NOT NULL').fetchone()['n']:return jsonify(error='Wait for at least one submission'),409
  c.execute('UPDATE state SET revealed=1')
 return jsonify(ok=True)
@app.post('/api/reset')
def reset():
 if not session.get('host'):return jsonify(error='Host only'),403
 with db() as c:
  c.execute('SELECT id FROM state WHERE id=1 FOR UPDATE')
  c.execute('DELETE FROM players')
  c.execute('UPDATE state SET revealed=0')
 return jsonify(ok=True)
if __name__=='__main__':app.run(host='0.0.0.0',port=int(os.environ.get('PORT',8000)))
