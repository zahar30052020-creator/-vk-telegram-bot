"""Read-only synthetic catalogue for product demonstrations.

All records are fictional examples generated in memory. They are never inserted
into the production vacancy, candidate, employer, application, or SEO tables.
"""
from flask import Blueprint, render_template, request

demo_bp = Blueprint("demo", __name__)

CITIES = [
    "Саранск", "Москва", "Санкт-Петербург", "Нижний Новгород", "Казань",
    "Самара", "Уфа", "Пенза", "Рязань", "Тула", "Чебоксары", "Ижевск",
    "Ульяновск", "Пермь", "Екатеринбург", "Воронеж", "Краснодар", "Тверь",
    "Ярославль", "Оренбург"
]
VACANCY_TITLES = [
    "Электрик на производственный объект", "Электромонтёр по обслуживанию зданий",
    "Электрик ЖКХ", "Электромонтажник", "Техник-электрик",
    "Электрик участка", "Электрик в торговый комплекс",
    "Электромонтёр по ремонту оборудования", "Дежурный электрик",
    "Электрик по эксплуатации"
]
COMPANIES = [
    "ЭнергоПрофи", "Городские инженерные сети", "Вектор Монтаж",
    "ТехСервис Групп", "ПромЭнерго", "Комфорт Эксплуатация",
    "РегионСтройЭлектро", "Инженерный центр", "Свет и Сеть",
    "Мастерская инженерных решений"
]
SCHEDULES = ["5/2, дневной", "2/2, сменный", "Суточные смены", "Вахта 15/15", "Гибкий график"]
EMPLOYMENTS = ["Полная занятость", "Сменный график", "Вахтовый метод"]
VACANCY_TASKS = [
    "Плановое обслуживание электрохозяйства объекта и осмотр оборудования по регламенту.",
    "Работа в составе технической службы, оформление заявок и ведение журналов обслуживания.",
    "Обслуживание инженерной инфраструктуры здания, взаимодействие с подрядчиками.",
    "Монтажные и сервисные задачи на объектах компании в рамках должностных инструкций.",
    "Диагностика неисправностей оборудования и передача сложных работ ответственному специалисту."
]
VACANCY_REQUIREMENTS = [
    "Профильное образование, практический опыт от 1 года; группа по электробезопасности — по требованиям объекта.",
    "Можно с небольшим опытом при наличии профильного образования и готовности пройти вводное обучение.",
    "Опыт от 3 лет, внимательность к документации и соблюдение требований охраны труда.",
    "Опыт работы с инженерными системами; необходимые допуски проверяются работодателем при оформлении."
]

NAMES = [
    "Александр Морозов", "Дмитрий Волков", "Сергей Кузнецов", "Андрей Соколов",
    "Максим Попов", "Илья Лебедев", "Николай Козлов", "Павел Новиков",
    "Евгений Фёдоров", "Роман Орлов", "Михаил Павлов", "Артём Семёнов",
    "Владимир Егоров", "Константин Никитин", "Олег Захаров", "Виктор Борисов",
    "Денис Григорьев", "Игорь Макаров", "Алексей Андреев", "Тимур Захаров",
    "Антон Васильев", "Георгий Смирнов", "Вадим Петров", "Руслан Михайлов",
    "Кирилл Фомин", "Станислав Беляев", "Борис Тарасов", "Арсений Жуков",
    "Глеб Комаров", "Матвей Киселёв", "Фёдор Миронов", "Ярослав Данилов",
    "Виталий Гусев", "Эдуард Крылов", "Леонид Максимов", "Пётр Виноградов",
    "Григорий Ковалёв", "Семён Ильин", "Данил Белов", "Марк Голубев",
    "Василий Жданов", "Артём Савельев", "Марат Абрамов", "Рустам Ершов",
    "Денис Филиппов", "Андрей Куликов", "Илья Баранов", "Назар Осипов",
    "Михаил Дорофеев", "Павел Ларионов"
]
EXPERIENCE_TEXT = [
    "Без опыта, профильное образование, готов рассматривать стажировку.",
    "1 год: помощник электромонтёра, обслуживание помещений.",
    "2 года: эксплуатация инженерных систем коммерческих зданий.",
    "3 года: электромонтажные и сервисные работы на объектах.",
    "5 лет: обслуживание производственного оборудования.",
    "7 лет: эксплуатация объектов ЖКХ и коммерческой недвижимости.",
    "10 лет: старший электрик, организация планового обслуживания.",
    "15 лет: промышленная эксплуатация и техническое обслуживание."
]
SKILLS = [
    "Электромонтаж, чтение технической документации, обслуживание оборудования",
    "Эксплуатация зданий, плановые осмотры, ведение журналов",
    "Поиск неисправностей, работа в бригаде, соблюдение охраны труда",
    "Промышленное оборудование, техническое обслуживание, заявки",
    "Освещение, кабельные линии, монтаж по проектной документации",
    "Электрохозяйство ЖКХ, обслуживание общедомовых систем",
    "Контрольно-измерительные приборы, документация, профилактика",
    "Сервисное обслуживание, коммуникация с подрядчиками"
]

