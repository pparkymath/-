from flask import Flask,request,jsonify,send_from_directory
import random,time,threading,secrets,os
from pathlib import Path
app=Flask(__name__); rooms={}; teacher_tokens={}; attempts={}; lock=threading.RLock()
def online(r,p):return time.time()-r.get('seen',{}).get(p,0)<5
FINAL_SECONDS=180
TIE_SECONDS=180
FINAL_INTERVAL=5
def launch(r,g):
 now=time.time()
 duration=FINAL_SECONDS if g is r.get('final') else TIE_SECONDS if g.get('qualification') else r['limit']*60
 g.update(status='play',end=now+duration,deadline=now+r['turn'],pause=None)
def tick(r,g):
 if g['status']!='play':return
 now=time.time()
 if not g.get('pause') and now>=min(g['end'],g['deadline']):
  finish(r,g,g['players'][1-g['turn']] if g['deadline']<g['end'] else None);return
 missing=[p for p in g['players'] if not online(r,p)]
 if missing and not g.get('pause_used'):
  if not g.get('pause'):g['pause']=now
  if missing and now-g['pause']<30:return
 if g.get('pause'):
  delta=min(30,now-g['pause']);g['end']+=delta;g['deadline']+=delta;g['pause']=None;g['pause_used']=True
 if now>=g['deadline'] and g['deadline']<g['end']:
  finish(r,g,g['players'][1-g['turn']]);return
 if now>=g['end']:finish(r,g,None)
def advance(r):
 for g in r['games']:tick(r,g)
 if not r.get('duel') and not r['final'] and not r.get('tie'):
  busy={p for g in r['games'] if g['status']=='play' for p in g['players']}
  for g in r['games']:
   if g['status']=='wait' and not busy.intersection(g['players']) and all(online(r,p) for p in g['players']):
    launch(r,g);busy.update(g['players'])
 if r['final']:
  g=r['final'];tick(r,g)
  if g['status']=='done' and not r['champion'] and time.time()>=g.get('next_at',float('inf')):
   next_final(r)
 if not r['final'] and all(g['status']=='done' for g in r['games']):
  advance_qualification(r)
def finish(r,g,w):
 if g['status']=='done':return
 g.update(status='done',winner=w)
 if g is r['final']:
  if w:
   r['final_wins'][w]+=1
   if r['final_wins'][w]>=r.get('target',2):r['champion']=w
  if not r['champion']:g['next_at']=time.time()+FINAL_INTERVAL
def next_final(r):
 g=r['final']
 if not g or g['status']!='done' or r['champion'] or time.time()<g.get('next_at',float('inf')):return
 x,y=g['players'];r['final']=game(y,x);launch(r,r['final']);r['final_round']+=1
def game(a,b):return dict(id=secrets.token_hex(8),players=[a,b],board=[0]*225,turn=0,status='wait',winner=None,last=-1)
def scores(r):
 s={p:[0,0,0] for p in r['names']}
 for g in r['games']:
  if g['status']=='done':
   for p in g['players']:s[p][0 if g['winner']==p else 2 if g['winner'] is None else 1]+=1
 return s
def standings(players,games):
 s={p:[0,0,0] for p in players}
 for g in games:
  if g['status']!='done':continue
  for p in g['players']:
   if p in s:s[p][0 if g['winner']==p else 2 if g['winner'] is None else 1]+=1
 return s
def cutoff(players,slots,games):
 # Compare points, then wins; use head-to-head if only two are tied.
 s=standings(players,games)
 key=lambda p:(3*s[p][0]+s[p][2],s[p][0])
 order=sorted(players,key=key,reverse=True);locked=[]
 while order and len(locked)<slots:
  group=[p for p in order if key(p)==key(order[0])]
  order=order[len(group):]
  need=slots-len(locked)
  if len(group)<=need:locked.extend(group);continue
  if len(group)==2:
   a,b=group
   head=[g for g in games if g['status']=='done' and set(g['players'])==set(group)]
   wa=sum(g['winner']==a for g in head);wb=sum(g['winner']==b for g in head)
   if wa!=wb:locked.append(a if wa>wb else b);continue
  return locked,group
 return locked,[]
def set_qualifiers(r,locked,candidates):
 old=r.get('qualification',{})
 q={'locked':locked,'candidates':candidates,'slots':2-len(locked),
    'round':old.get('round',0),'status':'ready' if len(locked)==2 else 'pending'}
 if candidates:
  q['round']+=1;q['start_at']=time.time()+5
 r['qualification']=q
def start_qualification(r):
 q=r['qualification'];ps=random.sample(q['candidates'],len(q['candidates']));n=len(ps)
 # Each pair plays once; cyclic orientation balances black and white.
 games=[]
 for i in range(n):
  for j in range(i+1,n):
   a,b=(ps[i],ps[j]) if j-i<=n//2 else (ps[j],ps[i])
   g=game(a,b);g['qualification']=True;games.append(g)
 # Randomize order without changing pairings or colour balance.
 random.shuffle(games);r['tie']=games;q['status']='playing'
