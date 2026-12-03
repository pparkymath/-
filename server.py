from flask import Flask,request,jsonify,send_from_directory
import random,time,threading,secrets,os
from pathlib import Path
app=Flask(__name__); rooms={}; lock=threading.RLock()
def advance(r):
 for g in r['games']:
  if g['status']=='play' and time.time()>min(g['end'],g['deadline']):
   finish(r,g,None if time.time()>=g['end'] else g['players'][1-g['turn']])
 busy={p for g in r['games'] if g['status']=='play' for p in g['players']}
 for g in r['games']:
  if g['status']=='wait' and not busy.intersection(g['players']):
   g.update(status='play',end=time.time()+r['limit']*60,deadline=time.time()+r['turn']);busy.update(g['players'])
def finish(r,g,w):
 g.update(status='done',winner=w)
def game(a,b):return dict(players=[a,b],board=[0]*225,turn=0,status='wait',winner=None,last=-1)
def scores(r):
 s={p:[0,0,0] for p in r['names']}
 for g in r['games']:
  if g['status']=='done':
   for p in g['players']:s[p][0 if g['winner']==p else 2 if g['winner'] is None else 1]+=1
 return s
@app.route('/')
def index():return send_from_directory(Path(__file__).resolve().parent, 'index.html')
@app.post('/api')
def api():
 d=request.json; a=d['action']
 with lock:
  if a=='duel_create':
   name=str(d.get('name','')).strip()
   if not name:return jsonify(error='이름을 입력하세요.')
   code=secrets.token_hex(3).upper(); t=secrets.token_hex(16)
   rooms[code]=dict(names=[name],games=[],admin=secrets.token_hex(16),tokens={name:t},started=False,turn=10,limit=3,final=None,final_wins={name:0},champion=None,final_round=0,duel=True,target=2 if d.get('series')=='3' else 1)
   return jsonify(code=code,token=t)
  if a=='create':
   names=[x.strip() for x in d['names'].splitlines() if x.strip()]; k=int(d['count']);n=len(names)
   if len(set(names))!=n or k%2 or n<=k:return jsonify(error='중복 없는 학생 명단과 인원보다 작은 짝수 경기 수가 필요합니다.')
   code=secrets.token_hex(3).upper(); admin=secrets.token_hex(16); order=names[:];random.shuffle(order)
   games=[game(order[i],order[(i+j)%n]) for j in range(1,k//2+1) for i in range(n)];random.shuffle(games)
   rooms[code]=dict(names=names,games=games,admin=admin,tokens={},started=False,turn=int(d['turn']),limit=int(d['limit']),final=None,final_wins={},champion=None,final_round=0);return jsonify(code=code,token=admin)
  r=rooms.get(d.get('code')); 
  if not r:return jsonify(error='대회 코드를 확인하세요.')
  token=d.get('token'); admin=token==r['admin']; p=next((p for p,t in r['tokens'].items() if t==token),None)
  if a=='join':
   name=d.get('name');
   if r.get('duel') and len(r['names'])==1:
    if not name or name in r['names']:return jsonify(error='다른 이름을 입력하세요.')
    r['names'].append(name);t=secrets.token_hex(16);r['tokens'][name]=t;r['final_wins'][name]=0
    x,y=r['names'];r['final']=game(x,y);r['final']['status']='play';r['final_round']=1;r['started']=True
    return jsonify(token=t)
   if name not in r['names'] or name in r['tokens']:return jsonify(error='이름이 없거나 이미 접속했습니다.')
   t=secrets.token_hex(16);r['tokens'][name]=t;return jsonify(token=t)
  if not admin and not p:return jsonify(error='접속 권한이 없습니다.')
  if a=='start' and admin:
   if len(r['tokens'])!=len(r['names']):return jsonify(error='모든 학생이 접속해야 시작할 수 있습니다.')
   r['started']=True
  if r['started']:advance(r)
  if a=='final' and admin and not r['final'] and all(g['status']=='done' for g in r['games']):
   x,y=d.get('players',[None,None]);
   if x in r['names'] and y in r['names'] and x!=y:
    r['final']=game(x,y);r['final']['status']='play';r['final_wins']={x:0,y:0};r['final_round']=1
  if a=='next_final' and (admin or (r.get('duel') and p==r['names'][0])) and r['final'] and r['final']['status']=='done' and not r['champion']:
   x,y=r['final']['players'];r['final']=game(y,x);r['final']['status']='play';r['final_round']+=1
  g=r['final'] if d.get('final') else next((g for g in r['games'] if g['status']=='play' and p in g['players']),None)
  if a=='move' and g and g['status']=='play' and ((d.get('final') and (admin or (r.get('duel') and p==g['players'][g['turn']]))) or (p==g['players'][g['turn']] and not d.get('final'))):
   i=int(d['i']);b=g['board'];c=g['turn']+1
   if 0<=i<225 and not b[i]:
    b[i]=c; x,y=i%15,i//15; win=False; threes=0
    for dx,dy in [(1,0),(0,1),(1,1),(1,-1)]:
     def at(t):
      X,Y=x+t*dx,y+t*dy;return b[Y*15+X] if 0<=X<15 and 0<=Y<15 else 3
     l=h=0
     while at(l-1)==c:l-=1
     while at(h+1)==c:h+=1
     win |= h-l+1==5
     if any(all(at(t)==c for t in range(s,s+3)) and at(s-1)==at(s+3)==0 for s in [-2,-1,0]):threes+=1
     elif any(at(s-1)==at(s+4)==0 and [at(t) for t in range(s,s+4)].count(c)==3 and [at(t) for t in range(s,s+4)].count(0)==1 for s in [-3,-2,-1,0]):threes+=1
    if threes>=2 and not win:b[i]=0;return jsonify(error='쌍삼은 금지입니다.')
    g['last']=i
    if win:
     winner=g['players'][g['turn']];finish(r,g,winner)
     if d.get('final'):
      r['final_wins'][winner]+=1
      if r['final_wins'][winner]>=r.get('target',2):r['champion']=winner
    elif all(b):finish(r,g,None)
    else:g['turn']=1-g['turn'];g['deadline']=time.time()+r['turn']
  s=scores(r); done=sum(g['status']=='done' for g in r['games']);return jsonify(duel=r.get('duel',False),target=r.get('target',2),host=bool(r.get('duel') and p==r['names'][0]),admin=admin,name=p,started=r['started'],joined=len(r['tokens']),total=len(r['names']),done=done,totalgames=len(r['games']),scores=s if admin else {p:s[p]},game=g,final=r['final'],final_wins=r['final_wins'],champion=r['champion'],final_round=r['final_round'],now=time.time())
if __name__=='__main__':app.run(host='0.0.0.0',port=int(os.environ.get("PORT",8000)),threaded=True)