def _make_vacancies():
    result = []
    for i in range(50):
        salary_min = 45000 + (i % 10) * 5000
        salary_max = salary_min + 20000 + (i % 4) * 10000
        result.append({
            "id": f"DEMO-V-{i + 1:03d}",
            "title": VACANCY_TITLES[i % len(VACANCY_TITLES)],
            "company": COMPANIES[i % len(COMPANIES)] + " · демо",
            "city": CITIES[(i * 3) % len(CITIES)],
            "salary_min": salary_min,
            "salary_max": salary_max,
            "schedule": SCHEDULES[i % len(SCHEDULES)],
            "employment": EMPLOYMENTS[i % len(EMPLOYMENTS)],
            "experience": ["Без опыта", "От 1 года", "От 3 лет", "От 5 лет"][i % 4],
            "description": VACANCY_TASKS[i % len(VACANCY_TASKS)],
            "requirements": VACANCY_REQUIREMENTS[(i * 3) % len(VACANCY_REQUIREMENTS)],
            "updated": f"{1 + (i % 12)} ч. назад",
            "demo": True,
        })
    return result

def _make_resumes():
    result = []
    for i, name in enumerate(NAMES):
        years = [0, 1, 2, 3, 5, 7, 10, 15, 18, 20][i % 10]
        result.append({
            "id": f"DEMO-R-{i + 1:03d}",
            "name": name,
            "title": ["Электрик", "Электромонтёр", "Электромонтажник", "Техник-электрик", "Старший электрик"][i % 5],
            "city": CITIES[(i * 7 + 2) % len(CITIES)],
            "salary": 45000 + (i % 12) * 5000,
            "experience_years": years,
            "experience": EXPERIENCE_TEXT[(i + 2) % len(EXPERIENCE_TEXT)],
            "skills": SKILLS[(i * 3) % len(SKILLS)],
            "employment": EMPLOYMENTS[(i + 1) % len(EMPLOYMENTS)],
            "availability": ["Готов выйти сразу", "Готов выйти через неделю", "Рассматривает предложения"][i % 3],
            "demo": True,
        })
    return result

DEMO_VACANCIES = _make_vacancies()
DEMO_RESUMES = _make_resumes()

