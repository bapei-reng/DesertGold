extends Control
var game=preload("res://game.gd").new()
var server=TCPServer.new()
var peer
var buf=PackedByteArray()
var panel
var selected=-1
const SAVE="user://expedition.bin"
const T={"base":"大本营","mine":"金山","rock":"岩山","cliff":"绝壁","pass":"峡谷栈道","village":"村庄","oasis":"绿洲","sand":"沙漠"}
const W=["晴","高温","沙尘暴"]
func _ready():
	serif.font_names=PackedStringArray(["SimSun","Georgia"])
	serif.font_weight=700
	normal.font_names=PackedStringArray(["Microsoft YaHei"])
	art=load("res://atlas.png") if ResourceLoader.exists("res://atlas.png") and FileAccess.file_exists("res://atlas.png.import") else ImageTexture.create_from_image(Image.load_from_file("res://atlas.png"))
	if FileAccess.file_exists(SAVE):
		game.g=FileAccess.open(SAVE,FileAccess.READ).get_var()
	else: game.reset(randi(),false,"balanced")
	if "--ai" in OS.get_cmdline_user_args(): toggle()
	else: render()
func toggle():
	if server.is_listening():
		server.stop()
		peer=null
	else:
		if server.listen(17535,"127.0.0.1")!=OK: info("连接失败","端口 17535 已被占用")
	render()
func _process(_dt):
	if not server.is_listening(): return
	if not peer:
		if not server.is_connection_available(): return
		peer=server.take_connection()
		buf.clear()
	peer.poll()
	if peer.get_status()!=StreamPeerTCP.STATUS_CONNECTED:
		peer=null
		return
	var n=peer.get_available_bytes()
	if n: buf.append_array(peer.get_data(mini(n,8192))[1])
	var idx=buf.find(10)
	if idx<0:
		if buf.size()>8192: peer=null
		return
	var q=JSON.parse_string(buf.slice(0,idx).get_string_from_utf8())
	buf=buf.slice(idx+1)
	var ok=q is Dictionary and run(q)
	peer.put_data((JSON.stringify({ok=ok,state=game.observe()})+"\n").to_utf8_buffer())
func run(q):
	if not game.act(q): return false
	if q.action!="state":
		selected=-1
		close()
		render()
		if game.g.end!="": result()
	return true
const GREEN="254739"
const INK="2e372e"
const M="6b6b5b"
const LINE="cfc7b1"
const PAPER="faf7ee"
var art
var modal
var scroll
var serif=SystemFont.new()
var normal=SystemFont.new()
func _unhandled_key_input(e):
	if e.is_pressed() and not e.echo:
		if e.keycode==KEY_ESCAPE: close()
		if e.keycode==KEY_I and e.ctrl_pressed:
			toggle()
			info("本机 AI 接口","已开启 127.0.0.1:17535" if server.is_listening() else "已关闭")
func style(c,b="",r=0):
	var s=StyleBoxFlat.new()
	s.bg_color=Color(c)
	s.set_corner_radius_all(r)
	if b!="":
		s.border_color=Color(b)
		s.set_border_width_all(1)
	return s
func put(p,n,x,y,w,h):
	p.add_child(n)
	n.position=Vector2(x,y)
	n.size=Vector2(w,h)
	n.mouse_filter=Control.MOUSE_FILTER_IGNORE
	return n
func box(p,x,y,w,h,c,b="",r=0):
	var n=put(p,Panel.new(),x,y,w,h)
	n.add_theme_stylebox_override("panel",style(c,b,r))
	return n
func txt(p,x,y,s,z=14,c=INK,w=0,align=0,bold=false):
	var n=put(p,Label.new(),x,y,w,0)
	n.text=s
	n.horizontal_alignment=align
	n.add_theme_color_override("font_color",Color(c))
	n.add_theme_font_size_override("font_size",z)
	n.add_theme_font_override("font",serif if bold else normal)
	return n
func title(p,x,y,s,z=21):
	return txt(p,x,y,s,z,INK,0,0,true)
func btn(p,x,y,w,h,s,cb,kind=0,disabled=false):
	var n=put(p,Button.new(),x,y,w,h)
	n.mouse_filter=Control.MOUSE_FILTER_STOP
	n.mouse_default_cursor_shape=Control.CURSOR_POINTING_HAND
	n.text=s
	n.disabled=disabled
	n.pressed.connect(cb)
	n.add_theme_font_size_override("font_size",14)
	var col=Color(["2e372e","ffffff","fff5dc","2e372e"][kind])
	for k in ["normal","hover","pressed","disabled","focus"]:
		var st=style(["ffffff00",GREEN,"ffffff00","ffffff00"][kind],["aba58d",GREEN,"",""][kind],4)
		if k=="hover": st.bg_color=Color("eae3d0" if kind==0 else "ffffff22" if kind>1 else "32604b")
		n.add_theme_stylebox_override(k,st)
		n.add_theme_color_override("font_"+("" if k=="normal" else k+"_")+"color",col)
	if disabled: n.modulate.a=0.52
	return n
