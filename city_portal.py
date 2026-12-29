import os, json, re, base64, mimetypes
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, render_template_string, current_app
import hashlib, hmac, secrets, time, urllib.parse, urllib.request
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
import psycopg2
from psycopg2.extras import DictCursor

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
<style>:root{--ink:#172a25;--muted:#697a70;--green:#183d32;--cream:#f4f1e8;--paper:#fffefa;--line:#e4e6dc;--red:#a83d35;--gold:#c49a52;--shadow:0 18px 50px #193b2b12}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:95px}body{margin:0;background:var(--cream);color:var(--ink);font-family:Manrope,Arial,sans-serif;overflow-x:hidden}img{max-width:100%}a{color:inherit;text-decoration:none}.wrap{width:min(1240px,100%);margin:0 auto;padding:0 28px}
.top{background:#132f28;color:#fff;position:sticky;top:0;z-index:500;border-bottom:1px solid #ffffff18}.nav{min-height:76px;display:flex;align-items:center;justify-content:space-between;gap:22px}.brand{display:flex;gap:13px;align-items:center;font-weight:800;font-size:15px;letter-spacing:.3px;flex-shrink:0}.logo{width:42px;height:42px;border-radius:50%;background:linear-gradient(145deg,#e1c98d,#a8793e);color:#183d32;display:grid;place-items:center;font:24px Georgia;box-shadow:inset 0 0 0 1px #fff7}.brand small{display:block;color:#b9c9bd;font-size:9px;letter-spacing:2px;margin-top:4px}.navlinks{display:flex;gap:25px;color:#d4dfd6;font-size:12px;font-weight:700}.navlinks a{white-space:nowrap}.navlinks a:hover{color:#e5c88c}.btn{display:inline-flex;align-items:center;justify-content:center;text-align:center;border:0;border-radius:999px;background:var(--red);color:#fff;padding:14px 21px;font:700 13px Manrope;cursor:pointer;transition:.2s;min-height:46px}.btn:hover{transform:translateY(-2px);filter:brightness(1.08)}
.hero{position:relative;isolation:isolate;overflow:hidden;min-height:610px;display:flex;align-items:center;padding:70px 0 48px;color:#fff;background:#142f28}.heroPhoto{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center 42%;z-index:-2}.hero:before{content:"";position:absolute;inset:0;background:linear-gradient(90deg,rgba(8,31,24,.94) 0%,rgba(8,31,24,.82) 43%,rgba(8,31,24,.3) 100%),linear-gradient(0deg,rgba(8,31,24,.3),transparent 55%);z-index:-1}.hero:after{content:"";position:absolute;inset:0;pointer-events:none;opacity:.12;background-image:radial-gradient(#e7d4a3 1px,transparent 1px);background-size:22px 22px;mask-image:linear-gradient(90deg,black,transparent 70%);z-index:-1}
.heroGrid{position:relative;display:grid;grid-template-columns:minmax(0,1.15fr) minmax(250px,.75fr);gap:44px;align-items:center;width:100%}.eyebrow{font-size:10px;letter-spacing:2.4px;text-transform:uppercase;color:#e3c88e;font-weight:800}.hero h1{font:500 clamp(44px,5.5vw,72px)/1.01 Georgia,serif;letter-spacing:-1.6px;margin:18px 0;max-width:760px}.hero p{color:#e1e9e2;line-height:1.8;max-width:590px;font-size:14px}.hero .btn{background:#e2c48a;color:#173b30;margin-top:13px}.heroCard{background:rgba(248,245,233,.94);color:var(--ink);border:1px solid #fff9;border-radius:5px;padding:27px;box-shadow:var(--shadow);backdrop-filter:blur(8px);max-width:340px;justify-self:end}.heroCard .eyebrow{color:var(--red)}.heroCard b{font:500 27px/1.15 Georgia;display:block;margin:12px 0}.heroCard p{color:#607067;font-size:12px;line-height:1.7}.heroCard .mini{border-top:1px solid #dcd9cc;padding-top:13px;font-size:11px;line-height:2;color:#426050}.stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-top:30px;max-width:590px}.stat{border-top:1px solid #ffffff60;padding:13px 10px 0 0;min-width:0}.stat strong{font:500 28px Georgia;display:block}.stat small{color:#d0ded3;font-size:10px;letter-spacing:.3px}
.cityline{background:#e9e4d7;border-bottom:1px solid #ddd7c8}.citylineInner{display:flex;align-items:center;justify-content:space-between;gap:20px;padding:15px 0}.cityline b{font:500 16px Georgia;color:#254c3d}.cityline span{font-size:10px;letter-spacing:1.4px;text-transform:uppercase;color:#758176}.motifs{color:#a63d34;letter-spacing:5px;font-size:17px}
.section{padding:52px 0}.sectionHead{display:flex;justify-content:space-between;align-items:end;gap:20px;margin-bottom:22px}.section h2{font:500 clamp(27px,3vw,36px) Georgia;margin:0 0 7px;color:#1b3c30}.sub{color:var(--muted);font-size:12px;line-height:1.6}.grid{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:18px;min-width:0}.panel,.card{min-width:0;background:var(--paper);border:1px solid var(--line);border-radius:5px;box-shadow:var(--shadow)}.panel{padding:20px}#map{height:450px;width:100%;border-radius:3px;overflow:hidden}.filters{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:15px}.chip{border:1px solid #d8ded5;background:transparent;color:#5e7165;padding:9px 13px;border-radius:999px;font:700 11px Manrope;cursor:pointer;min-height:36px}.chip.active{background:var(--green);border-color:var(--green);color:#fff}.issue{padding:17px 0;border-bottom:1px solid var(--line);min-width:0}.issue:last-child{border:0}.issueTop{display:flex;justify-content:space-between;gap:12px;min-width:0}.issue h3{margin:0 0 8px;font-size:14px;color:#203e32;overflow-wrap:anywhere}.issue p{margin:0 0 11px;color:var(--muted);font-size:12px;line-height:1.65;overflow-wrap:anywhere}.tag{display:inline-block;padding:6px 9px;border-radius:2px;background:#edf0e7;color:#41614e;font-size:9px;font-weight:800}.meta{font-size:10px;color:#78877b;display:flex;gap:12px;flex-wrap:wrap}.vote{border:1px solid #d9e0d7;background:#fff;border-radius:4px;padding:8px 11px;cursor:pointer;font:700 11px Manrope;color:#315b45;white-space:nowrap;align-self:flex-start}.rank{display:flex;align-items:center;gap:12px;padding:13px 0;border-bottom:1px solid var(--line)}.rank:last-child{border:0}.num{width:31px;height:31px;flex:0 0 31px;background:#e9e4d7;color:#8e4939;border-radius:50%;display:grid;place-items:center;font:15px Georgia}.rank b{font-size:12px;color:#284839}.rank small{display:block;color:var(--muted);margin-top:4px;font-size:10px}.formGrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.field{display:flex;flex-direction:column;gap:7px;min-width:0}.field.full{grid-column:1/-1}.field label{font-size:11px;font-weight:800;color:#3b5848}.field input,.field textarea,.field select{width:100%;min-width:0;border:1px solid #dce1d8;border-radius:4px;padding:13px;font:14px Manrope;background:#fffefa;color:var(--ink)}.field input:focus,.field textarea:focus,.field select:focus{outline:2px solid #b8c8b7;border-color:#78927c}.field textarea{min-height:110px;resize:vertical}.notice{font-size:10px;color:var(--muted);line-height:1.6}.status{font-size:9px;letter-spacing:.5px;font-weight:800;color:#35634b;background:#e8efe5;padding:6px 9px;border-radius:2px;white-space:nowrap}.footer{padding:28px 0;color:#aabbb0;background:#142f28;font-size:11px;line-height:1.7}.toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:#173d31;color:white;padding:13px 18px;border-radius:4px;display:none;z-index:999;max-width:calc(100vw - 30px)}
@media(max-width:980px){.wrap{padding-left:22px;padding-right:22px}.nav{gap:14px}.navlinks{gap:15px}.grid{grid-template-columns:minmax(0,1fr) 290px}.heroGrid{gap:25px}.hero{min-height:560px}}
@media(max-width:760px){.wrap{padding-left:18px;padding-right:18px}.nav{min-height:0;padding-top:12px;display:flex;flex-wrap:wrap;gap:9px 14px}.brand{font-size:13px;flex:1}.nav>.btn{padding:11px 15px;font-size:11px;min-height:42px}.navlinks{order:3;width:100%;display:flex;overflow-x:auto;gap:22px;padding:2px 0 12px;scrollbar-width:none}.navlinks::-webkit-scrollbar{display:none}.navlinks a{font-size:11px}.hero{min-height:620px;align-items:flex-end;padding:210px 0 34px}.heroPhoto{object-position:center 38%}.hero:before{background:linear-gradient(0deg,rgba(8,31,24,.98) 0%,rgba(8,31,24,.88) 43%,rgba(8,31,24,.08) 100%)}.hero:after{display:none}.heroGrid{display:block}.hero h1{font-size:clamp(39px,9vw,54px);max-width:600px;margin:13px 0}.hero p{font-size:13px;line-height:1.65;max-width:620px;margin:0}.heroCard{display:none}.stats{margin-top:22px;gap:10px}.stat{padding-top:10px}.stat strong{font-size:23px}.stat small{font-size:9px}.citylineInner{padding:12px 0}.section{padding:38px 0}.sectionHead{align-items:flex-start;flex-direction:column;gap:8px;margin-bottom:16px}.grid{grid-template-columns:minmax(0,1fr);gap:14px}.panel{padding:15px}#map{height:340px}.formGrid{grid-template-columns:minmax(0,1fr);gap:13px}.field.full{grid-column:auto}.field label{font-size:12px}.field input,.field textarea,.field select{font-size:16px;padding:13px}.field textarea{min-height:125px}.issue{padding:14px 0}.issueTop{gap:8px}.issue h3{font-size:14px}.issue p{font-size:12px}.meta{font-size:10px;gap:8px}}
@media(max-width:420px){.wrap{padding-left:14px;padding-right:14px}.nav{gap:8px}.brand{font-size:11px;gap:7px;letter-spacing:0}.brand small{font-size:7px;letter-spacing:1.2px}.logo{width:34px;height:34px;font-size:20px}.nav>.btn{font-size:10px;padding:9px 11px;min-height:39px}.navlinks{gap:17px}.navlinks a{font-size:10px}.hero{min-height:600px;padding-top:195px}.hero h1{font-size:39px;letter-spacing:-.8px}.hero p{font-size:12px}.stats{gap:6px}.stat strong{font-size:21px}.stat small{font-size:8px}.cityline b{font-size:14px}.cityline span{font-size:8px;letter-spacing:.8px}.motifs{font-size:13px;letter-spacing:2px}.section{padding:31px 0}.section h2{font-size:26px}.panel{padding:12px}#map{height:290px}.filters{gap:6px}.chip{font-size:10px;padding:8px 10px}.issueTop{flex-direction:column}.vote{align-self:flex-start}.status{white-space:normal}.btn{min-height:44px;padding:12px 16px;font-size:12px}.footer{padding:22px 0}}
</style></head><body>
<div class="top"><div class="wrap nav"><div class="brand"><div class="logo">М</div><div>ГОРОД НА КОНТРОЛЕ<small>САРАНСК · МОРДОВИЯ</small></div></div><div class="navlinks"><a href="#mapSection">Карта города</a><a href="#topProblems">Что волнует жителей</a><a href="#reports">Обращения</a><a href="#polls">Голос города</a></div><a class="btn" href="#send">Сообщить о проблеме</a></div></div>
<header class="hero"><img class="heroPhoto" src="https://upload.wikimedia.org/wikipedia/commons/2/23/%D0%A1%D0%BE%D0%B1%D0%BE%D1%80_%D0%A1%D0%B2%D1%8F%D1%82%D0%BE%D0%B3%D0%BE_%D0%A4%D0%B5%D0%BE%D0%B4%D0%BE%D1%80%D0%B0_%D0%A3%D1%88%D0%B0%D0%BA%D0%BE%D0%B2%D0%B0_%D0%A1%D0%B0%D1%80%D0%B0%D0%BD%D1%81%D0%BA.jpg" alt="Кафедральный собор святого Феодора Ушакова в Саранске" fetchpriority="high"><div class="wrap heroGrid"><div><div class="eyebrow">Независимая городская платформа · Саранск</div><h1>Город начинается<br>с неравнодушных.</h1><p>Замечаете проблему во дворе, на улице или в своём районе? Расскажите о ней. Собираем обращения жителей на одной карте, показываем повторяющиеся темы и помогаем увидеть, что требует внимания в первую очередь.</p><a class="btn" href="#send">Рассказать о проблеме&nbsp; →</a><div class="stats"><div class="stat"><strong id="countAll">4</strong><small>обращения в ленте</small></div><div class="stat"><strong id="countTopics">6</strong><small>городских направлений</small></div><div class="stat"><strong>24/7</strong><small>открытая площадка</small></div></div></div><div class="heroCard"><div class="eyebrow">Саранск — наш общий дом</div><b>Замечать.<br>Объединяться.<br>Менять к лучшему.</b><p>Каждое сообщение помогает составить более точную картину того, что происходит в городе.</p><div class="mini">✳ Карта обращений жителей<br>✳ Общий рейтинг проблем<br>✳ Фото и описание с места</div></div></div></header>
<div class="cityline"><div class="wrap citylineInner"><div><b>Мордовия. Саранск. Наш город.</b><br><span>Городская среда — дело каждого</span><div style="font-size:9px;color:#8a8b7e;margin-top:4px">Фото собора: Hannerdy · Wikimedia Commons · CC BY-SA 4.0</div></div><div class="motifs">✳ ◇ ✳ ◇ ✳</div></div></div>
<section class="section" id="mapSection"><div class="wrap"><div class="sectionHead"><div><h2>Проблемы на карте</h2><div class="sub">География обращений по районам Саранска</div></div><span class="status">● ДЕМО-ДАННЫЕ</span></div><div class="grid"><div class="panel"><div class="filters" id="filters"><button class="chip active" data-cat="Все">Все проблемы</button><button class="chip" data-cat="Дороги и тротуары">Дороги</button><button class="chip" data-cat="ЖКХ и отопление">ЖКХ</button><button class="chip" data-cat="Мусор и уборка">Мусор</button><button class="chip" data-cat="Освещение">Освещение</button><button class="chip" data-cat="Транспорт">Транспорт</button></div><div id="map"></div></div><div class="panel" id="topProblems"><h3 style="margin:2px 0 4px">Что беспокоит город</h3><div class="sub">По числу обращений и поддержке жителей</div><div id="ranking" style="margin-top:12px"></div><p class="notice">Рейтинг демонстрационный. В рабочей версии он будет строиться по реальным обращениям с защитой от накрутки.</p></div></div></div></section>
<section class="section" id="reports" style="padding-top:0"><div class="wrap"><div class="sectionHead"><div><h2>Последние обращения</h2><div class="sub">Сообщения жителей, сгруппированные по темам</div></div></div><div class="panel" id="list"></div></div></section>
<section class="section" id="polls"><div class="wrap"><div class="sectionHead"><div><h2>Голос города</h2><div class="sub">Выбираем, какие изменения важнее для Саранска. Один подтверждённый номер — один голос в каждом опросе.</div></div></div><div id="pollList" class="grid" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr))"><div class="panel">Загружаем опросы…</div></div><details class="panel" style="margin-top:16px"><summary style="cursor:pointer;font-weight:800;color:#315b45">Панель организатора — создать голосование</summary><div class="formGrid" style="margin-top:14px"><div class="field full"><label>Ключ администратора</label><input id="adminKey" type="password" autocomplete="off" placeholder="Ключ из настроек портала"></div><div class="field full"><label>Вопрос</label><input id="pollQuestion" maxlength="160" placeholder="Например, какой парк благоустроить первым?"></div><div class="field full"><label>Варианты ответа — каждый с новой строки</label><textarea id="pollOptions" rows="4" placeholder="Парк Победы&#10;Парк Пролетарский&#10;Сквер у ДК"></textarea></div><div class="field full"><button class="btn" type="button" id="createPollBtn">Опубликовать голосование</button></div></div><p class="notice">Ключ не отображается посетителям и не сохраняется в браузере после закрытия страницы.</p></details><p class="notice" style="margin-top:12px">Результаты отображаются после голосования. Номер телефона не публикуется.</p></div></section>
<section class="section" id="send"><div class="wrap"><div class="sectionHead"><div><h2>Сообщить о проблеме</h2><div class="sub">Опишите ситуацию, укажите место и приложите фотографию</div></div></div><div class="panel"><div id="authBox" style="background:#f1f4ec;border:1px solid #dce1d8;padding:16px;margin-bottom:18px;border-radius:4px"><h3 style="margin:0 0 7px">Подтвердите номер телефона</h3><p class="notice" style="margin:0 0 12px">Это защищает портал от автоматического спама и повторных голосов. Номер не будет виден другим посетителям.</p><label style="display:flex;gap:9px;align-items:flex-start;font-size:11px;line-height:1.5;margin:0 0 13px"><input id="phoneConsent" type="checkbox" style="width:auto;margin:2px 0"> Согласен на обработку номера для подтверждения телефона, защиты от спама и учёта голосов. Номер не публикуется.</label><div class="formGrid"><div class="field"><label>Номер телефона</label><input id="authPhone" type="tel" inputmode="tel" autocomplete="tel" placeholder="+7 900 000-00-00" maxlength="20"></div><div class="field" style="justify-content:end"><button class="btn" type="button" id="sendCodeBtn">Получить SMS-код</button></div><div class="field"><label>Код из SMS</label><input id="authCode" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="6 цифр"></div><div class="field" style="justify-content:end"><button class="btn" type="button" id="verifyCodeBtn" style="background:#315b45">Подтвердить номер</button></div></div><div id="authStatus" class="notice" style="margin-top:10px">Пока номер не подтверждён, отправка обращений и голосование недоступны.</div></div><form id="reportForm"><div class="formGrid"><div class="field"><label>Кратко: что случилось?</label><input name="title" required maxlength="100" placeholder="Например, не горят фонари"></div><div class="field"><label>Район</label><select name="district"><option>Центральный</option><option>Юго-Западный</option><option>Северо-Восточный</option><option>Химмаш</option><option>Светотехстрой</option><option>Другой район</option></select></div><div class="field full"><label>Подробности</label><textarea name="text" required maxlength="1500" placeholder="Что произошло? Как давно? Кому это мешает?"></textarea></div><div class="field"><label>Адрес или ориентир</label><input name="address" required placeholder="Улица, дом, ориентир"></div><div class="field"><label>Категория (можно оставить автоопределение)</label><select name="category"><option value="">Определить автоматически</option><option>Дороги и тротуары</option><option>ЖКХ и отопление</option><option>Мусор и уборка</option><option>Освещение</option><option>Транспорт</option><option>Дворы и благоустройство</option><option>Другое</option></select></div><div class="field"><label>Фото (необязательно)</label><input name="photo" type="file" accept="image/jpeg,image/png,image/webp"></div><div class="field full"><label>Местоположение <span style="font-weight:500;color:#718096">(необязательно)</span></label><div style="display:flex;gap:9px;flex-wrap:wrap"><button class="btn" type="button" id="locateBtn" style="background:#eaf0ff;color:#2457e6">◎ Определить автоматически</button><button class="chip" type="button" id="clearLoc">Убрать метку</button></div><div id="locStatus" class="notice" style="margin-top:5px">Можно отправить обращение только с адресом — геолокация не обязательна.</div><input type="hidden" name="lat"><input type="hidden" name="lng"></div><div class="field full"><label style="display:flex;gap:9px;align-items:flex-start;font-weight:500"><input type="checkbox" required style="width:auto;margin:2px 0"> Подтверждаю, что в сообщении нет чужих персональных данных и согласен на публикацию обращения после проверки.</label></div></div><div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap;margin-top:16px"><button class="btn" type="submit">Отправить обращение</button><span class="notice">Пока это демонстрационный прототип: не направляет жалобы в администрацию и не является официальным государственным сервисом.</span></div></form></div></div></section>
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
async function vote(id){if(!isAuthed){document.getElementById('authBox').scrollIntoView({behavior:'smooth'});toast('Сначала подтвердите номер телефона');return}try{let r=await fetch('/city/api/vote/'+id,{method:'POST',headers:{'X-City-Request':'1'}});let j=await r.json();if(j.ok){let x=data.find(a=>a.id===id);if(x)x.votes=j.votes;render()}else toast(j.error||'Не удалось поддержать')}catch(e){toast('Ошибка соединения')}}
function toast(t){let el=document.getElementById('toast');el.textContent=t;el.style.display='block';setTimeout(()=>el.style.display='none',3200)}
document.querySelectorAll('.chip[data-cat]').forEach(b=>b.onclick=()=>{document.querySelectorAll('.chip[data-cat]').forEach(x=>x.classList.remove('active'));b.classList.add('active');draw(b.dataset.cat)});
const locateBtn=document.getElementById('locateBtn'),locStatus=document.getElementById('locStatus'),latInput=document.querySelector('[name="lat"]'),lngInput=document.querySelector('[name="lng"]');
locateBtn.onclick=()=>{if(!navigator.geolocation){locStatus.textContent='Браузер не поддерживает определение местоположения. Укажите адрес вручную.';return}locateBtn.disabled=true;locateBtn.textContent='Определяем…';locStatus.textContent='Разрешите доступ к местоположению, если телефон спросит.';navigator.geolocation.getCurrentPosition(pos=>{latInput.value=pos.coords.latitude;lngInput.value=pos.coords.longitude;locStatus.textContent='✓ Местоположение добавлено. Можно отправлять обращение.';locateBtn.textContent='✓ Местоположение определено';locateBtn.disabled=false},err=>{locStatus.textContent=err.code===1?'Доступ запрещён. Ничего страшного — отправьте обращение с указанным адресом.':'Не удалось определить место. Можно отправить обращение с адресом.';locateBtn.textContent='◎ Попробовать ещё раз';locateBtn.disabled=false},{enableHighAccuracy:true,timeout:10000,maximumAge:60000})};
document.getElementById('clearLoc').onclick=()=>{latInput.value='';lngInput.value='';locStatus.textContent='Метка удалена. Адреса достаточно для отправки.';locateBtn.textContent='◎ Определить автоматически'};
document.getElementById('reportForm').onsubmit=async e=>{e.preventDefault();if(!isAuthed){document.getElementById('authBox').scrollIntoView({behavior:'smooth'});toast('Подтвердите телефон перед отправкой');return}let f=e.target,fd=new FormData(f);try{let r=await fetch('/city/api/reports',{method:'POST',headers:{'X-City-Request':'1'},body:fd});let j=await r.json();if(!r.ok)throw Error(j.error||'Ошибка отправки');f.reset();toast('Обращение добавлено в демонстрационный список');await load();document.getElementById('reports').scrollIntoView({behavior:'smooth'})}catch(err){toast(err.message)}};
load();

let isAuthed=false;
let adminKey='';
document.getElementById('adminKey').onchange=()=>{adminKey=document.getElementById('adminKey').value.trim();loadPolls()};
async function checkAuth(){
 try{
  const r=await fetch('/city/api/auth/me'); const j=await r.json(); isAuthed=!!j.authenticated;
  if(isAuthed) document.getElementById('authBox').innerHTML='<b style="color:#315b45">✓ Номер подтверждён</b><div class="notice" style="margin-top:5px">Можно отправлять обращения и участвовать в голосованиях. Номер телефона скрыт.</div>';
 }catch(e){isAuthed=false}
}
document.getElementById('sendCodeBtn').onclick=async()=>{
 const phone=document.getElementById('authPhone').value.trim(),st=document.getElementById('authStatus');if(!document.getElementById('phoneConsent').checked){st.textContent='Сначала подтвердите согласие на обработку номера.';return}st.textContent='Отправляем запрос…';
 try{const r=await fetch('/city/api/auth/send-code',{method:'POST',headers:{'Content-Type':'application/json','X-City-Request':'1'},body:JSON.stringify({phone})});const j=await r.json();if(!r.ok)throw Error(j.error||'Не удалось отправить код');st.textContent=j.message||'Код отправлен. Проверьте SMS.'}catch(e){st.textContent=e.message}
};
document.getElementById('verifyCodeBtn').onclick=async()=>{
 const phone=document.getElementById('authPhone').value.trim(),code=document.getElementById('authCode').value.trim(),st=document.getElementById('authStatus');st.textContent='Проверяем код…';
 try{const r=await fetch('/city/api/auth/verify-code',{method:'POST',headers:{'Content-Type':'application/json','X-City-Request':'1'},body:JSON.stringify({phone,code})});const j=await r.json();if(!r.ok)throw Error(j.error||'Код не подошёл');isAuthed=true;document.getElementById('authBox').innerHTML='<b style="color:#315b45">✓ Номер подтверждён</b><div class="notice" style="margin-top:5px">Можно отправлять обращения и участвовать в голосованиях. Номер телефона скрыт.</div>';toast('Телефон подтверждён');loadPolls()}catch(e){st.textContent=e.message}
};
async function loadPolls(){
 try{
  const r=await fetch('/city/api/polls');const polls=await r.json();const el=document.getElementById('pollList');
  if(!polls.length){el.innerHTML='<div class="panel">Сейчас активных голосований нет.</div>';return}
  el.innerHTML=polls.map(p=>'<div class="panel"><div class="eyebrow" style="color:#a83d35">ОПРОС ЖИТЕЛЕЙ</div><h3 style="margin:10px 0 14px;font:500 22px Georgia;color:#1b3c30">'+esc(p.question)+'</h3>'+p.options.map((o,i)=>'<button class="chip" style="display:block;width:100%;text-align:left;margin:7px 0;padding:12px" '+(p.voted?'disabled':'onclick="pollVote('+p.id+','+i+')"')+'>'+esc(o)+(p.voted?'<span style="float:right">'+(p.total?Math.round(p.counts[i]*100/p.total):0)+'% · '+p.counts[i]+'</span>':'')+'</button>').join('')+'<div class="notice" style="margin-top:10px">'+(p.voted?'Ваш голос учтён · '+p.total+' голосов':(isAuthed?'Выберите вариант — изменить голос после отправки нельзя.':'Подтвердите телефон, чтобы проголосовать.'))+'</div>'+(adminKey?'<button class="chip" style="margin-top:10px" onclick="closePoll('+p.id+')">Завершить опрос</button>':'')+'</div>').join('');
 }catch(e){document.getElementById('pollList').innerHTML='<div class="panel">Не удалось загрузить опросы.</div>'}
}
async function pollVote(id,option){
 if(!isAuthed){document.getElementById('authBox').scrollIntoView({behavior:'smooth'});toast('Подтвердите телефон, чтобы проголосовать');return}
 try{const r=await fetch('/city/api/polls/'+id+'/vote',{method:'POST',headers:{'Content-Type':'application/json','X-City-Request':'1'},body:JSON.stringify({option})});const j=await r.json();if(!r.ok)throw Error(j.error||'Голос не принят');await loadPolls();toast('Ваш голос учтён')}catch(e){toast(e.message)}
}

document.getElementById('createPollBtn').onclick=async()=>{
 adminKey=document.getElementById('adminKey').value.trim();
 const question=document.getElementById('pollQuestion').value.trim();
 const options=document.getElementById('pollOptions').value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
 try{const r=await fetch('/city/api/admin/polls',{method:'POST',headers:{'Content-Type':'application/json','X-City-Admin-Key':adminKey},body:JSON.stringify({question,options})});const j=await r.json();if(!r.ok)throw Error(j.error||'Не удалось создать опрос');document.getElementById('pollQuestion').value='';document.getElementById('pollOptions').value='';await loadPolls();toast('Голосование опубликовано')}catch(e){toast(e.message)}
};
async function closePoll(id){
 try{const r=await fetch('/city/api/admin/polls/'+id+'/close',{method:'POST',headers:{'X-City-Admin-Key':adminKey}});const j=await r.json();if(!r.ok)throw Error(j.error||'Не удалось завершить опрос');await loadPolls();toast('Опрос завершён')}catch(e){toast(e.message)}
}

checkAuth().then(()=>loadPolls());

</script></body></html>
"""

class CityPostgresConnection:
    def __init__(self,url):
        self.raw=psycopg2.connect(url,cursor_factory=DictCursor)
    def execute(self,sql,params=None):
        statement=sql.strip()
        if statement.upper().startswith("INSERT OR IGNORE"):
            statement=re.sub(r"^INSERT OR IGNORE","INSERT",statement,flags=re.I).rstrip(";")+" ON CONFLICT DO NOTHING"
        statement=statement.replace("?","%s")
        cur=self.raw.cursor(); cur.execute(statement,params or ())
        return cur
    def commit(self): self.raw.commit()
    def close(self): self.raw.close()

def _db():
    import sqlite3
    database_url=os.environ.get("DATABASE_URL","").strip()
    use_pg=bool(database_url)
    if use_pg:
        conn=CityPostgresConnection(database_url)
        conn.execute("""CREATE TABLE IF NOT EXISTS city_reports(
          id BIGSERIAL PRIMARY KEY,title TEXT,text TEXT,category TEXT,district TEXT,address TEXT,
          lat DOUBLE PRECISION,lng DOUBLE PRECISION,votes INTEGER DEFAULT 0,status TEXT DEFAULT 'Новая',
          created_at TEXT,photo TEXT,priority TEXT,user_id BIGINT)""")
        conn.execute("ALTER TABLE city_reports ADD COLUMN IF NOT EXISTS user_id BIGINT")
        id_type="BIGSERIAL"
    else:
        conn=sqlite3.connect(os.environ.get("CITY_DB_PATH","/tmp/city_portal.sqlite3"))
        conn.row_factory=sqlite3.Row
        conn.execute("""CREATE TABLE IF NOT EXISTS city_reports(
          id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,text TEXT,category TEXT,district TEXT,address TEXT,
          lat REAL,lng REAL,votes INTEGER DEFAULT 0,status TEXT DEFAULT 'Новая',created_at TEXT,photo TEXT,priority TEXT)""")
        cols={r[1] for r in conn.execute("PRAGMA table_info(city_reports)")}
        if "user_id" not in cols: conn.execute("ALTER TABLE city_reports ADD COLUMN user_id INTEGER")
        id_type="INTEGER PRIMARY KEY AUTOINCREMENT"
    conn.execute("CREATE TABLE IF NOT EXISTS city_users(id "+id_type+",phone_hash TEXT UNIQUE NOT NULL,created_at TEXT NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS city_otp(phone_hash TEXT PRIMARY KEY,code_hash TEXT NOT NULL,expires_at DOUBLE PRECISION NOT NULL,attempts INTEGER DEFAULT 0,last_sent DOUBLE PRECISION NOT NULL)" if use_pg else "CREATE TABLE IF NOT EXISTS city_otp(phone_hash TEXT PRIMARY KEY,code_hash TEXT NOT NULL,expires_at REAL NOT NULL,attempts INTEGER DEFAULT 0,last_sent REAL NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS city_sms_log(id "+id_type+",phone_hash TEXT NOT NULL,ip_hash TEXT NOT NULL,created_at DOUBLE PRECISION NOT NULL)" if use_pg else "CREATE TABLE IF NOT EXISTS city_sms_log(id "+id_type+",phone_hash TEXT NOT NULL,ip_hash TEXT NOT NULL,created_at REAL NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS city_votes(id "+id_type+",report_id BIGINT NOT NULL,user_id BIGINT NOT NULL,created_at TEXT NOT NULL,UNIQUE(report_id,user_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS city_polls(id "+id_type+",question TEXT NOT NULL,options_json TEXT NOT NULL,active INTEGER DEFAULT 1,created_at TEXT NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS city_poll_votes(id "+id_type+",poll_id BIGINT NOT NULL,user_id BIGINT NOT NULL,option_index INTEGER NOT NULL,created_at TEXT NOT NULL,UNIQUE(poll_id,user_id))")
    if conn.execute("SELECT COUNT(*) FROM city_polls").fetchone()[0] == 0:
        conn.execute("INSERT INTO city_polls(question,options_json,active,created_at) VALUES(?,?,1,?)",
          ("Что в Саранске нужно улучшить в первую очередь?",json.dumps(["Дороги и тротуары","Освещение улиц","Парки и скверы","Общественный транспорт"],ensure_ascii=False),datetime.now(timezone.utc).isoformat()))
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


def _secret():
    return str(current_app.secret_key or os.environ.get("APP_SECRET") or "city-demo-secret-change-before-production").encode()

def _phone_hash(value):
    return hmac.new(_secret(), value.encode(), hashlib.sha256).hexdigest()

def _normalize_phone(value):
    digits=re.sub(r"\D","",value or "")
    if len(digits)==10: digits="7"+digits
    if len(digits)==11 and digits.startswith("8"): digits="7"+digits[1:]
    return digits if len(digits)==11 and digits.startswith("7") else None

def _auth_uid():
    token=request.cookies.get("city_auth")
    if not token: return None
    try:
        data=URLSafeTimedSerializer(_secret(),salt="city-phone-auth").loads(token,max_age=2592000)
        return int(data.get("uid"))
    except (BadSignature,SignatureExpired,ValueError,TypeError):
        return None

def _require_auth():
    uid=_auth_uid()
    if not uid: return None,(jsonify(error="Подтвердите номер телефона по SMS"),401)
    conn=_db()
    try:
        if not conn.execute("SELECT 1 FROM city_users WHERE id=?",(uid,)).fetchone():
            return None,(jsonify(error="Сессия не найдена. Подтвердите номер ещё раз."),401)
    finally: conn.close()
    return uid,None

def _send_sms(phone,code):
    api_id=os.environ.get("SMSRU_API_ID")
    if not api_id: return False,"Отправка SMS пока не подключена: добавьте SMSRU_API_ID в настройки сервера."
    payload=urllib.parse.urlencode({"api_id":api_id,"to":phone,"msg":"Код подтверждения для портала «Город на контроле»: "+code+". Никому его не сообщайте.","json":"1"}).encode()
    try:
        req=urllib.request.Request("https://sms.ru/sms/send",data=payload,headers={"Content-Type":"application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req,timeout=12) as resp: result=json.loads(resp.read().decode("utf-8"))
        sms=result.get("sms",{}).get(phone,{})
        if result.get("status")=="OK" and sms.get("status")=="OK": return True,None
        return False,result.get("status_text") or sms.get("status_text") or "SMS-провайдер отклонил отправку."
    except Exception:
        return False,"Не удалось связаться с SMS-провайдером. Попробуйте позже."

@city_bp.get("/city")
def city_home():
    return render_template_string(PAGE)


@city_bp.post("/city/api/auth/send-code")
def city_send_code():
    if request.headers.get("X-City-Request")!="1": return jsonify(error="Некорректный запрос"),400
    phone=_normalize_phone((request.get_json(silent=True) or {}).get("phone",""))
    if not phone: return jsonify(error="Введите российский номер в формате +7 900 000-00-00"),400
    ph=_phone_hash(phone); route=request.access_route; client_ip=(route[-1] if route else request.remote_addr) or "unknown"; ip_hash=_phone_hash(client_ip); now=time.time(); conn=_db()
    try:
        old=conn.execute("SELECT last_sent FROM city_otp WHERE phone_hash=?",(ph,)).fetchone()
        if old and now-float(old["last_sent"])<60: return jsonify(error="Повторно запросить код можно через минуту."),429
        if conn.execute("SELECT COUNT(*) FROM city_sms_log WHERE phone_hash=? AND created_at>?",(ph,now-86400)).fetchone()[0]>=5:
            return jsonify(error="Для этого номера исчерпан дневной лимит SMS."),429
        if conn.execute("SELECT COUNT(*) FROM city_sms_log WHERE ip_hash=? AND created_at>?",(ip_hash,now-86400)).fetchone()[0]>=20:
            return jsonify(error="С этого подключения исчерпан дневной лимит SMS."),429
        code="%06d"%secrets.randbelow(1000000)
        ok,error=_send_sms(phone,code)
        if not ok: return jsonify(error=error),503
        code_hash=hmac.new(_secret(),(ph+":"+code).encode(),hashlib.sha256).hexdigest()
        conn.execute("INSERT INTO city_otp(phone_hash,code_hash,expires_at,attempts,last_sent) VALUES(?,?,?,?,?) ON CONFLICT(phone_hash) DO UPDATE SET code_hash=excluded.code_hash,expires_at=excluded.expires_at,attempts=0,last_sent=excluded.last_sent",(ph,code_hash,now+300,0,now))
        conn.execute("INSERT INTO city_sms_log(phone_hash,ip_hash,created_at) VALUES(?,?,?)",(ph,ip_hash,now)); conn.commit()
        return jsonify(ok=True,message="SMS отправлено. Код действует 5 минут.")
    finally: conn.close()

@city_bp.post("/city/api/auth/verify-code")
def city_verify_code():
    if request.headers.get("X-City-Request")!="1": return jsonify(error="Некорректный запрос"),400
    payload=request.get_json(silent=True) or {}; phone=_normalize_phone(payload.get("phone","")); code=re.sub(r"\D","",payload.get("code",""))
    if not phone or len(code)!=6: return jsonify(error="Проверьте номер и шестизначный код."),400
    ph=_phone_hash(phone); expected=hmac.new(_secret(),(ph+":"+code).encode(),hashlib.sha256).hexdigest(); conn=_db()
    try:
        row=conn.execute("SELECT * FROM city_otp WHERE phone_hash=?",(ph,)).fetchone()
        if not row: return jsonify(error="Сначала запросите SMS-код."),400
        if float(row["expires_at"])<time.time():
            conn.execute("DELETE FROM city_otp WHERE phone_hash=?",(ph,)); conn.commit()
            return jsonify(error="Срок действия кода истёк. Запросите новый."),400
        if int(row["attempts"])>=5: return jsonify(error="Слишком много попыток. Запросите новый код позже."),429
        if not hmac.compare_digest(row["code_hash"],expected):
            conn.execute("UPDATE city_otp SET attempts=attempts+1 WHERE phone_hash=?",(ph,)); conn.commit()
            return jsonify(error="Неверный код. Осталось попыток: "+str(4-int(row["attempts"]))),400
        conn.execute("INSERT OR IGNORE INTO city_users(phone_hash,created_at) VALUES(?,?)",(ph,datetime.now(timezone.utc).isoformat()))
        uid=conn.execute("SELECT id FROM city_users WHERE phone_hash=?",(ph,)).fetchone()["id"]
        conn.execute("DELETE FROM city_otp WHERE phone_hash=?",(ph,)); conn.commit()
        token=URLSafeTimedSerializer(_secret(),salt="city-phone-auth").dumps({"uid":int(uid)})
        response=jsonify(ok=True,message="Номер подтверждён.")
        response.set_cookie("city_auth",token,max_age=2592000,httponly=True,secure=True,samesite="Lax",path="/city")
        return response
    finally: conn.close()

@city_bp.get("/city/api/auth/me")
def city_auth_me():
    uid=_auth_uid()
    if not uid: return jsonify(authenticated=False)
    conn=_db()
    try: ok=bool(conn.execute("SELECT 1 FROM city_users WHERE id=?",(uid,)).fetchone())
    finally: conn.close()
    return jsonify(authenticated=ok)


def _is_city_admin():
    supplied=request.headers.get("X-City-Admin-Key","")
    expected=os.environ.get("CITY_ADMIN_KEY","")
    return bool(expected and supplied and hmac.compare_digest(supplied,expected))

@city_bp.post("/city/api/admin/polls")
def city_admin_create_poll():
    if not _is_city_admin(): return jsonify(error="Неверный ключ администратора."),403
    payload=request.get_json(silent=True) or {}; question=(payload.get("question") or "").strip()
    options=payload.get("options")
    if len(question)<8 or len(question)>160: return jsonify(error="Вопрос должен содержать от 8 до 160 символов."),400
    if not isinstance(options,list): return jsonify(error="Добавьте варианты ответа."),400
    options=[str(x).strip() for x in options if str(x).strip()]
    if len(options)<2 or len(options)>8 or any(len(x)>70 for x in options) or len(set(x.casefold() for x in options))!=len(options):
        return jsonify(error="Нужно от 2 до 8 разных вариантов, каждый не длиннее 70 символов."),400
    conn=_db()
    try:
        conn.execute("INSERT INTO city_polls(question,options_json,active,created_at) VALUES(?,?,1,?)",(question,json.dumps(options,ensure_ascii=False),datetime.now(timezone.utc).isoformat()))
        conn.commit()
        return jsonify(ok=True)
    finally: conn.close()

@city_bp.post("/city/api/admin/polls/<int:poll_id>/close")
def city_admin_close_poll(poll_id):
    if not _is_city_admin(): return jsonify(error="Неверный ключ администратора."),403
    conn=_db()
    try:
        cur=conn.execute("UPDATE city_polls SET active=0 WHERE id=? AND active=1",(poll_id,))
        conn.commit()
        if not cur.rowcount: return jsonify(error="Активный опрос не найден."),404
        return jsonify(ok=True)
    finally: conn.close()

@city_bp.get("/city/api/polls")
def city_polls():
    uid=_auth_uid(); conn=_db()
    try:
        out=[]
        for p in conn.execute("SELECT * FROM city_polls WHERE active=1 ORDER BY id DESC"):
            opts=json.loads(p["options_json"]); counts=[0]*len(opts)
            for row in conn.execute("SELECT option_index,COUNT(*) n FROM city_poll_votes WHERE poll_id=? GROUP BY option_index",(p["id"],)):
                if 0<=row["option_index"]<len(counts): counts[row["option_index"]]=row["n"]
            voted=bool(uid and conn.execute("SELECT 1 FROM city_poll_votes WHERE poll_id=? AND user_id=?",(p["id"],uid)).fetchone())
            out.append({"id":p["id"],"question":p["question"],"options":opts,"counts":counts,"total":sum(counts),"voted":voted})
        return jsonify(out)
    finally: conn.close()

@city_bp.post("/city/api/polls/<int:poll_id>/vote")
def city_poll_vote(poll_id):
    if request.headers.get("X-City-Request")!="1": return jsonify(error="Некорректный запрос"),400
    uid,error=_require_auth()
    if error: return error
    option=(request.get_json(silent=True) or {}).get("option")
    if not isinstance(option,int): return jsonify(error="Выберите вариант ответа."),400
    conn=_db()
    try:
        p=conn.execute("SELECT * FROM city_polls WHERE id=? AND active=1",(poll_id,)).fetchone()
        if not p: return jsonify(error="Опрос не найден или уже закрыт."),404
        if option<0 or option>=len(json.loads(p["options_json"])): return jsonify(error="Такого варианта ответа нет."),400
        try: conn.execute("INSERT INTO city_poll_votes(poll_id,user_id,option_index,created_at) VALUES(?,?,?,?)",(poll_id,uid,option,datetime.now(timezone.utc).isoformat())); conn.commit()
        except Exception: return jsonify(error="Вы уже голосовали в этом опросе."),409
        return jsonify(ok=True)
    finally: conn.close()

@city_bp.get("/city/api/reports")
def city_reports():
    rows=_all(); conn=_db()
    try:
        for row in rows:
            extra=conn.execute("SELECT COUNT(*) n FROM city_votes WHERE report_id=?",(row["id"],)).fetchone()["n"]
            row["votes"]=int(row.get("votes",0))+int(extra)
    finally: conn.close()
    return jsonify(rows)

@city_bp.post("/city/api/reports")
def city_add_report():
    title=(request.form.get("title") or "").strip()
    body=(request.form.get("text") or "").strip()
    address=(request.form.get("address") or "").strip()
    if request.headers.get("X-City-Request")!="1": return jsonify(error="Некорректный запрос"),400
    uid,error=_require_auth()
    if error: return error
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
        since=(datetime.now(timezone.utc)-__import__("datetime").timedelta(days=1)).isoformat()
        recent=conn.execute("SELECT COUNT(*) FROM city_reports WHERE user_id=? AND created_at>=?",(uid,since)).fetchone()[0]
        if recent>=2: return jsonify(error="Лимит: не более двух новых обращений за 24 часа."),429
        insert_sql="INSERT INTO city_reports(title,text,category,district,address,lat,lng,created_at,photo,priority,user_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)"
        if os.environ.get("DATABASE_URL","").strip():
            cur=conn.execute(insert_sql+" RETURNING id",(title,body,cat,request.form.get("district",""),address,lat,lng,datetime.now(timezone.utc).isoformat(),photo,priority,uid))
            rid=cur.fetchone()[0]
        else:
            cur=conn.execute(insert_sql,(title,body,cat,request.form.get("district",""),address,lat,lng,datetime.now(timezone.utc).isoformat(),photo,priority,uid))
            rid=cur.lastrowid
        conn.commit()
    finally: conn.close()
    return jsonify(ok=True,id=rid,category=cat,priority=priority),201

@city_bp.post("/city/api/vote/<int:rid>")
def city_vote(rid):
    if request.headers.get("X-City-Request")!="1": return jsonify(error="Некорректный запрос"),400
    uid,error=_require_auth()
    if error: return error
    conn=_db()
    try:
        if rid<=0 or (rid>len(SEED) and not conn.execute("SELECT 1 FROM city_reports WHERE id=?",(rid-len(SEED),)).fetchone()):
            return jsonify(ok=False,error="Обращение не найдено"),404
        try:
            conn.execute("INSERT INTO city_votes(report_id,user_id,created_at) VALUES(?,?,?)",(rid,uid,datetime.now(timezone.utc).isoformat()))
        except Exception:
            return jsonify(ok=False,error="Вы уже поддержали это обращение."),409
        conn.commit()
        base=SEED[rid-1]["votes"] if rid<=len(SEED) else int(conn.execute("SELECT votes FROM city_reports WHERE id=?",(rid-len(SEED),)).fetchone()["votes"] or 0)
        n=base+conn.execute("SELECT COUNT(*) FROM city_votes WHERE report_id=?",(rid,)).fetchone()[0]
        return jsonify(ok=True,votes=n)
    finally: conn.close()