def advance_qualification(r):
 q=r.get('qualification')
 if q is None:
  locked,candidates=cutoff(r.get('participants',[]),2,r['games'])
  set_qualifiers(r,locked,candidates);q=r['qualification']
 if q['status']=='pending' and time.time()>=q['start_at']:
  start_qualification(r)
 if q['status']!='playing':return
 games=r['tie']
 for g in games:tick(r,g)
 if all(g['status']=='done' for g in games):
  # Preserve the last results for five seconds before resolving the cutoff.
  q['resolve_at']=q.get('resolve_at',time.time()+5)
  if time.time()>=q['resolve_at']:
   locked,candidates=cutoff(q['candidates'],q['slots'],games)
   set_qualifiers(r,q['locked']+locked,candidates)
  return
 busy={p for g in games if g['status']=='play' for p in g['players']}
 for g in games:
  if g['status']=='wait' and not busy.intersection(g['players']) and all(online(r,p) for p in g['players']):
   launch(r,g);busy.update(g['players'])
@app.route('/')
def index():return send_from_directory(Path(__file__).resolve().parent, 'index.html')
@app.post('/api')
def api():
 d=request.json; a=d['action']
 with lock:
  now=time.time()
  teacher=teacher_tokens.get(d.get('teacher_token'),0)>now
  if a=='config':return jsonify(teacher=teacher)
  if a=='teacher_login':
   pin=os.environ.get('TEACHER_PIN','')
   if len(pin)!=4 or not pin.isascii() or not pin.isdigit():return jsonify(error='Render에 TEACHER_PIN을 설정하세요.')
   key=request.remote_addr; recent=[t for t in attempts.get(key,[]) if now-t<300];attempts[key]=recent
   if len(recent)>=5:return jsonify(error='5분 후 다시 시도하세요.')
   if not secrets.compare_digest(str(d.get('pin','')),pin):
    recent.append(now);return jsonify(error='비밀번호가 틀렸습니다.')
   attempts.pop(key,None);t=secrets.token_hex(32);teacher_tokens[t]=now+43200;return jsonify(teacher_token=t)
  if a=='teacher_logout':
   teacher_tokens.pop(d.get('teacher_token'),None);return jsonify(ok=True)
  if a=='create' and not teacher:return jsonify(error='교사 인증이 필요합니다.')
  if a=='create':
   names=[x.strip() for x in d['names'].splitlines() if x.strip()]; k=int(d['count']);n=len(names)
   if len(set(names))!=n or k<1 or n*k%2 or n<=k:return jsonify(error='중복 없는 학생 명단과 인원보다 작은 경기 수 (홀수 인원은 짝수 경기 수)가 필요합니다.')
   code=secrets.token_hex(3).upper(); admin=secrets.token_hex(16); order=names[:];random.shuffle(order)
   games=[game(order[i],order[(i+j)%n]) for j in range(1,k//2+1) for i in range(n)];
   if k%2:games.extend(game(order[i],order[i+n//2]) for i in range(n//2))
   random.shuffle(games)
   rooms[code]=dict(names=names,count=k,games=games,admin=admin,tokens={},started=False,free=False,turn=int(d['turn']),limit=int(d['limit']),final=None,final_wins={},champion=None,final_round=0);return jsonify(code=code,token=admin)
  r=rooms.get(d.get('code')); 
  if not r:return jsonify(error='대회 코드를 확인하세요.')
  token=d.get('token'); admin=token==r['admin'] and teacher; p=next((p for p,t in r['tokens'].items() if t==token),None)
  if r.get('duel'):return jsonify(error='학급으로 입장하세요.')
  if a=='join':
   name=d.get('name');
   if name not in r['names']:return jsonify(error='명단에 없는 이름입니다.')
   if name in r['tokens'] and online(r,name) and token!=r['tokens'][name]:return jsonify(error='이미 접속 중입니다. 5초 후 다시 시도하세요.')
   t=secrets.token_hex(16);r['tokens'][name]=t;r.setdefault('seen',{})[name]=time.time();return jsonify(token=t)
  if not admin and not p:return jsonify(error='접속 권한이 없습니다.')
  if p:r.setdefault('seen',{})[p]=time.time()
  practice=r.setdefault('practice',[]); invites=r.setdefault('invites',{})
  for pg in practice:tick(r,pg)
  busy={x for pg in practice if pg['status']=='play' for x in pg['players']}
  enabled=bool(r.get('free')) and (not r['started'] or bool(r['champion']))
  if a=='challenge' and p:
   q=d.get('opponent')
   if not enabled or q==p or q not in r['names'] or not online(r,q) or p in busy or q in busy:return jsonify(error='대결할 수 없는 상태입니다.')
   invites[p]=(q,now+30)
  if a=='accept' and p:
   q=d.get('opponent'); inv=invites.get(q)
   if not enabled or not inv or inv[0]!=p or inv[1]<now or p in busy or q in busy or not online(r,q):return jsonify(error='신청이 만료되었거나 경기 중입니다.')
   pg=game(*random.sample([p,q],2));launch(r,pg);practice.append(pg)
   for x in list(invites):
    if x in (p,q) or invites[x][0] in (p,q):invites.pop(x,None)
  if a=='dismiss' and p:
   q=d.get('opponent'); inv=invites.get(q)
   if inv and inv[0]==p:invites.pop(q,None)
  if a=='practice_back' and p:
   r.setdefault('practice_hidden',{})[p]=d.get('game_id')
  if a=='leave':
   if p:r.setdefault('seen',{})[p]=0
   return jsonify(ok=True)
  if a=='free' and admin:
   if d.get('allow') and r['started'] and not r['champion']:return jsonify(error='진행 중인 학급 대회가 있습니다.')
   r['free']=bool(d.get('allow'))
   if not r['free']:invites.clear()
   enabled=r["free"] and (not r["started"] or bool(r["champion"]))
  if a=='start' and admin:
   if r['started']:return jsonify(error='이미 시작했습니다.')
   active=[x for x in r['names'] if online(r,x)]
   if len(active)<2:return jsonify(error='최소 2명이 접속해야 합니다.')
   r['games']=[];r['participants']=active;random.shuffle(active)
   n=len(active);k=min(r['count'],n-1)
   if n*k%2:k-=1
   r['games']=[game(active[i],active[(i+j)%n]) for j in range(1,k//2+1) for i in range(n)]
   if k%2:r['games'].extend(game(active[i],active[i+n//2]) for i in range(n//2))
   random.shuffle(r['games'])
   r['started']=True;r['free']=False;enabled=False;invites.clear()
   for pg in practice:
    if pg['status']=='play':finish(r,pg,None)
  if r['started']:advance(r)
  if a=='final' and admin and r['started'] and not r['final']:
   complete=all(g['status']=='done' for g in r['games'])
   q=r.get('qualification',{})
   if d.get('early') and not complete:
    selected=d.get('players',[])
   elif complete and q.get('status')=='ready':
    selected=q['locked']
   else:return jsonify(error='순위 결정전이 끝나야 결승전을 시작할 수 있습니다.')
   if len(selected)!=2 or len(set(selected))!=2 or not all(p in r.get('participants',[]) and online(r,p) for p in selected):
    return jsonify(error='결승 진출자 두 명의 접속을 확인하세요.')
   for g in r['games']:
    if g['status']!='done':g['status']='cancelled'
   r['tie']=[];x,y=random.sample(selected,2);r['final']=game(x,y);launch(r,r['final']);r['final_wins']={x:0,y:0};r['final_round']=1
  if a=='next_final' and admin:
   next_final(r)
  active_ties=[g for g in r.get('tie',[]) if g['status']=='play']
  tie=next((g for g in active_ties if p in g['players']),None) if p else (active_ties[0] if active_ties else None)
  g=r['final'] or tie or next((g for g in r['games'] if g['status']=='play' and p in g['players']),None)
  pg=next((x for x in reversed(practice) if p in x['players']),None)
  if pg and pg['id']==r.get('practice_hidden',{}).get(p):pg=None
  if pg and (not r['started'] or r['champion']):g=pg
  if a=='move' and g and d.get('game_id')==g['id'] and g['status']=='play' and not g.get('pause') and p==g['players'][g['turn']]:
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
    if c==1 and threes>=2 and not win:b[i]=0;return jsonify(error='흑돌은 쌍삼이 금지됩니다.')
    g['last']=i
    if win:
     winner=g['players'][g['turn']];finish(r,g,winner)
    elif all(b):finish(r,g,None)
    else:g['turn']=1-g['turn'];g['deadline']=time.time()+r['turn']
  if r['started'] and not r['final']:advance(r)
  s=scores(r); done=sum(g['status']=='done' for g in r['games']);return jsonify(duel=r.get('duel',False),target=r.get('target',2),host=bool(r.get('duel') and p==r['names'][0]),admin=admin,name=p,started=r['started'],joined=sum(online(r,x) for x in r['names']),total=len(r['names']),done=done,totalgames=len(r['games']),participants=r.get('participants',[]),activegames=sum(g['status']=='play' for g in r['games']),scores=s,online={x:online(r,x) for x in r['names']},free=bool(r.get('free')),practice=pg if (not r['started'] or r['champion']) else None,practice_enabled=enabled,available=[x for x in r['names'] if x!=p and online(r,x) and x not in busy],incoming=[x for x,v in invites.items() if v[0]==p and v[1]>=now],outgoing=invites.get(p,[None,0])[0] if invites.get(p,[None,0])[1]>=now else None,tie=tie,tie_results=r.get('tie',[]),qualification=r.get('qualification'),head=[g for g in r['games'] if g['status']=='done'],game=g,final=r['final'],final_wins=r['final_wins'],champion=r['champion'],final_round=r['final_round'],now=time.time())
if __name__=='__main__':app.run(host='0.0.0.0',port=int(os.environ.get("PORT",8000)),threaded=True)