func close():
	if is_instance_valid(modal):
		modal.queue_free()
		modal=null
func dialog(s,h):
	close()
	modal=box(self,0,0,1200,800,"193128a8")
	modal.mouse_filter=Control.MOUSE_FILTER_STOP
	var d=box(modal,350,(800-h)/2,500,h,"faf7ed","b4a98c",5)
	title(d,22,19,s,24)
	btn(d,445,14,40,40,"×",close,3).add_theme_font_size_override("font_size",23)
	return d
func info(s,msg):
	var h=535 if msg.length()>180 else 255
	var d=dialog(s,h)
	var n=put(d,RichTextLabel.new(),22,70,455,h-90)
	n.mouse_filter=Control.MOUSE_FILTER_STOP
	n.add_theme_color_override("default_color",Color(M))
	n.add_theme_constant_override("line_separation",6)
	n.text=msg
func field(d,x,y,w,s):
	var n=put(d,LineEdit.new(),x,y,w,34)
	n.mouse_filter=Control.MOUSE_FILTER_STOP
	n.text=s
	n.add_theme_color_override("font_color",Color(INK))
	n.add_theme_color_override("caret_color",Color(INK))
	n.add_theme_stylebox_override("normal",style("fffcf4","b8b19c",3))
	return n
func setup():
	var d=dialog("设置新远征",380)
	txt(d,22,66,"确定后将替换本局进度。同一种子和行动序列可复现同一局。",14,M)
	txt(d,22,105,"主持人种子（整数，留空则随机）")
	var n=field(d,22,132,454,"")
	n.placeholder_text="例如 20261124"
	n.add_theme_color_override("font_placeholder_color",Color(M))
	var check=btn(d,22,177,325,36,"□  开局公开转移矩阵和四区初始天气",func(): pass,3)
	check.toggle_mode=true
	check.toggled.connect(func(on): check.text=("☑" if on else "□")+"  开局公开转移矩阵和四区初始天气")
	var balance_label="☑  平衡规则 · 开局 %d 元，装备减价减重"%game.BALANCED_CASH
	var balance=btn(d,22,219,350,34,balance_label,func(): pass,3)
	balance.toggle_mode=true
	balance.set_pressed_no_signal(true)
	balance.toggled.connect(func(on):
		balance.text=balance_label if on else "□  经典规则 · 开局 1,000 元")
	var err=txt(d,22,276,"",14,"964521")
	btn(d,22,320,94,38,"生成地图",func():
		var s=n.text.strip_edges()
		if s!="" and (not s.is_valid_int() or s.trim_prefix("-").trim_prefix("+").length()>64):
			err.text="请输入不超过 64 位的整数。"
			return
		var v=0
		for ch in s:
			if ch.is_valid_int(): v=(v*10+int(ch))&0xffffffff
		run({action="reset",seed=randi() if s=="" else v,open=check.button_pressed,
			rules="balanced" if balance.button_pressed else "classic"}),1)
func shop():
	var l=game.legal()
	var d=dialog("采购物资",115+73*l.buy.size())
	txt(d,22,62,"现金 %d 元 · 剩余载重 %d 磅。购买不占行动日。"%[game.g.money,1000-game.mass()],14,M)
	var y=99
	for k in l.buy:
		txt(d,22,y,game.N[k],16)
		var effect={"tent":" · 高温用水从 3 份降至 1 份","compass":" · 防止沙尘暴偏航"}.get(k,"")
		txt(d,22,y+26,"%d 元 / %d 磅，可购 %d%s"%[game.item_price(k),game.item_weight(k),l.buy[k],effect],14,M)
		var n=field(d,310,y+7,62,"1")
		var b=btn(d,409,y+6,68,37,"买入",purchase.bind(k,n),0,l.buy[k]==0)
		n.text_changed.connect(validate.bind(b,l.buy[k]))
		box(d,22,y+61,455,1,LINE)
		y+=73
func validate(s,b,m):
	b.disabled=not s.is_valid_int() or int(s)<1 or int(s)>m
	b.modulate.a=0.52 if b.disabled else 1
func purchase(k,n):
	if run({action="buy",item=k,count=int(n.text)}): shop()
func settle():
	var d=dialog("结算并结束远征？",180)
	var g=game.g
	txt(d,22,69,"%d 元现金 + %d 磅 × %d 元/磅 = %d 元。"%[g.money,g.gold,game.price(),g.money+g.gold*game.price()],15,M)
	btn(d,22,118,110,38,"确认结算",run.bind({action="settle"}),1)
