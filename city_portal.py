import os, json, re, base64, mimetypes
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, render_template_string

city_bp = Blueprint("city_portal", __name__)

CATEGORIES = {
    "Дороги и тротуары": ["дорог", "ям", "асфальт", "тротуар", "переход", "разметк"],
    "ЖКХ и отопление": ["отоплен", "батар", "вода", "труб", "канализ", "подвал", "жкх"],
    "Мусор и уборка": ["мусор", "свалк", "контейнер", "уборк", "гряз", "снег"],
    "Освещение": ["фонар", "свет", "освещ"],
    "Транспорт": ["автобус", "маршрут", "останов", "транспорт", "пробк"],
    "Дворы и благоустройство": ["двор", "детск", "площадк", "лавочк", "дерев", "парк"]
}
SEED = [
 {"id":1,"title":"Разбитый тротуар у остановки","text":"На подходе к остановке глубокие ямы, после дождя всё залито водой.","category":"Дороги и тротуары","district":"Центральный","address":"ул. Советская, Саранск","lat":54.1872,"lng":45.1838,"votes":38,"status":"На контроле","date":"Сегодня","photo":None},
 {"id":2,"title":"Не горят фонари во дворе","text":"Вечером темно возле детской площадки, несколько фонарей не работают.","category":"Освещение","district":"Юго-Западный","address":"ул. Победы, Саранск","lat":54.1715,"lng":45.1582,"votes":26,"status":"Новая","date":"Вчера","photo":None},
 {"id":3,"title":"Переполнены мусорные контейнеры","text":"Контейнерная площадка переполнена, мусор лежит рядом.","category":"Мусор и уборка","district":"Химмаш","address":"ул. Косарева, Саранск","lat":54.1765,"lng":45.2050,"votes":21,"status":"Новая","date":"Вчера","photo":None},
 {"id":4,"title":"Холодные батареи в подъезде","text":"Жители сообщают о слабом отоплении в доме.","category":"ЖКХ и отопление","district":"Северо-Восточный","address":"пр-т 50 лет Октября, Саранск","lat":54.1950,"lng":45.1950,"votes":17,"status":"Передано","date":"2 дня назад","photo":None}
]
rows = list(SEED)

def classify(text):
    low = (text or "").lower()
    scores = {cat: sum(1 for word in words if word in low) for cat, words in CATEGORIES.items()}
    cat = max(scores, key=scores.get)
    if scores[cat] == 0: cat = "Другое"
    urgent_words = ["авари", "опасн", "провал", "искрит", "затоп", "обруш", "нет отопления"]
    priority = "Высокий" if any(w in low for w in urgent_words) else ("Средний" if cat != "Другое" else "Нужно уточнить")
    return cat, priority

