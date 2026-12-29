extends RefCounted
const U={"food":10,"water":25,"tent":400,"compass":100}
const BALANCED_PRICES={"food":10,"water":25,"tent":150,"compass":60}
const BALANCED_WEIGHTS={"food":10,"water":25,"tent":140,"compass":40}
const BALANCED_CASH=1100
const N={"food":"食物","water":"水","tent":"帐篷","compass":"指南针"}
const MASK=0xffffffff
var g={}
var streams=[]
func pick(n,j=0):
	var x=(streams[j]+0x6d2b79f5)&MASK
	streams[j]=x
	x=((x^(x>>15))*(x|1))&MASK
	x=(x^(x+((x^(x>>7))*(x|61))))&MASK
	return int((x^(x>>14))/4294967296.0*n)
func reset(s,o,rules="classic"):
	streams=[s^19350478,0]
	g={seed=s,open=o,map=[],matrix=[],days=[[]],drifts=[0],day=0,pos=0,money=1000,food=0,water=0,gold=0,tent=0,compass=0,end="",score=null,arrival=false,history=[],extras=[]}
	if rules=="balanced":
		g.rules=rules
		g.money=BALANCED_CASH
	var pool=[]
	for i in 49:
		var k={0:"base",48:"mine",8:"rock",16:"rock",29:"rock",32:"rock",40:"cliff",41:"cliff",46:"pass",47:"pass"}.get(i,"sand")
		g.map.append(k)
		if k=="sand": pool.append(i)
	var counts=[1+pick(3),1+pick(3)]
	for j in 2:
		for i in counts[j]: g.map[pool.pop_at(pick(pool.size()))]=["village","oasis"][j]
	for i in 3:
		var a=1+pick(16)
		var b=1+pick(19-a)
		g.matrix.append([a,b,20-a-b])
	for i in 4: g.days[0].append(pick(3))
	streams[1]=pick(MASK+1)
	for d in 35:
		var row=[]
		for w in g.days[d]:
			var p=g.matrix[w]
			var r=pick(20)
			row.append(0 if r<p[0] else (1 if r<p[0]+p[1] else 2))
		g.days.append(row)
		g.drifts.append(pick(MASK+1,1)/4294967296.0)
func region(i):
	return int(i>=21)*2+int(i%7>=4)
func sky(i):
	return g.days[g.day][region(i)]
func coord(i):
	return "(%d, %d)"%[i/7,i%7]
func near(i):
	var out=[]
	for t in [i-7,i+1,i+7,i-1]:
		if t>=0 and t<49 and abs(t%7-i%7)<=1 and g.map[t] not in ["rock","cliff"]: out.append(t)
	return out
func mass():
	var m=g.gold
	var weights=BALANCED_WEIGHTS if g.get("rules")=="balanced" else U
	for k in weights: m+=g[k]*weights[k]
	return m
func item_weight(k):
	return BALANCED_WEIGHTS[k] if g.get("rules")=="balanced" else U[k]
func item_price(k):
	return (BALANCED_PRICES[k] if g.get("rules")=="balanced" else U[k])*rate()
func price():
	return 100-maxi(0,g.day-29)*10
func rate():
	return 2 if g.map[g.pos]=="village" else 1
func legal():
	var l={moves=[],buy={},actions=[]}
	if g.end!="": return l
	var place=g.map[g.pos]
	var room=1000-mass()
	for k in U:
		var gear=k in ["tent","compass"]
		if place=="base" or (place=="village" and not gear):
			l.buy[k]=min(int(g.money/item_price(k)),int(room/item_weight(k)),(1 if gear else (25 if k=="water" else 100))-g[k])
	if g.day==0:
		if g.food and g.water: l.actions.append("begin")
	else:
		l.moves=near(g.pos)
		l.actions.append("stay")
		if place=="base": l.actions.append("settle")
		if place=="mine" and mass()<=950: l.actions.append("mine")
		if g.arrival and g.water<25 and mass()<=975: l.actions.append("refill")
	return l
func record_event(msg,span):
	g.history.append({day=g.day,span=span,pos=g.pos,weather=sky(g.pos),action=msg,extra=g.extras,food=g.food,water=g.water,gold=g.gold,money=g.money,load=mass()})
	g.extras=[]
func number(x):
	return (x is int or x is float) and abs(x)<=MASK and x==int(x)
func act(q):
	var a=q.get("action")
	if a=="state": return true
	if a=="reset":
		var s=q.get("seed",randi())
		var rules=q.get("rules","classic")
		if not number(s) or not q.get("open",false) is bool or rules not in ["classic","balanced"]: return false
		reset(int(s)&MASK,q.get("open",false),rules)
		return true
	var l=legal()
	var t=q.get("target")
	if a=="buy":
		var k=q.get("item")
		var n=q.get("count",1)
		if not number(n) or n<1 or n>l.buy.get(k,0): return false
		var total=item_price(k)*int(n)
		g.money-=total
		g[k]+=int(n)
		g.extras.append("购买%s × %d，支出 %d 元"%[N[k],n,total])
		return true
	if a=="move":
		if not number(t) or int(t) not in l.moves: return false
		t=int(t)
	elif a not in l.actions: return false
	if a=="begin":
		record_event("完成整备",0)
		g.day=1
		return true
	if a=="refill":
		var n=mini(25-g.water,int((1000-mass())/25))
		g.water+=n
		g.arrival=false
		g.extras.append("绿洲取水 %d 份"%n)
		return true
	if a=="settle":
		g.score=g.money+g.gold*price()
		g.end="已结算"
		record_event("结算 %d 元"%g.score,1)
		return true
	var span=1
	var msg="原地停留"
	g.arrival=false
	if a=="move":
		msg="行进至 "+coord(t)
		if not g.compass and sky(t)==2:
			var opts=[t]+near(t)
			t=opts[int(g.drifts[g.day]*opts.size())]
			msg+=" 风暴落点 "+coord(t)
		g.pos=t
		g.arrival=g.map[t]=="oasis"
		if g.map[t]=="pass": span=2
	if a=="mine":
		g.gold+=50
		msg="采金 50 磅"
	var f=2 if a=="mine" else 1
	var food=f*(2 if sky(g.pos)==2 else 1)
	var water=f*(3 if sky(g.pos)==1 and not g.tent else 1)
	g.food=maxi(0,g.food-food)
	g.water=maxi(0,g.water-water)
	record_event(msg+" · 消耗 %d 食 %d 水"%[food,water],span)
	if not g.food or not g.water:
		g.end="给养耗尽"
		g.score=-10000
	elif g.day+span>35:
		g.day=35
		g.end="超时未结算"
		g.score=0
	else: g.day+=span
	return true
func observe():
	var v=g.duplicate()
	for k in ["days","drifts","matrix","seed"]: v.erase(k)
	if g.open:
		v.matrix=g.matrix
		v.initial=g.days[0]
	if g.end!="": v.seed=g.seed
	v.weather=sky(g.pos)
	v.region=region(g.pos)
	v.load=mass()
	v.price=price()
	v.legal=legal()
	return v