# Fictional demo company profiles; these are not real registered accounts.
COMPANY_SPECIALTIES = [
    "Промышленный электромонтаж и обслуживание",
    "Эксплуатация зданий и инженерных систем",
    "Монтаж инженерных сетей",
    "Сервис и ремонт оборудования",
    "Энергетическая инфраструктура"
]
DEMO_EMPLOYERS = [{
    "id": f"DEMO-E-{i + 1:03d}",
    "name": COMPANIES[i % len(COMPANIES)] + (f" {i // len(COMPANIES) + 1}" if i >= len(COMPANIES) else ""),
    "city": CITIES[(i * 3) % len(CITIES)],
    "specialty": COMPANY_SPECIALTIES[i % len(COMPANY_SPECIALTIES)],
    "vacancies": 1 + (i % 6),
    "about": "Вымышленная компания для демонстрации страницы работодателя. Контакты и реквизиты не существуют.",
    "logo": f"https://ui-avatars.com/api/?name=EP{i + 1}&background=D92D20&color=fff&size=160&bold=true",
    "cover": [
        "https://images.unsplash.com/photo-1581091226825-a6a2a5aee158?w=900&auto=format&fit=crop",
        "https://images.unsplash.com/photo-1581092160562-40aa08e78837?w=900&auto=format&fit=crop",
        "https://images.unsplash.com/photo-1581092580497-e0d23cbdf1dc?w=900&auto=format&fit=crop"
    ][i % 3],
    "demo": True
} for i in range(50)]
for i, vacancy in enumerate(DEMO_VACANCIES):
    vacancy["photo"] = [
        "https://images.unsplash.com/photo-1621905251918-48416bd8575a?w=900&auto=format&fit=crop",
        "https://images.unsplash.com/photo-1509391366360-2e959784a276?w=900&auto=format&fit=crop",
        "https://images.unsplash.com/photo-1581092160607-ee22621dd758?w=900&auto=format&fit=crop"
    ][i % 3]
for i, resume in enumerate(DEMO_RESUMES):
    resume["photo"] = f"https://i.pravatar.cc/160?img={((i * 7) % 70) + 1}"

@demo_bp.get("/demo")
def demo_catalogue():
    kind = request.args.get("kind", "vacancies")
    if kind not in {"vacancies", "resumes", "employers"}:
        kind = "vacancies"
    city = request.args.get("city", "").strip()[:80]
    query = request.args.get("q", "").strip()[:100]
    schedule = request.args.get("schedule", "").strip()[:60]
    salary_raw = request.args.get("salary_from" if kind == "vacancies" else "salary_to", "").strip()
    experience_raw = request.args.get("experience_from", "").strip()
    salary = None
    experience = None
    try:
        salary = max(0, min(int(salary_raw), 10000000)) if salary_raw else None
    except ValueError:
        salary = None
    try:
        experience = max(0, min(int(experience_raw), 60)) if experience_raw else None
    except ValueError:
        experience = None

    if kind == "employers":
        items = DEMO_EMPLOYERS
        if city:
            items = [x for x in items if city.casefold() in x["city"].casefold()]
        if query:
            items = [x for x in items if query.casefold() in (x["name"] + " " + x["specialty"]).casefold()]
    elif kind == "vacancies":
        items = DEMO_VACANCIES
        if city:
            items = [x for x in items if city.casefold() in x["city"].casefold()]
        if query:
            items = [x for x in items if query.casefold() in (x["title"] + " " + x["description"] + " " + x["requirements"] + " " + x["company"]).casefold()]
        if schedule:
            items = [x for x in items if schedule.casefold() in (x["schedule"] + " " + x["employment"]).casefold()]
        if salary is not None:
            items = [x for x in items if x["salary_max"] >= salary]
    else:
        items = DEMO_RESUMES
        if city:
            items = [x for x in items if city.casefold() in x["city"].casefold()]
        if query:
            items = [x for x in items if query.casefold() in (x["title"] + " " + x["skills"] + " " + x["experience"] + " " + x["name"]).casefold()]
        if schedule:
            items = [x for x in items if schedule.casefold() in x["employment"].casefold()]
        if salary is not None:
            items = [x for x in items if x["salary"] <= salary]
        if experience is not None:
            items = [x for x in items if x["experience_years"] >= experience]

    return render_template(
        "demo.html", kind=kind, items=items, city=city, query=query,
        schedule=schedule, salary=salary_raw, experience=experience_raw,
        total={"vacancies": len(DEMO_VACANCIES), "resumes": len(DEMO_RESUMES), "employers": len(DEMO_EMPLOYERS)}[kind],
        result_count=len(items), cities=CITIES
    )