PAGE = r"""
<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Город на контроле — Саранск</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>
:root{--ink:#17243a;--muted:#6b7890;--blue:#2457e6;--bg:#f4f6fb;--line:#e6eaf2}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:Manrope,Arial,sans-serif}a{color:inherit;text-decoration:none}.wrap{max-width:1180px;margin:auto;padding:0 22px}.top{background:#fff;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:500}.nav{height:72px;display:flex;align-items:center;justify-content:space-between}.brand{display:flex;gap:12px;align-items:center;font-weight:800;font-size:18px}.logo{width:38px;height:38px;border-radius:12px;background:var(--blue);color:#fff;display:grid;place-items:center;font-size:20px}.navlinks{display:flex;gap:25px;color:var(--muted);font-size:13px;font-weight:700}.btn{border:0;border-radius:12px;background:var(--blue);color:#fff;padding:13px 18px;font:700 14px Manrope;cursor:pointer}.hero{padding:48px 0 32px;background:linear-gradient(120deg,#101e39,#193c77);color:#fff}.heroGrid{display:grid;grid-template-columns:1.15fr .85fr;gap:30px;align-items:center}.eyebrow{font-size:12px;letter-spacing:1.6px;text-transform:uppercase;color:#9eb8ff;font-weight:800}.hero h1{font-size:clamp(34px,5vw,56px);line-height:1.05;letter-spacing:-2px;margin:14px 0}.hero p{color:#d5def2;line-height:1.7;max-width:610px}.heroCard{background:#ffffff12;border:1px solid #ffffff25;border-radius:22px;padding:24px}.heroCard b{font-size:35px;display:block}.heroCard span{color:#c6d5f3;font-size:13px}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:24px}.stat{background:#ffffff12;border-radius:14px;padding:14px}.stat strong{font-size:22px;display:block}.stat small{color:#c6d5f3}.section{padding:36px 0}.sectionHead{display:flex;justify-content:space-between;align-items:end;gap:20px;margin-bottom:18px}.section h2{font-size:26px;margin:0 0 6px;letter-spacing:-.7px}.sub{color:var(--muted);font-size:13px}.grid{display:grid;grid-template-columns:1fr 340px;gap:18px}.panel,.card{background:#fff;border:1px solid var(--line);border-radius:18px;box-shadow:0 8px 26px #1c31500a}.panel{padding:18px}#map{height:440px;border-radius:14px;overflow:hidden}.filters{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px}.chip{border:1px solid var(--line);background:#fff;color:var(--muted);padding:8px 12px;border-radius:999px;font:700 12px Manrope;cursor:pointer}.chip.active{background:#eaf0ff;border-color:#b9caff;color:var(--blue)}.issue{padding:16px;border-bottom:1px solid var(--line)}.issue:last-child{border:0}.issueTop{display:flex;justify-content:space-between;gap:10px}.issue h3{margin:0 0 7px;font-size:15px}.issue p{margin:0 0 10px;color:var(--muted);font-size:13px;line-height:1.5}.tag{display:inline-block;padding:5px 8px;border-radius:7px;background:#eef3ff;color:#3159b7;font-size:10px;font-weight:800}.meta{font-size:11px;color:var(--muted);display:flex;gap:12px;flex-wrap:wrap}.vote{border:1px solid var(--line);background:#fff;border-radius:10px;padding:7px 10px;cursor:pointer;font:700 12px Manrope}.rank{display:flex;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--line)}.rank:last-child{border:0}.num{width:30px;height:30px;background:#eef3ff;color:var(--blue);border-radius:9px;display:grid;place-items:center;font-weight:800}.rank b{font-size:13px}.rank small{display:block;color:var(--muted);margin-top:3px}.formGrid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.field{display:flex;flex-direction:column;gap:6px}.field.full{grid-column:1/-1}.field label{font-size:12px;font-weight:800}.field input,.field textarea,.field select{width:100%;border:1px solid var(--line);border-radius:11px;padding:12px;font:14px Manrope;background:#fff}.field textarea{min-height:100px;resize:vertical}.notice{font-size:11px;color:var(--muted);line-height:1.5}.footer{padding:28px 0;color:var(--muted);font-size:12px;border-top:1px solid var(--line)}.status{font-size:10px;font-weight:800;color:#18794e;background:#e8f7ef;padding:5px 8px;border-radius:7px}.toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:#17243a;color:white;padding:13px 18px;border-radius:12px;display:none;z-index:999}
@media(max-width:800px){.heroGrid,.grid{grid-template-columns:1fr}.navlinks{display:none}.hero{padding:34px 0}.heroCard{display:none}.stats{grid-template-columns:repeat(3,1fr)}#map{height:330px}.sectionHead{align-items:start;flex-direction:column}.formGrid{grid-template-columns:1fr}.field.full{grid-column:auto}}
@media(max-width:600px){
 body{font-size:14px}.wrap{padding:0 14px}.nav{height:auto;min-height:62px;gap:10px}.brand{font-size:13px;gap:8px}.logo{width:32px;height:32px;border-radius:10px}.nav .btn{font-size:11px;padding:10px 11px;white-space:nowrap}
 .hero{padding:28px 0 24px}.hero h1{font-size:34px;letter-spacing:-1.3px;line-height:1.08}.hero p{font-size:13px;line-height:1.55}.stats{gap:7px;margin-top:18px}.stat{padding:10px 8px}.stat strong{font-size:18px}.stat small{font-size:10px}
 .section{padding:25px 0}.section h2{font-size:22px}.sectionHead{margin-bottom:13px}.grid{gap:12px}.panel{padding:12px;border-radius:14px}#map{height:260px}.filters{gap:6px}.chip{padding:8px 10px;font-size:11px}
 .issue{padding:13px 0}.issueTop{gap:8px}.issue h3{font-size:14px}.issue p{font-size:12px}.meta{font-size:10px;gap:7px}.vote{padding:7px 9px;white-space:nowrap}
 .formGrid{gap:12px}.field input,.field textarea,.field select{font-size:16px;padding:13px;border-radius:10px}.field label{font-size:13px}.field textarea{min-height:115px}.btn{min-height:46px;padding:13px 16px;font-size:14px}
 .notice{font-size:10px}.footer{padding:20px 0}.sectionHead .status{align-self:flex-start}
}

</style></head><body>
<div class="top"><div class="wrap nav"><div class="brand"><div class="logo">Г</div><div>ГОРОД НА КОНТРОЛЕ<small style="display:block;color:#8390a5;font-size:10px;letter-spacing:1px">САРАНСК · ОБЩЕСТВЕННЫЙ МОНИТОРИНГ</small></div></div><div class="navlinks"><a href="#mapSection">Карта проблем</a><a href="#topProblems">Рейтинг</a><a href="#reports">Обращения</a></div><a class="btn" href="#send">Сообщить о проблеме</a></div></div>
<header class="hero"><div class="wrap heroGrid"><div><div class="eyebrow">Городская платформа обратной связи</div><h1>Проблемы города<br>не должны быть невидимыми.</h1><p>Сообщайте о ямах, мусоре, освещении, ЖКХ и других проблемах. Объединяем похожие обращения, показываем их на карте и помогаем жителям видеть общую картину.</p><a class="btn" href="#send" style="background:#fff;color:#214bd0">Добавить обращение →</a><div class="stats"><div class="stat"><strong id="countAll">4</strong><small>сообщений</small></div><div class="stat"><strong id="countTopics">6</strong><small>направлений</small></div><div class="stat"><strong>24/7</strong><small>приём обращений</small></div></div></div><div class="heroCard"><div class="eyebrow">Городской пульс</div><b>Каждое сообщение<br>имеет значение.</b><p style="font-size:13px">Алгоритм предварительно определяет тему и приоритет обращения. Жители могут поддержать уже опубликованную проблему.</p><div style="border-top:1px solid #ffffff30;padding-top:14px;font-size:12px;color:#d4def2">● Карта обращений<br><br>● Повторяющиеся проблемы<br><br>● Рейтинг по голосам жителей</div></div></div></header>
<section class="section" id="mapSection"><div class="wrap"><div class="sectionHead"><div><h2>Проблемы на карте</h2><div class="sub">География обращений по районам Саранска</div></div><span class="status">● ДЕМО-ДАННЫЕ</span></div><div class="grid"><div class="panel"><div class="filters" id="filters"><button class="chip active" data-cat="Все">Все проблемы</button><button class="chip" data-cat="Дороги и тротуары">Дороги</button><button class="chip" data-cat="ЖКХ и отопление">ЖКХ</button><button class="chip" data-cat="Мусор и уборка">Мусор</button><button class="chip" data-cat="Освещение">Освещение</button><button class="chip" data-cat="Транспорт">Транспорт</button></div><div id="map"></div></div><div class="panel" id="topProblems"><h3 style="margin:2px 0 4px">Что беспокоит город</h3><div class="sub">По числу обращений и поддержке жителей</div><div id="ranking" style="margin-top:12px"></div><p class="notice">Рейтинг демонстрационный. В рабочей версии он будет строиться по реальным обращениям с защитой от накрутки.</p></div></div></div></section>
<section class="section" id="reports" style="padding-top:0"><div class="wrap"><div class="sectionHead"><div><h2>Последние обращения</h2><div class="sub">Сообщения жителей, сгруппированные по темам</div></div></div><div class="panel" id="list"></div></div></section>
<section class="section" id="send"><div class="wrap"><div class="sectionHead"><div><h2>Сообщить о проблеме</h2><div class="sub">Опишите ситуацию, укажите место и приложите фотографию</div></div></div><div class="panel"><form id="reportForm"><div class="formGrid"><div class="field"><label>Кратко: что случилось?</label><input name="title" required maxlength="100" placeholder="Например, не горят фонари"></div><div class="field"><label>Район</label><select name="district"><option>Центральный</option><option>Юго-Западный</option><option>Северо-Восточный</option><option>Химмаш</option><option>Светотехстрой</option><option>Другой район</option></select></div><div class="field full"><label>Подробности</label><textarea name="text" required maxlength="1500" placeholder="Что произошло? Как давно? Кому это мешает?"></textarea></div><div class="field"><label>Адрес или ориентир</label><input name="address" required placeholder="Улица, дом, ориентир"></div><div class="field"><label>Категория (можно оставить автоопределение)</label><select name="category"><option value="">Определить автоматически</option><option>Дороги и тротуары</option><option>ЖКХ и отопление</option><option>Мусор и уборка</option><option>Освещение</option><option>Транспорт</option><option>Дворы и благоустройство</option><option>Другое</option></select></div><div class="field"><label>Фото (необязательно)</label><input name="photo" type="file" accept="image/jpeg,image/png,image/webp" capture="environment"></div><div class="field full"><label>Местоположение <span style="font-weight:500;color:#718096">(необязательно)</span></label><div style="display:flex;gap:9px;flex-wrap:wrap"><button class="btn" type="button" id="locateBtn" style="background:#eaf0ff;color:#2457e6">◎ Определить автоматически</button><button class="chip" type="button" id="clearLoc">Убрать метку</button></div><div id="locStatus" class="notice" style="margin-top:5px">Можно отправить обращение только с адресом — геолокация не обязательна.</div><input type="hidden" name="lat"><input type="hidden" name="lng"></div><div class="field full"><label style="display:flex;gap:9px;align-items:flex-start;font-weight:500"><input type="checkbox" required style="width:auto;margin:2px 0"> Подтверждаю, что в сообщении нет чужих персональных данных и согласен на публикацию обращения после проверки.</label></div></div><div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap;margin-top:16px"><button class="btn" type="submit">Отправить обращение</button><span class="notice">Пока это демонстрационный прототип: не направляет жалобы в администрацию и не является официальным государственным сервисом.</span></div></form></div></div></section>
<footer class="footer"><div class="wrap">«Город на контроле» — независимый демонстрационный городской портал. Не является сайтом администрации Саранска или государственным сервисом.</div></footer><div class="toast" id="toast"></div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script><script>
let data=[];
const map=L.map('map').setView([54.187,45.183],13);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© OpenStreetMap'}).addTo(map);
let markers=[];
function pinColor(cat){return cat==='Дороги и тротуары'?'#e05b45':cat==='Освещение'?'#e4a52c':cat==='Мусор и уборка'?'#279b75':'#315de3'}
function draw(cat='Все'){markers.forEach(m=>map.removeLayer(m));markers=[];data.filter(x=>cat==='Все'||x.category===cat).forEach(x=>{if(x.lat&&x.lng){let m=L.circleMarker([x.lat,x.lng],{radius:9,color:'#fff',weight:2,fillColor:pinColor(x.category),fillOpacity:1}).addTo(map).bindPopup('<b>'+esc(x.title)+'</b><br>'+esc(x.address)+'<br><small>'+esc(x.category)+' · '+x.votes+' поддержали</small>');markers.push(m)}})}
function esc(s){return String(s||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function render(){document.getElementById('countAll').textContent=data.length;document.getElementById('list').innerHTML=data.slice().sort((a,b)=>b.votes-a.votes).map(x=>'<div class="issue"><div class="issueTop"><div><h3>'+esc(x.title)+'</h3><p>'+esc(x.text)+'</p><span class="tag">'+esc(x.category)+'</span> <span class="status">'+esc(x.status)+'</span>'+(x.photo?'<div style="margin:12px 0"><img src="'+x.photo+'" alt="Фото обращения" style="max-width:220px;max-height:150px;object-fit:cover;border-radius:10px"></div>':'')+'<div class="meta" style="margin-top:9px"><span>⌖ '+esc(x.address)+'</span><span>'+esc(x.date)+'</span><span>Приоритет: '+esc(x.priority||'Средний')+'</span></div></div><button class="vote" onclick="vote('+x.id+')">▲ '+x.votes+'</button></div></div>').join('');let counts={};data.forEach(x=>counts[x.category]=(counts[x.category]||0)+1);document.getElementById('ranking').innerHTML=Object.entries(counts).sort((a,b)=>b[1]-a[1]).slice(0,5).map((x,i)=>'<div class="rank"><div class="num">'+(i+1)+'</div><div><b>'+esc(x[0])+'</b><small>'+x[1]+' обращений · тема</small></div></div>').join('')||'<p class="sub">Пока нет обращений</p>';draw(document.querySelector('.chip.active')?.dataset.cat||'Все')}
async function load(){try{let r=await fetch('/city/api/reports');data=await r.json()}catch(e){data=[]}render()}
async function vote(id){try{let r=await fetch('/city/api/vote/'+id,{method:'POST'});let j=await r.json();if(j.ok){let x=data.find(a=>a.id===id);if(x)x.votes=j.votes;render()}else toast(j.error||'Не удалось поддержать')}catch(e){toast('Ошибка соединения')}}
function toast(t){let el=document.getElementById('toast');el.textContent=t;el.style.display='block';setTimeout(()=>el.style.display='none',3200)}
document.querySelectorAll('.chip[data-cat]').forEach(b=>b.onclick=()=>{document.querySelectorAll('.chip[data-cat]').forEach(x=>x.classList.remove('active'));b.classList.add('active');draw(b.dataset.cat)});
const locateBtn=document.getElementById('locateBtn'),locStatus=document.getElementById('locStatus'),latInput=document.querySelector('[name="lat"]'),lngInput=document.querySelector('[name="lng"]');
locateBtn.onclick=()=>{if(!navigator.geolocation){locStatus.textContent='Браузер не поддерживает определение местоположения. Укажите адрес вручную.';return}locateBtn.disabled=true;locateBtn.textContent='Определяем…';locStatus.textContent='Разрешите доступ к местоположению, если телефон спросит.';navigator.geolocation.getCurrentPosition(pos=>{latInput.value=pos.coords.latitude;lngInput.value=pos.coords.longitude;locStatus.textContent='✓ Местоположение добавлено. Можно отправлять обращение.';locateBtn.textContent='✓ Местоположение определено';locateBtn.disabled=false},err=>{locStatus.textContent=err.code===1?'Доступ запрещён. Ничего страшного — отправьте обращение с указанным адресом.':'Не удалось определить место. Можно отправить обращение с адресом.';locateBtn.textContent='◎ Попробовать ещё раз';locateBtn.disabled=false},{enableHighAccuracy:true,timeout:10000,maximumAge:60000})};
document.getElementById('clearLoc').onclick=()=>{latInput.value='';lngInput.value='';locStatus.textContent='Метка удалена. Адреса достаточно для отправки.';locateBtn.textContent='◎ Определить автоматически'};
document.getElementById('reportForm').onsubmit=async e=>{e.preventDefault();let f=e.target,fd=new FormData(f);try{let r=await fetch('/city/api/reports',{method:'POST',body:fd});let j=await r.json();if(!r.ok)throw Error(j.error||'Ошибка отправки');f.reset();toast('Обращение добавлено в демонстрационный список');await load();document.getElementById('reports').scrollIntoView({behavior:'smooth'})}catch(err){toast(err.message)}};
load();
</script></body></html>
"""