func result():
	var g=game.g
	var d=dialog(g.end,255)
	title(d,22,70,"最终得分　%d"%g.score)
	txt(d,22,110,"%d 元现金 + %d 磅 × %d 元/磅"%[g.money,g.gold,game.price()] if g.end=="已结算" else ("当天消耗后水或食物归零。" if g.score<0 else "第 35 日结束，尚未在大本营执行结算。"),14,M)
	txt(d,22,147,"复盘种子　%d"%g.seed,14,M)
	btn(d,22,194,127,38,"查看行军日志",history)
	btn(d,157,194,120,38,"设置新远征",setup,1)


func history():
	var s="\n".join(game.g.extras)
	for e in game.g.history:
		s="第 %d 日  %s  %s  %s  %s\n食 %d　水 %d　金 %d　现金 %d　负重 %d\n\n"%[e.day,game.coord(e.pos),W[e.weather]," ".join(e.extra),e.action,e.food,e.water,e.gold,e.money,e.load]+s
	info("行军日志",s if s else "尚无记录")
func model():
	var s="次日概率　　　 晴　　 高温　 沙尘暴\n"
	for i in 3:
		var row=game.g.matrix[i]
		s+="%s　　 %d%%　　 %d%%　　 %d%%\n"%[W[i],row[0]*5,row[1]*5,row[2]*5]
	s+="\n初始天气（西北、东北、西南、东南）\n"
	for w in game.g.days[0]: s+=W[w]+"　"
	info("天气转移矩阵",s)
func choose(i):
	selected=i
	render()
