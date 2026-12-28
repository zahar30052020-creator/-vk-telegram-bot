from flask import Blueprint, render_template_string

security_site_bp = Blueprint("security_site", __name__)

PAGE = r"""
<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#101820">
<title>Видеонаблюдение в Саранске — проектирование, монтаж и обслуживание</title>
<meta name="description" content="Видеонаблюдение для дома и бизнеса в Саранске. Подбор камер, проектирование, монтаж, архив, удалённый доступ и обслуживание.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root{--bg:#0b1118;--panel:#111c27;--panel2:#172534;--blue:#1677ff;--ice:#66c5ff;--white:#f4f7fa;--muted:#9aabba;--line:#263747;--paper:#f4f7fa;--ink:#111c27;--soft:#e9f0f6;--max:1200px}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:82px}body{margin:0;background:var(--paper);color:var(--ink);font-family:"DM Sans",Arial,sans-serif;-webkit-font-smoothing:antialiased}a{color:inherit;text-decoration:none}button,input,select,textarea{font:inherit}.wrap{width:min(var(--max),calc(100% - 48px));margin:auto}
.topbar{background:#080e14;color:#fff;border-bottom:1px solid #ffffff12;position:sticky;top:0;z-index:30}.top{height:76px;display:flex;align-items:center;justify-content:space-between;gap:22px}.brand{display:flex;align-items:center;gap:11px;font:800 19px Manrope;letter-spacing:-.7px}.brandmark{width:37px;height:37px;border-radius:10px;background:var(--blue);display:grid;place-items:center;color:#fff;font-size:21px}.brand small{display:block;color:#9eb0c0;font:700 8px "DM Sans";letter-spacing:1.8px;margin-top:3px}.nav{display:flex;align-items:center;gap:24px;color:#c0ccd6;font-size:11px;font-weight:700}.nav a:hover{color:var(--ice)}.navcta{background:var(--blue);color:#fff!important;padding:12px 16px;border-radius:6px}
.hero{background:var(--bg);color:#fff;position:relative;overflow:hidden;padding:62px 0 70px}.hero:before{content:"";position:absolute;inset:0;background-image:linear-gradient(#8db8df0a 1px,transparent 1px),linear-gradient(90deg,#8db8df0a 1px,transparent 1px);background-size:48px 48px;mask-image:linear-gradient(90deg,transparent,#000)}.hero:after{content:"";position:absolute;width:580px;height:580px;border:1px solid #1677ff30;border-radius:50%;right:-200px;top:-270px;box-shadow:0 0 0 65px #1677ff0c,0 0 0 130px #1677ff08}.hero-grid{position:relative;z-index:1;display:grid;grid-template-columns:1fr 1.02fr;gap:48px;align-items:center}.eyebrow,.tag{font-size:10px;font-weight:800;letter-spacing:2px;text-transform:uppercase;color:var(--ice)}.eyebrow:before{content:"";display:inline-block;width:22px;height:2px;background:var(--blue);vertical-align:middle;margin-right:10px}h1,h2,h3,p{margin-top:0}h1{font:800 clamp(44px,5.5vw,70px)/1.01 Manrope;letter-spacing:-3.8px;margin:23px 0 20px;max-width:620px}h1 em{font-style:normal;color:var(--ice)}.hero-copy{font-size:15px;line-height:1.8;color:#b1bfcb;max-width:520px;margin-bottom:27px}.actions{display:flex;gap:11px;flex-wrap:wrap}.btn{display:inline-flex;align-items:center;justify-content:center;gap:13px;padding:15px 20px;border-radius:6px;background:var(--blue);color:#fff;font-weight:800;font-size:12px;border:1px solid var(--blue);cursor:pointer;transition:.2s}.btn:hover{background:#328aff;transform:translateY(-2px)}.btnline{border-color:#ffffff3d;background:transparent}.btnline:hover{border-color:var(--ice);background:transparent;color:var(--ice)}.hero-note{font-size:10px;color:#8092a2;margin-top:16px}.hero-visual{min-height:440px;position:relative;border:1px solid #314354;border-radius:10px;overflow:hidden;background:radial-gradient(circle at 50% 40%,#203f5b,#101b26 70%);padding:18px}.hero-visual:before{content:"";position:absolute;inset:0;background:linear-gradient(130deg,#ffffff06,transparent 55%),repeating-linear-gradient(0deg,transparent 0 39px,#ffffff08 40px),repeating-linear-gradient(90deg,transparent 0 39px,#ffffff08 40px)}.console{position:relative;z-index:1;height:100%;display:grid;grid-template-columns:1fr 125px;grid-template-rows:auto 1fr auto;gap:12px}.console-head{grid-column:1/-1;display:flex;justify-content:space-between;align-items:center;color:#d9e7f2;font-size:9px;letter-spacing:1.4px}.status{color:#8fe0ff}.feed{border:1px solid #7bbbe64d;border-radius:6px;overflow:hidden;position:relative;min-height:270px;background:#1a2934}.feed img{width:100%;height:100%;object-fit:cover;position:absolute;inset:0;opacity:.62;filter:grayscale(.45) contrast(1.12)}.feed:after{content:"";position:absolute;inset:0;background:linear-gradient(0deg,#07111bd9,transparent 45%)}.feed-label{position:absolute;z-index:1;left:13px;bottom:12px;font-size:9px;color:#e5f3ff;letter-spacing:1px}.feed-label b{color:#82d5ff}.cam-list{display:grid;gap:8px}.cam-tile{background:#172737;border:1px solid #34495b;border-radius:5px;padding:9px;color:#c8d8e6;font-size:9px}.cam-tile b{display:block;color:#fff;margin-bottom:6px}.cam-tile span{color:#84d5ff}.console-foot{grid-column:1/-1;display:flex;justify-content:space-between;color:#91a7b9;font-size:9px;border-top:1px solid #ffffff20;padding-top:10px}.signal{display:inline-block;width:6px;height:6px;background:#55c7ff;border-radius:50%;margin-right:6px;box-shadow:0 0 9px #55c7ff}
.strip{background:#101d29;color:#fff;border-top:1px solid #ffffff12}.strip-grid{display:grid;grid-template-columns:repeat(4,1fr);padding:22px 0;gap:18px}.strip-item{display:flex;align-items:center;gap:12px;border-right:1px solid #ffffff20}.strip-item:last-child{border:0}.strip-icon{width:35px;height:35px;border:1px solid #3b5369;border-radius:8px;display:grid;place-items:center;color:var(--ice)}.strip-item b{display:block;font:700 11px Manrope}.strip-item span{display:block;font-size:9px;color:#9eafbd;margin-top:3px}
.section{padding:88px 0}.section h2{font:800 clamp(32px,4vw,47px)/1.08 Manrope;letter-spacing:-2px;margin:12px 0 14px}.intro{font-size:14px;line-height:1.8;color:#687988;max-width:660px}.dark{background:var(--bg);color:#fff}.dark .intro{color:#a7b5c2}.dark .tag{color:var(--ice)}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:13px;margin-top:34px}.tile{background:#fff;border:1px solid #dfe7ed;border-radius:9px;padding:23px;min-height:205px;transition:.2s}.tile:hover{transform:translateY(-4px);box-shadow:0 15px 35px #0e294012;border-color:#a9c8e6}.tile-icon{width:41px;height:41px;border-radius:9px;background:#e8f3ff;color:#176fd0;display:grid;place-items:center;font-size:19px}.tile h3{font:700 16px Manrope;margin:17px 0 8px}.tile p{font-size:11px;line-height:1.75;color:#748493;margin:0}.split-cards{display:grid;grid-template-columns:1fr 1fr;gap:13px;margin-top:30px}.object-card{min-height:245px;border-radius:9px;overflow:hidden;position:relative;background:#1b2b39}.object-card img{position:absolute;width:100%;height:100%;inset:0;object-fit:cover;opacity:.62;transition:.4s}.object-card:hover img{transform:scale(1.04)}.object-card:after{content:"";position:absolute;inset:0;background:linear-gradient(90deg,#08131de8,#08131d35)}.object-copy{position:absolute;z-index:1;left:24px;bottom:23px;max-width:340px}.object-copy small{color:#8ed8ff;font-size:9px;letter-spacing:1.6px;font-weight:800}.object-copy h3{font:700 22px Manrope;margin:8px 0}.object-copy p{font-size:11px;line-height:1.65;color:#d3dfe9;margin:0}
.package-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:13px;margin-top:32px}.package{background:#fff;border:1px solid #dce5ec;border-radius:10px;overflow:hidden}.package-top{padding:20px 21px 16px;background:#eaf3fb}.package-top small{font-size:9px;color:#2479c7;font-weight:800;letter-spacing:1.3px}.package-top h3{font:800 20px Manrope;margin:8px 0 4px}.package-top p{font-size:10px;color:#64788b;margin:0}.package-body{padding:19px 21px}.package ul{list-style:none;padding:0;margin:0 0 18px;display:grid;gap:9px}.package li{font-size:11px;color:#526477;display:flex;gap:8px}.package li:before{content:"✓";color:#1478d9;font-weight:900}.package .btn{width:100%;font-size:10px;padding:12px}
.config-shell{background:#101c28;color:#fff;border:1px solid #2a4053;border-radius:12px;padding:30px;display:grid;grid-template-columns:1.1fr .9fr;gap:30px;margin-top:30px}.config-title{font:800 26px Manrope;letter-spacing:-1px;margin:9px 0}.config-desc{font-size:11px;line-height:1.7;color:#9fb0bf}.field{margin:17px 0}.field label{display:block;font-size:10px;font-weight:800;color:#d8e6f1;margin-bottom:9px}.choices{display:flex;flex-wrap:wrap;gap:7px}.choice{border:1px solid #405669;color:#b8c8d6;background:#172737;padding:9px 12px;border-radius:5px;font-size:10px;cursor:pointer}.choice.active{background:#1677ff;border-color:#1677ff;color:#fff}.field select,.field input[type=range]{width:100%}.field select{background:#172737;color:#fff;border:1px solid #405669;padding:11px;border-radius:5px;font-size:11px}.range-row{display:flex;justify-content:space-between;color:#9eb2c2;font-size:10px}.toggle-list{display:grid;gap:11px}.toggle{display:flex;align-items:center;gap:9px;font-size:11px;color:#d2dfeb}.toggle input{accent-color:#1677ff;width:15px;height:15px}.config-result{background:#172737;border:1px solid #344b60;border-radius:8px;padding:20px;align-self:stretch}.result-kicker{font-size:9px;color:#8ed8ff;letter-spacing:1.6px;font-weight:800}.result-number{font:800 48px Manrope;letter-spacing:-2px;margin:12px 0 0}.result-number span{font-size:14px;color:#9eb2c2;letter-spacing:0}.result-meta{font-size:10px;color:#9fb0bf;line-height:1.8}.result-list{border-top:1px solid #ffffff20;margin-top:15px;padding-top:13px;display:grid;gap:9px}.result-line{display:flex;justify-content:space-between;gap:12px;font-size:10px;color:#9fb0bf}.result-line b{color:#fff;text-align:right}.storage-note{font-size:9px;color:#8398aa;line-height:1.6;margin-top:15px}.result-actions{display:grid;gap:8px;margin-top:18px}.result-actions button{width:100%}
.features{display:grid;grid-template-columns:repeat(4,1fr);gap:11px;margin-top:30px}.feature{padding:18px;background:#172635;border:1px solid #2a3c4d;border-radius:8px}.feature b{display:block;font:700 12px Manrope;margin:10px 0 6px}.feature p{font-size:10px;line-height:1.65;color:#9eafbd;margin:0}.feature-icon{color:#79ceff;font-size:19px}
.compare{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:25px}.compare-card{background:#fff;border:1px solid #dce5ec;border-radius:9px;overflow:hidden}.compare-image{height:165px;position:relative;background:linear-gradient(135deg,#354452,#a7b7c5);display:grid;place-items:center;color:#fff;font:700 13px Manrope}.compare-image:before{content:"";position:absolute;inset:0;background:repeating-linear-gradient(0deg,transparent 0 27px,#ffffff20 28px),repeating-linear-gradient(90deg,transparent 0 27px,#ffffff20 28px)}.compare-image span{position:relative;background:#0b1828bb;padding:9px 13px;border-radius:4px}.compare-card p{padding:14px 16px;font-size:10px;color:#6b7b89;line-height:1.6;margin:0}.workflow{background:#e8eff5}.steps{display:grid;grid-template-columns:repeat(4,1fr);gap:11px;margin-top:30px}.step{background:#fff;border:1px solid #dce5ec;border-radius:8px;padding:20px}.step-no{font:800 28px Manrope;color:#1677ff}.step h3{font:700 14px Manrope;margin:13px 0 7px}.step p{font-size:10px;line-height:1.7;color:#738493;margin:0}
.calc{background:#e7f2fc;border:1px solid #d0e3f3;border-radius:11px;padding:30px;display:grid;grid-template-columns:.9fr 1.1fr;gap:30px;margin-top:28px}.calc h2{font:800 31px/1.1 Manrope;letter-spacing:-1.5px;margin:10px 0}.calc p{font-size:11px;line-height:1.75;color:#62788b}.calc-form{display:grid;gap:9px}.calc-form input,.calc-form select,.calc-form textarea{width:100%;padding:13px;background:#fff;border:1px solid #d0dce6;border-radius:5px;color:#172635;font-size:11px}.calc-form .btn{width:100%}.fine{font-size:9px;color:#75899a;line-height:1.5}.faq-grid{display:grid;grid-template-columns:.7fr 1.3fr;gap:50px}.faqs{display:grid;gap:8px}.faqs details{background:#fff;border:1px solid #dce5ec;border-radius:7px;padding:16px 18px}.faqs summary{font-size:11px;font-weight:800;cursor:pointer;list-style:none;display:flex;justify-content:space-between;gap:12px}.faqs summary:after{content:"+";font-size:17px;color:#1677ff}.faqs details[open] summary:after{content:"−"}.faqs p{font-size:10px;line-height:1.7;color:#6e8090;margin:11px 0 0}
.final-cta{background:#0b1118;color:#fff;padding:55px 0}.final-inner{display:flex;align-items:center;justify-content:space-between;gap:25px}.final-inner h2{font:800 clamp(27px,3vw,39px)/1.1 Manrope;letter-spacing:-1.5px;margin:0 0 8px}.final-inner p{font-size:11px;color:#9fb0bf;margin:0}.footer{background:#070c11;color:#8596a5;padding:27px 0 35px;font-size:10px}.footer-row{display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap}.footer strong{color:#fff}.disclaimer{margin-top:16px;max-width:900px;line-height:1.6;color:#627383}.mobile-cta{display:none}
@media(max-width:900px){.hero-grid{grid-template-columns:1fr 1fr;gap:24px}.hero-visual{min-height:390px}.nav{gap:13px}.features{grid-template-columns:repeat(2,1fr)}}
@media(max-width:650px){.wrap{width:calc(100% - 34px)}.top{height:66px}.brand{font-size:17px}.nav a:not(.navcta){display:none}.navcta{font-size:9px;padding:10px}.hero{padding:39px 0 43px}.hero-grid{grid-template-columns:1fr;gap:25px}h1{font-size:49px;letter-spacing:-2.7px;margin:19px 0 16px}.hero-copy{font-size:13px}.hero-visual{min-height:340px;padding:12px}.console{grid-template-columns:1fr 95px}.feed{min-height:220px}.cam-tile{padding:7px;font-size:8px}.strip-grid{grid-template-columns:1fr 1fr;gap:15px;padding:17px 0}.strip-item{border:0;gap:8px}.strip-item b{font-size:10px}.strip-item span{font-size:8px}.section{padding:63px 0}.section h2{font-size:34px}.intro{font-size:12px}.grid3{grid-template-columns:1fr 1fr;gap:8px;margin-top:24px}.tile{padding:16px;min-height:185px}.tile h3{font-size:13px}.tile p{font-size:9px}.tile-icon{width:34px;height:34px}.split-cards,.package-grid,.compare{grid-template-columns:1fr}.object-card{min-height:205px}.package{display:grid;grid-template-columns:1fr 1fr}.package-top{padding:17px}.package-top h3{font-size:17px}.package-body{padding:15px}.package li{font-size:9px}.config-shell{grid-template-columns:1fr;padding:19px;gap:20px}.config-title{font-size:22px}.features{grid-template-columns:1fr 1fr;gap:8px}.feature{padding:14px}.steps{grid-template-columns:1fr 1fr;gap:8px}.step{padding:15px}.step h3{font-size:12px}.calc{grid-template-columns:1fr;padding:21px;gap:15px}.calc h2{font-size:27px}.faq-grid{grid-template-columns:1fr;gap:24px}.final-inner{display:grid;gap:18px}.mobile-cta{display:flex;position:fixed;z-index:40;bottom:10px;left:10px;right:10px;box-shadow:0 8px 30px #0005}.footer{padding-bottom:85px}}
@media(max-width:390px){h1{font-size:43px}.grid3{grid-template-columns:1fr}.tile{min-height:unset}.features{grid-template-columns:1fr 1fr}.package{grid-template-columns:1fr}}
@media(prefers-reduced-motion:reduce){*,*:before,*:after{scroll-behavior:auto!important;transition:none!important}}
</style>
</head>
<body>
<div class="topbar"><header class="wrap top">
<a class="brand" href="/video"><span class="brandmark">◈</span><span>КОНТУР<small>ВИДЕОНАБЛЮДЕНИЕ · САРАНСК</small></span></a>
<nav class="nav"><a href="#services">Услуги</a><a href="#solutions">Решения</a><a href="#builder">Конструктор</a><a href="#faq">Вопросы</a><a class="navcta" href="#estimate">Получить расчёт ↗</a></nav>
</header></div>
<main>
<section class="hero"><div class="wrap hero-grid">
<div><div class="eyebrow">СИСТЕМЫ ВИДЕОНАБЛЮДЕНИЯ · САРАНСК</div>
<h1>Видеть больше.<br><em>Контролировать</em> важное.</h1>
<p class="hero-copy">Проектирование, продажа, установка и обслуживание видеонаблюдения для частных объектов и бизнеса. От одной камеры до комплексной системы с архивом и удалённым доступом.</p>
<div class="actions"><a class="btn" href="#builder">Собрать свою систему ↗</a><a class="btn btnline" href="#solutions">Посмотреть решения ↓</a></div>
<div class="hero-note">Подбор под задачу · Монтаж · Настройка · Сервис</div></div>
<div class="hero-visual"><div class="console">
<div class="console-head"><span>КОНТУР / ПАНЕЛЬ НАБЛЮДЕНИЯ</span><span class="status"><i class="signal"></i>ДЕМО-ИНТЕРФЕЙС</span></div>
<div class="feed"><img src="https://images.unsplash.com/photo-1557597774-9d273605dfa9?auto=format&fit=crop&w=1000&q=85" alt="Камера видеонаблюдения"><div class="feed-label"><b>CAM_01</b> · ВХОДНАЯ ЗОНА · ВИЗУАЛИЗАЦИЯ</div></div>
<div class="cam-list"><div class="cam-tile"><b>CAM_01</b><span>● Онлайн</span><br>Вход</div><div class="cam-tile"><b>CAM_02</b><span>● Онлайн</span><br>Периметр</div><div class="cam-tile"><b>CAM_03</b><span>● Онлайн</span><br>Парковка</div><div class="cam-tile"><b>АРХИВ</b><span>● Запись</span><br>Демо-статус</div></div>
<div class="console-foot"><span>СОСТОЯНИЕ: ДЕМО</span><span>ЛОКАЛЬНЫЙ / УДАЛЁННЫЙ ДОСТУП</span></div>
</div></div>
</div></section>
<div class="strip"><div class="wrap strip-grid">
<div class="strip-item"><span class="strip-icon">⌂</span><div><b>Частные объекты</b><span>Дом, квартира, дача</span></div></div>
<div class="strip-item"><span class="strip-icon">▦</span><div><b>Бизнес и производство</b><span>Магазин, офис, склад</span></div></div>
<div class="strip-item"><span class="strip-icon">◉</span><div><b>Контроль онлайн</b><span>Телефон, планшет, ПК</span></div></div>
<div class="strip-item"><span class="strip-icon">↻</span><div><b>Поддержка системы</b><span>Настройка и обслуживание</span></div></div>
</div></div>
<section class="section wrap" id="services"><div class="tag">ЧТО МЫ ПРЕДЛАГАЕМ</div><h2>Вся система —<br>от идеи до настройки.</h2><p class="intro">Не ограничиваемся установкой камер. Важно, чтобы изображение было полезным, запись сохранялась, а управлять системой было удобно.</p>
<div class="grid3">
<article class="tile"><span class="tile-icon">▣</span><h3>Продажа оборудования</h3><p>Камеры, регистраторы, накопители, сетевые компоненты и аксессуары под условия объекта.</p></article>
<article class="tile"><span class="tile-icon">⌁</span><h3>Монтаж под ключ</h3><p>Размещение камер, кабельные линии, подключение, настройка записи и проверка системы.</p></article>
<article class="tile"><span class="tile-icon">◷</span><h3>Сервис и ремонт</h3><p>Диагностика, восстановление записи, настройка доступа, замена компонентов.</p></article>
<article class="tile"><span class="tile-icon">▤</span><h3>Просмотр со смартфона</h3><p>Настройка удалённого просмотра и доступа к архиву на совместимых устройствах.</p></article>
<article class="tile"><span class="tile-icon">⌕</span><h3>Модернизация</h3><p>Добавление камер, замена устаревших устройств, расширение архива и возможностей.</p></article>
<article class="tile"><span class="tile-icon">◇</span><h3>Проектирование</h3><p>Планирование зон обзора, ночной съёмки, хранения, сети и дальнейшего расширения.</p></article>
</div></section>
<section class="section dark" id="solutions"><div class="wrap"><div class="tag">ГОТОВЫЕ СЦЕНАРИИ</div><h2>Для дома. Для бизнеса.<br>Для каждого объекта.</h2><p class="intro">Примеры типовых комплектаций — ориентир по составу системы, а не готовая смета. Количество камер и архив уточняются после оценки условий.</p>
<div class="split-cards">
<article class="object-card"><img src="https://images.unsplash.com/photo-1600596542815-ffad4c1539a9?auto=format&fit=crop&w=900&q=80" alt="Частный дом" loading="lazy"><div class="object-copy"><small>01 / ЧАСТНЫЙ СЕКТОР</small><h3>Дом под контролем</h3><p>Входы, ворота, двор, гараж и парковка. Наблюдение снаружи и внутри.</p></div></article>
<article class="object-card"><img src="https://images.unsplash.com/photo-1497366754035-f200968a6e72?auto=format&fit=crop&w=900&q=80" alt="Офис" loading="lazy"><div class="object-copy"><small>02 / КОММЕРЦИЯ</small><h3>Офис и магазин</h3><p>Входная группа, касса, зал, коридоры и служебные помещения.</p></div></article>
<article class="object-card"><img src="https://images.unsplash.com/photo-1586528116311-ad8dd3c8310d?auto=format&fit=crop&w=900&q=80" alt="Склад" loading="lazy"><div class="object-copy"><small>03 / ЛОГИСТИКА</small><h3>Склад и производство</h3><p>Зоны хранения, погрузка, разгрузка, въезды и производственные участки.</p></div></article>
<article class="object-card"><img src="https://images.unsplash.com/photo-1511818966892-d7d671e672a2?auto=format&fit=crop&w=900&q=80" alt="Территория и парковка" loading="lazy"><div class="object-copy"><small>04 / ТЕРРИТОРИИ</small><h3>Двор и парковка</h3><p>Проезды, въезды, общие зоны и прилегающая территория.</p></div></article>
</div>
<div class="tag" style="margin-top:52px">ПРИМЕРЫ КОМПЛЕКТАЦИЙ</div><div class="package-grid">
<article class="package"><div class="package-top"><small>ДЛЯ ДОМА</small><h3>«Дом 4»</h3><p>Базовый сценарий для частного дома</p></div><div class="package-body"><ul><li>4 камеры по ключевым зонам</li><li>Регистратор с запасом каналов</li><li>Архив до 30 дней — по расчёту</li><li>Просмотр со смартфона</li><li>Облако — дополнительная опция</li></ul><button class="btn" data-preset="home">Собрать этот вариант ↗</button></div></article>
<article class="package"><div class="package-top"><small>ДЛЯ МАГАЗИНА</small><h3>«Магазин 6»</h3><p>Касса, вход и торговый зал</p></div><div class="package-body"><ul><li>6 камер внутри и снаружи</li><li>Контроль кассовой зоны</li><li>Запись и удалённый просмотр</li><li>Разделение зон наблюдения</li><li>Архив под режим работы</li></ul><button class="btn" data-preset="shop">Собрать этот вариант ↗</button></div></article>
<article class="package"><div class="package-top"><small>ДЛЯ БИЗНЕСА</small><h3>«Склад 12»</h3><p>Несколько зон на одной площадке</p></div><div class="package-body"><ul><li>12 камер по зонам объекта</li><li>Регистратор и накопитель</li><li>Архив до 30 дней — по расчёту</li><li>Доступ руководителя</li><li>Возможность расширения</li></ul><button class="btn" data-preset="warehouse">Собрать этот вариант ↗</button></div></article>
</div></div></section>
<section class="section wrap" id="builder"><div class="tag">ИНТЕРАКТИВНЫЙ ПОДБОР</div><h2>Соберите систему<br>под свой объект.</h2><p class="intro">Меняйте параметры — конфигурация справа обновляется сразу. Это предварительный подбор состава, не технический проект и не расчёт цены.</p>
<div class="config-shell">
<div>
<div class="config-title">Конфигуратор видеонаблюдения</div><div class="config-desc">Укажите основные пожелания. Мы покажем сводку, которую можно скопировать и приложить к запросу.</div>
<div class="field"><label>1. Тип объекта</label><div class="choices" id="objectChoices"><button class="choice active" data-value="Дом">Дом</button><button class="choice" data-value="Квартира">Квартира</button><button class="choice" data-value="Магазин">Магазин</button><button class="choice" data-value="Склад">Склад</button><button class="choice" data-value="Офис">Офис</button><button class="choice" data-value="Территория">Территория</button></div></div>
<div class="field"><label for="camCount">2. Количество камер: <b id="camCountLabel">4</b></label><input id="camCount" type="range" min="1" max="32" value="4"><div class="range-row"><span>1 камера</span><span>32 камеры</span></div></div>
<div class="field"><label for="resolution">3. Требуемая детализация</label><select id="resolution"><option value="Базовая">Базовая — общий обзор</option><option value="Повышенная" selected>Повышенная — больше деталей</option><option value="Высокая">Высокая — приоритет детализации</option></select></div>
<div class="field"><label for="archive">4. Желаемый срок хранения</label><select id="archive"><option>7 дней</option><option>14 дней</option><option selected>30 дней</option><option>60 дней</option></select></div>
<div class="field"><label>5. Дополнительные возможности</label><div class="toggle-list">
<label class="toggle"><input type="checkbox" id="cloud" checked> Облачное резервирование (если поддерживается)</label>
<label class="toggle"><input type="checkbox" id="phone" checked> Просмотр со смартфона</label>
<label class="toggle"><input type="checkbox" id="night" checked> Ночная съёмка</label>
<label class="toggle"><input type="checkbox" id="motion"> Уведомления о движении</label>
<label class="toggle"><input type="checkbox" id="audio"> Двусторонняя аудиосвязь</label>
<label class="toggle"><input type="checkbox" id="ups"> Резервное питание</label>
</div></div>
</div>
<aside class="config-result"><div class="result-kicker">ВАША ПРЕДВАРИТЕЛЬНАЯ СИСТЕМА</div><div class="result-number"><span id="resultCams">4</span> <span>камеры</span></div><div class="result-meta" id="resultMeta">Дом · Повышенная детализация</div>
<div class="result-list">
<div class="result-line"><span>Объект</span><b id="resultObject">Дом</b></div>
<div class="result-line"><span>Архив</span><b id="resultArchive">30 дней</b></div>
<div class="result-line"><span>Хранение</span><b id="resultStorage">Уточнить расчётом</b></div>
<div class="result-line"><span>Удалённый доступ</span><b id="resultPhone">Да</b></div>
<div class="result-line"><span>Облачная копия</span><b id="resultCloud">Да</b></div>
</div><div class="storage-note">Объём диска и облачного хранилища зависит от кодека, битрейта, разрешения, частоты кадров, режима записи и числа камер. Точный расчёт делается по выбранному оборудованию.</div>
<div class="result-actions"><button class="btn" id="copyConfig">Скопировать конфигурацию ↗</button><a class="btn btnline" href="#estimate">Запросить расчёт</a></div><div class="storage-note" id="copyFeedback" aria-live="polite"></div></aside>
</div></section>
<section class="section dark"><div class="wrap"><div class="tag">ВОЗМОЖНОСТИ СИСТЕМЫ</div><h2>Больше, чем картинка<br>с камеры.</h2><p class="intro">Функции зависят от модели оборудования, программного обеспечения, подключения и настроек.</p>
<div class="features">
<div class="feature"><div class="feature-icon">◉</div><b>Онлайн-просмотр</b><p>Проверяйте объект через приложение или рабочее место.</p></div>
<div class="feature"><div class="feature-icon">◷</div><b>Архив записей</b><p>Возвращайтесь к нужным событиям за выбранный период.</p></div>
<div class="feature"><div class="feature-icon">☾</div><b>Ночное наблюдение</b><p>Подбор камер с ИК-подсветкой или цветным ночным режимом.</p></div>
<div class="feature"><div class="feature-icon">⌁</div><b>Детекция движения</b><p>События и уведомления при поддержке выбранной системы.</p></div>
<div class="feature"><div class="feature-icon">▤</div><b>Несколько пользователей</b><p>Разграничение прав доступа, если поддерживается платформой.</p></div>
<div class="feature"><div class="feature-icon">☁</div><b>Облачное хранение</b><p>Резервирование или удалённое хранение при наличии сервиса и канала связи.</p></div>
<div class="feature"><div class="feature-icon">↗</div><b>Расширение системы</b><p>Добавление камер и оборудования с проверкой совместимости.</p></div>
<div class="feature"><div class="feature-icon">⚡</div><b>Резервное питание</b><p>ИБП для выбранных компонентов с расчётом автономности.</p></div>
</div></div></section>
<section class="section wrap"><div class="tag">ПОДБОР ПО УСЛОВИЯМ</div><h2>Качество изображения —<br>это не только мегапиксели.</h2><p class="intro">Учитываем расстояние до объекта, угол обзора, освещение, встречный свет и то, какие детали нужно различать. Ниже — иллюстрация двух сценариев, не тест конкретных камер.</p>
<div class="compare"><article class="compare-card"><div class="compare-image"><span>ОБЩИЙ ОБЗОР</span></div><p>Контроль общей обстановки, перемещения людей и транспорта в зоне наблюдения.</p></article><article class="compare-card"><div class="compare-image"><span>ДЕТАЛИЗИРОВАННЫЙ КАДР</span></div><p>Более высокая детализация для конкретных участков — при правильном выборе оптики и расстояния.</p></article></div>
</section>
<section class="section workflow"><div class="wrap"><div class="tag">ПОНЯТНЫЙ ПРОЦЕСС</div><h2>От задачи до готовой системы.</h2><p class="intro">Каждый этап согласовывается. Состав и объём работ фиксируются до начала монтажа.</p><div class="steps">
<article class="step"><div class="step-no">01</div><h3>Заявка и консультация</h3><p>Уточняем объект, задачу, важные зоны и пожелания.</p></article>
<article class="step"><div class="step-no">02</div><h3>Подбор и смета</h3><p>Согласуем оборудование, схему, хранение и стоимость.</p></article>
<article class="step"><div class="step-no">03</div><h3>Монтаж и настройка</h3><p>Устанавливаем, подключаем, проверяем запись и доступ.</p></article>
<article class="step"><div class="step-no">04</div><h3>Передача и поддержка</h3><p>Показываем управление и обсуждаем обслуживание.</p></article>
</div></div></section>
<section class="section wrap" id="estimate"><div class="tag">ОБСУДИМ ВАШ ОБЪЕКТ</div><div class="calc"><div><h2>Получите расчёт под вашу задачу.</h2><p>Оставьте контакт и кратко опишите объект. После подключения реального канала заявок здесь будет работать отправка запроса менеджеру.</p><p><b>Без случайных цифр:</b> стоимость зависит от оборудования, кабельных трасс, высоты и сложности монтажа, архива и дополнительных функций.</p></div>
<form class="calc-form" id="leadForm"><select name="object" required><option value="">Тип объекта</option><option>Дом / дача</option><option>Квартира</option><option>Магазин / офис</option><option>Склад / производство</option><option>Парковка / территория</option><option>Другое</option></select><select name="task" required><option value="">Что требуется?</option><option>Новая система под ключ</option><option>Покупка оборудования</option><option>Добавить камеры</option><option>Настроить приложение</option><option>Ремонт / обслуживание</option></select><input name="name" placeholder="Ваше имя" autocomplete="name" required><input name="phone" type="tel" placeholder="Телефон для связи" autocomplete="tel" required><textarea name="details" rows="3" placeholder="Количество камер, район, пожелания (необязательно)"></textarea><button class="btn" type="submit">Подготовить запрос ↗</button><div class="fine">Демонстрационная форма. Пока отправка отключена — введённые данные не передаются и не сохраняются.</div><div class="fine" id="formMessage" aria-live="polite"></div></form>
</div></section>
<section class="section wrap" id="faq"><div class="faq-grid"><div><div class="tag">ВОПРОСЫ И ОТВЕТЫ</div><h2>Перед тем как начать.</h2><p class="intro">Коротко о том, что обычно важно при выборе системы видеонаблюдения.</p></div><div class="faqs">
<details><summary>Сколько стоит система на 4 или 12 камер?</summary><p>Универсальной цены нет: влияют модели камер, разрешение, накопитель, кабельные трассы, сложность монтажа и условия объекта. На сайте показаны примеры состава без выдуманной цены.</p></details>
<details><summary>Действительно ли архив можно хранить 30 дней?</summary><p>Это возможно при подходящем накопителе и настройках. Объём зависит от битрейта, разрешения, кодека, частоты кадров и режима записи. Срок проверяется расчётом, а не обещается автоматически.</p></details>
<details><summary>Можно ли смотреть камеры с телефона?</summary><p>Да, если выбранные устройства и сеть поддерживают удалённый доступ. При настройке нужно учитывать безопасность аккаунтов и подключения.</p></details>
<details><summary>Что лучше — облако или видеорегистратор?</summary><p>Регистратор хранит записи локально. Облако может дать удалённую копию, но требует совместимого сервиса, достаточного интернет-канала и может иметь отдельную абонентскую плату.</p></details>
<details><summary>Можно ли подключить новые камеры к старой системе?</summary><p>Часто можно, но сначала проверяется совместимость форматов, каналов регистратора, питания и сети.</p></details>
<details><summary>Будут ли уведомления при движении?</summary><p>Такая функция доступна на совместимом оборудовании. Типы событий, точность детекции и уведомления зависят от устройства и настройки.</p></details>
<details><summary>Можно ли установить систему постепенно?</summary><p>Да, если изначально предусмотреть запас каналов, пропускную способность сети, питание и место для хранения.</p></details>
<details><summary>Вы обслуживаете уже установленное оборудование?</summary><p>Можно запросить диагностику, восстановление архива, настройку удалённого доступа или модернизацию. Возможность работ зависит от модели и состояния оборудования.</p></details>
</div></div></section>
<section class="final-cta"><div class="wrap final-inner"><div><h2>Сначала задача.<br>Потом точное решение.</h2><p>Видеонаблюдение для частных и коммерческих объектов в Саранске.</p></div><a class="btn" href="#builder">Собрать конфигурацию ↗</a></div></section>
</main>
<footer class="footer"><div class="wrap"><div class="footer-row"><span><strong>КОНТУР</strong> · Видеонаблюдение · Саранск</span><span>Продажа · Проектирование · Монтаж · Сервис</span><a href="#estimate">Запросить расчёт ↑</a></div><div class="disclaimer">Демонстрационный сайт. Название, контакты, сведения о компании, ассортимент, условия работ, гарантии и сроки должны быть подтверждены владельцем до коммерческого запуска. Примеры комплектаций иллюстративные, не являются техническим проектом или обещанием характеристик. Отзывы, статистика и несуществующие выполненные объекты не публикуются.</div></div></footer>
<a class="btn mobile-cta" href="#builder">Собрать систему ↗</a>
<script>
(function(){
const $=id=>document.getElementById(id);
let objectType="Дом";
const cam=$("camCount");
function update(){
const count=Number(cam.value), resolution=$("resolution").value, archive=$("archive").value;
$("camCountLabel").textContent=count;$("resultCams").textContent=count;
$("resultMeta").textContent=objectType+" · "+resolution+" детализация";
$("resultObject").textContent=objectType;$("resultArchive").textContent=archive;
$("resultStorage").textContent="Уточнить расчётом";
$("resultPhone").textContent=$("phone").checked?"Да":"Нет";
$("resultCloud").textContent=$("cloud").checked?"Да":"Нет";
}
$("objectChoices").addEventListener("click",e=>{const b=e.target.closest("button[data-value]");if(!b)return;objectType=b.dataset.value;document.querySelectorAll(".choice").forEach(x=>x.classList.toggle("active",x===b));update()});
["camCount","resolution","archive","cloud","phone","night","motion","audio","ups"].forEach(id=>$(id).addEventListener("input",update));
document.querySelectorAll("[data-preset]").forEach(b=>b.addEventListener("click",()=>{
const p=b.dataset.preset;
objectType=p==="home"?"Дом":p==="shop"?"Магазин":"Склад";
cam.value=p==="home"?4:p==="shop"?6:12;
$("archive").value=p==="warehouse"?"30 дней":"30 дней";
document.querySelectorAll(".choice").forEach(x=>x.classList.toggle("active",x.dataset.value===objectType));
update();$("builder").scrollIntoView({behavior:"smooth"});
}));
function configText(){
return ["Предварительная конфигурация видеонаблюдения","Объект: "+objectType,"Камер: "+cam.value,"Детализация: "+$("resolution").value,"Архив: "+$("archive").value,"Облачное резервирование: "+($("cloud").checked?"да":"нет"),"Просмотр со смартфона: "+($("phone").checked?"да":"нет"),"Ночная съёмка: "+($("night").checked?"да":"нет"),"Уведомления о движении: "+($("motion").checked?"да":"нет"),"Аудиосвязь: "+($("audio").checked?"да":"нет"),"Резервное питание: "+($("ups").checked?"да":"нет"),"Стоимость и объём накопителя требуют отдельного расчёта."].join("\n");
}
$("copyConfig").addEventListener("click",async()=>{
const t=configText();try{await navigator.clipboard.writeText(t);$("copyFeedback").textContent="Конфигурация скопирована."}catch(e){$("copyFeedback").textContent=t}
});
$("leadForm").addEventListener("submit",e=>{e.preventDefault();$("formMessage").textContent="Это демонстрационная версия: форма пока не отправляет и не сохраняет данные. Перед запуском подключим реальную отправку заявок."});
update();
})();
</script>
</body></html>
"""

@security_site_bp.get("/video")
def security_video_landing():
    return render_template_string(PAGE)