def _db():
    import sqlite3
    conn=sqlite3.connect(os.environ.get("CITY_DB_PATH","/tmp/city_portal.sqlite3"))
    conn.row_factory=sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS city_reports(
      id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,text TEXT,category TEXT,district TEXT,address TEXT,
      lat REAL,lng REAL,votes INTEGER DEFAULT 0,status TEXT DEFAULT 'Новая',created_at TEXT,photo TEXT,priority TEXT)""")
    conn.commit()
    return conn

def _all():
    conn=_db()
    try:
        stored=[dict(r) for r in conn.execute("SELECT * FROM city_reports ORDER BY id DESC")]
    finally: conn.close()
    for row in stored:
        row['id'] = int(row['id']) + len(SEED)
    return SEED + stored

@city_bp.get("/city")
def city_home():
    return render_template_string(PAGE)

@city_bp.get("/city/api/reports")
def city_reports():
    return jsonify(_all())

@city_bp.post("/city/api/reports")
def city_add_report():
    title=(request.form.get("title") or "").strip()
    body=(request.form.get("text") or "").strip()
    address=(request.form.get("address") or "").strip()
    if not title or not body or not address:
        return jsonify(error="Заполните заголовок, описание и адрес"),400
    cat, priority=classify(title+" "+body)
    cat=request.form.get("category") or cat
    photo=None
    f=request.files.get("photo")
    if f and f.filename:
        if f.mimetype not in ("image/jpeg","image/png","image/webp") or len(f.read())>2*1024*1024:
            return jsonify(error="Фото должно быть JPG, PNG или WebP до 2 МБ"),400
        f.seek(0); photo="data:"+f.mimetype+";base64,"+base64.b64encode(f.read()).decode()
    try: lat=float(request.form.get("lat") or 0) or None
    except: lat=None
    try: lng=float(request.form.get("lng") or 0) or None
    except: lng=None
    conn=_db()
    try:
        cur=conn.execute("INSERT INTO city_reports(title,text,category,district,address,lat,lng,created_at,photo,priority) VALUES(?,?,?,?,?,?,?,?,?,?)",
          (title,body,cat,request.form.get("district",""),address,lat,lng,datetime.now(timezone.utc).isoformat(),photo,priority))
        conn.commit(); rid=cur.lastrowid
    finally: conn.close()
    return jsonify(ok=True,id=rid,category=cat,priority=priority),201

@city_bp.post("/city/api/vote/<int:rid>")
def city_vote(rid):
    conn=_db()
    try:
        if rid<=len(SEED):
            SEED[rid-1]["votes"]+=1
            return jsonify(ok=True,votes=SEED[rid-1]["votes"])
        cur=conn.execute("UPDATE city_reports SET votes=votes+1 WHERE id=?",(rid-len(SEED),))
        conn.commit()
        if not cur.rowcount:return jsonify(ok=False,error="Обращение не найдено"),404
        n=conn.execute("SELECT votes FROM city_reports WHERE id=?",(rid-len(SEED),)).fetchone()["votes"]
        return jsonify(ok=True,votes=n)
    finally: conn.close()