func render():
	var offset=0
	if scroll:
		offset=scroll.scroll_vertical
		remove_child(scroll)
		scroll.queue_free()
	scroll=ScrollContainer.new()
	add_child(scroll)
	scroll.size=Vector2(1200,800)
	scroll.horizontal_scroll_mode=ScrollContainer.SCROLL_MODE_DISABLED
	panel=Control.new()
	scroll.add_child(panel)
	panel.mouse_filter=Control.MOUSE_FILTER_IGNORE
	var p=panel
	var g=game.g
	var save_file=FileAccess.open(SAVE,FileAccess.WRITE)
	if save_file:
		save_file.store_var(g)
	var l=game.legal()
	box(p,0,0,1200,1120,"f3efe4")
	box(p,0,0,1200,60,"223e33")
	txt(p,47,8,"✥",31,"dbc18a")
	txt(p,88,14,"沙 漠 掘 金",23,"fff5dc",0,0,true)
	btn(p,941,10,111,40,"ⓘ 游戏手册",func(): info("远征手册 · v2.0",FileAccess.get_file_as_string("res://rules.txt")),2)
	btn(p,1052,10,96,40,"⟳ 新远征",setup,2)
	txt(p,42,83,"F I E L D   A T L A S　/　单智能体 v2.0",11,"847047")
	title(p,42,99,"远 征 指 挥 台",35)
	txt(p,1040,96,"%02d"%g.day,38,GREEN,54,2)
	txt(p,1100,119,"/ 35 日",14,M)
	box(p,42,163,776,578,PAPER,LINE)
	title(p,61,178,"沙海地图")
	box(p,664,178,135,31,"ede4cc","",16)
	txt(p,664,183,["Ⅰ 西北","Ⅱ 东北","Ⅲ 西南","Ⅳ 东南"][game.region(g.pos)]+" · "+W[game.sky(g.pos)],14,"725b34",135,1)
	box(p,43,224,774,476,"e4d6b6")
	for j in 7:
		txt(p,76+j*104,235,str(j),12,"736449",103,1)
		txt(p,50,275+j*61,str(j),12,"736449",24,1)
	var kinds=["sand","base","rock","cliff","mine","pass","village","oasis"]
	for i in 49:
		var k=g.map[i]
		var x=76+i%7*104
		var y=255+i/7*61
		var tile=put(p,TextureRect.new(),x,y,103,60)
		tile.expand_mode=TextureRect.EXPAND_IGNORE_SIZE
		tile.size=Vector2(103,60)
		var a=AtlasTexture.new()
		a.atlas=art
		a.region=Rect2(i%7*180,(kinds.find(k)*7+i/7)*108,180,108)
		tile.texture=a
		if k!="sand":
			var w=T[k].length()*13+9
			box(p,x+(103-w)/2,y+40,w,20,"f8e8c7dd","",3)
			txt(p,x,y+41,T[k],13,"4e422e",103,1,true)
		if i%7==4: box(p,x,y,3,61,"8c846a")
		if i/7==3: box(p,x,y,104,3,"8c846a")
		if i==g.pos: txt(p,x+5,y+2,"●",15,"1e493a")
		var b=btn(p,x,y,103,60,"",choose.bind(i),3)
		b.tooltip_text=T[k]+" "+game.coord(i)
		for state in ["normal","hover","pressed"]:
			var st=style("ffffff18" if state=="hover" else "ffffff00","254c3e" if i==g.pos else ("aa642c" if selected==i else "a48b5833"))
			if i==g.pos or selected==i: st.set_border_width_all(3)
			b.add_theme_stylebox_override(state,st)
	txt(p,58,711,"● 当前位置",13,GREEN)
	txt(p,149,711,"粗线 · 天气区界　　 岩山 / 绝壁 · 禁行　　 栈道 · 2 日",13,M)
	box(p,834,163,324,277,PAPER,LINE)
	title(p,853,178,"随行物资")
	txt(p,1044,185,"I N V E N T O R Y",11,"847047")
	for i in 4:
		var x=853+i%3*98
		var y=219+i/3*56
		txt(p,x,y,["现金","食物","水","黄金"][i],13,M)
		var v=str([g.money,g.food,g.water,g.gold][i])
		title(p,x,y+18,v)
		txt(p,x+v.length()*13+4,y+25,["元","份","份","磅"][i],15)
	txt(p,853,339,"装备　"+("帐篷、指南针" if g.tent and g.compass else ("帐篷" if g.tent else ("指南针" if g.compass else "无"))),14,M)
	box(p,853,373,286,1,LINE)
	txt(p,853,383,"驼队负重",13)
	txt(p,853,383,"%d / 1000 磅"%game.mass(),13,INK,286,2)
	box(p,853,408,286,6,"deded8",LINE,3)
	box(p,853,408,286*game.mass()/1000.0,6,"75825a","",3)
	var card=box(p,834,452,324,194,PAPER,LINE)
	txt(p,853,468,"F I E L D   A C T I O N　/　行动",11,"847047")
	title(p,853,486,("驻地" if g.day else "准备日")+" · "+T[g.map[g.pos]]+" "+game.coord(g.pos))
	var actions=[]
	var hint="在营地备齐水和食物后出发。"
	if g.end!="":
		hint=g.end+" · 得分 "+str(g.score)
		actions.append(["查看结算",result,1,false])
	elif not g.day:
		actions.append(["采购物资",shop,1,false])
		actions.append(["结束准备，进入第 1 日",run.bind({action="begin"}),0,"begin" not in l.actions])
	else:
		hint="点击相邻格行军。原地停留将消耗 %d 食物、%d 水。"%[2 if game.sky(g.pos)==2 else 1,3 if game.sky(g.pos)==1 and not g.tent else 1]
		if selected>=0 and selected!=g.pos:
			hint=T[g.map[selected]]+" "+game.coord(selected)+" · "
			if selected in l.moves:
				hint+="预计耗时 %d 日。"%[2 if g.map[selected]=="pass" else 1]
				actions.append(["行进至 "+game.coord(selected),run.bind({action="move",target=selected}),1,false])
			else: hint+="请选择相邻的可通行格。"
		if l.buy.size(): actions.append(["采购物资",shop,0,false])
		if g.arrival: actions.append(["免费补水",run.bind({action="refill"}),1,"refill" not in l.actions])
		if g.pos==48: actions.append(["采金 50 磅 · 双倍消耗",run.bind({action="mine"}),1,"mine" not in l.actions])
		if g.pos==0: actions.append(["在营地结算",settle,1,false])
		actions.append(["原地停留 1 日",run.bind({action="stay"}),0,false])
	if g.open: actions.append(["查看公开天气模型",model,0,false])
	var h=txt(p,853,521,hint,14,M,286)
	h.autowrap_mode=TextServer.AUTOWRAP_WORD_SMART
	h.size.x=286
	var yy=554 if hint.length()<20 else 577
	for row in actions:
		btn(p,853,yy,286,38,row[0],row[1],row[2],row[3])
		yy+=44
	card.size.y=yy+10-452
	yy+=22
	box(p,834,yy,324,113,PAPER,LINE)
	title(p,853,yy+14,"当日金价")
	txt(p,1037,yy+19,"%d 元 / 磅"%game.price(),16,INK,102,2,true)
	txt(p,853,yy+51,"第 29 日前及当日为 100 元/磅，此后每天降\n10 元。",14,M)
	yy=maxi(741,yy+113)+15
	box(p,42,yy,1116,114,PAPER,LINE)
	title(p,61,yy+18,"行军日志")
	btn(p,1047,yy+15,92,38,"查看全部",history)
	box(p,43,yy+68,1114,1,LINE)
	txt(p,61,yy+80,g.extras.back() if g.extras else ("第 %d 日 · "%g.history.back().day+g.history.back().action if g.history else "准备日 · 驼队在大本营等待采购。"),14,M)
	txt(p,42,yy+128,"在 35 个行动日内回到大本营，主动结算黄金与现金。",13,M)
	p.custom_minimum_size=Vector2(1180,yy+186)
	scroll.set_deferred("scroll_vertical",offset)



