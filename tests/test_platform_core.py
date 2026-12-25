import os
import tempfile
import unittest

TEMP_DIR = tempfile.TemporaryDirectory()
os.environ["PLATFORM_DB_PATH"] = os.path.join(TEMP_DIR.name, "test-platform.db")

import platform_core


class PlatformCoreTests(unittest.TestCase):
    def setUp(self):
        path = os.environ["PLATFORM_DB_PATH"]
        if os.path.exists(path):
            os.remove(path)
        platform_core.init_platform_db()

    def test_schema_initializes_and_health_endpoint_works(self):
        app = __import__("flask").Flask(__name__)
        app.register_blueprint(platform_core.platform_bp)
        response = app.test_client().get("/platform/health")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])

    def test_only_active_vacancies_are_public(self):
        with platform_core.connect() as conn:
            conn.execute(
                "INSERT INTO vacancies (title, city, status) VALUES (?, ?, ?)",
                ("Водитель", "Саранск", "active"),
            )
            conn.execute(
                "INSERT INTO vacancies (title, city, status) VALUES (?, ?, ?)",
                ("Черновик", "Саранск", "draft"),
            )
        items = platform_core.list_active_vacancies("Саранск", 10)
        self.assertEqual([item["title"] for item in items], ["Водитель"])

    def test_profession_autocomplete_includes_only_active_vacancy_titles(self):
        with platform_core.connect() as conn:
            conn.execute(
                "INSERT INTO vacancies (title, city, status) VALUES (?, ?, ?)",
                ("Техник по обслуживанию", "Саранск", "active"),
            )
            conn.execute(
                "INSERT INTO vacancies (title, city, status) VALUES (?, ?, ?)",
                ("Техник черновик", "Саранск", "pending"),
            )
        suggestions = platform_core.search_candidate_professions("Техник", limit=20)
        self.assertIn("Техник по обслуживанию", suggestions)
        self.assertNotIn("Техник черновик", suggestions)

    def test_web_candidate_registration_saves_selected_profession_and_area(self):
        account = platform_core.create_web_account(
            "profession@example.com", "strong-password-123", "candidate",
            display_name="Мария", city="Саранск", desired_position="Врач-терапевт",
        )
        with platform_core.connect() as conn:
            row = conn.execute(
                "SELECT desired_position, profession_area FROM candidate_resume_details WHERE user_id=?",
                (account["user_id"],),
            ).fetchone()
        self.assertEqual(row["desired_position"], "Врач-терапевт")
        self.assertEqual(row["profession_area"], "Медицина, фармацевтика")

    def test_web_account_phone_is_normalized_and_unique(self):
        account = platform_core.create_web_account(
            "phone-one@example.com", "StrongPassword123", "candidate",
            display_name="Первый", phone="8 900 123-45-67"
        )
        with platform_core.connect() as conn:
            phone = conn.execute(
                "SELECT phone_e164, verified FROM web_account_phones WHERE user_id=?",
                (account["user_id"],),
            ).fetchone()
        self.assertEqual(phone["phone_e164"], "+79001234567")
        self.assertEqual(phone["verified"], 0)
        with self.assertRaisesRegex(ValueError, "уже используется"):
            platform_core.create_web_account(
                "phone-two@example.com", "StrongPassword123", "candidate",
                display_name="Второй", phone="+7 900 123-45-67"
            )
        with self.assertRaisesRegex(ValueError, "международном формате"):
            platform_core.create_web_account(
                "phone-invalid@example.com", "StrongPassword123", "candidate",
                display_name="Третий", phone="123"
            )

    def test_candidate_application_and_duplicate_protection(self):
        platform_core.save_candidate(101, "Иван", "Саранск", 60000, "Вождение", "2 года")
        with platform_core.connect() as conn:
            conn.execute(
                "INSERT INTO vacancies(title, city, status) VALUES (?, ?, 'active')",
                ("Водитель", "Саранск"),
            )
        application_id = platform_core.apply_to_vacancy(101, 1, "Готов выйти")
        self.assertEqual(application_id, 1)
        with self.assertRaises(ValueError):
            platform_core.apply_to_vacancy(101, 1, "Повтор")

    def test_vacancy_requires_verified_employer_before_publication(self):
        employer_id = platform_core.save_employer(202, "ООО Ромашка", "Анна")
        vacancy_id = platform_core.create_vacancy(202, "Кладовщик", "Саранск", "Склад")
        with self.assertRaises(ValueError):
            platform_core.moderate_vacancy(999, vacancy_id, "active")
        platform_core.verify_employer(999, employer_id)
        platform_core.moderate_vacancy(999, vacancy_id, "active")
        self.assertEqual(platform_core.list_active_vacancies("Саранск")[0]["title"], "Кладовщик")

    def test_vacancy_is_pending_until_moderated(self):
        platform_core.save_employer(303, "ООО Тест", "Ирина")
        vacancy_id = platform_core.create_vacancy(303, "Комплектовщик", "Пенза", "Работа на складе")
        self.assertEqual(platform_core.list_active_vacancies("Пенза"), [])
        self.assertEqual(platform_core.moderation_queue()[0]["id"], vacancy_id)
        self.assertEqual(platform_core.moderation_queue()[0]["employer_id"], 1)


    def test_employer_can_read_only_own_applications_and_update_status(self):
        platform_core.save_candidate(401, "Мария", "Саранск", 50000, "кассир", "1 год")
        platform_core.save_employer(402, "Магазин", "Олег")
        vacancy_id = platform_core.create_vacancy(402, "Кассир", "Саранск", "Смена")
        employer_id = platform_core.save_employer(402, "Магазин", "Олег")
        platform_core.verify_employer(900, employer_id)
        platform_core.moderate_vacancy(900, vacancy_id, "active")
        application_id = platform_core.apply_to_vacancy(401, vacancy_id, "Готова")
        items = platform_core.employer_applications(402)
        self.assertEqual(items[0]["id"], application_id)
        self.assertEqual(platform_core.candidate_applications(401)[0]["status"], "new")
        candidate_chat = platform_core.update_application_status(402, application_id, "interview")
        self.assertEqual(candidate_chat, "401")
        self.assertEqual(platform_core.candidate_applications(401)[0]["status"], "interview")
        with self.assertRaises(ValueError):
            platform_core.update_application_status(999, application_id, "hired")


    def test_candidate_can_delete_profile_and_applications(self):
        platform_core.save_candidate(501, "Пётр", "Пенза", 45000, "сборка", "без опыта")
        platform_core.save_employer(502, "Завод", "Ольга")
        vacancy_id = platform_core.create_vacancy(502, "Сборщик", "Пенза", "Цех")
        employer_id = platform_core.save_employer(502, "Завод", "Ольга")
        platform_core.verify_employer(901, employer_id)
        platform_core.moderate_vacancy(901, vacancy_id, "active")
        platform_core.apply_to_vacancy(501, vacancy_id)
        platform_core.delete_candidate_profile(501)
        self.assertEqual(platform_core.candidate_applications(501), [])
        with platform_core.connect() as conn:
            self.assertIsNone(conn.execute(
                "SELECT 1 FROM candidate_profiles cp JOIN platform_users u ON u.id=cp.user_id WHERE u.channel_user_id='501'"
            ).fetchone())


    def test_public_homepage_renders(self):
        import main
        response = main.app.test_client().get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Работа рядом".encode("utf-8"), response.data)

    def test_employer_review_is_anonymous_moderated_and_owner_can_reply(self):
        candidate = platform_core.create_web_account(
            "reviewer@example.com", "strong-password-123", "candidate",
            display_name="Анна", city="Саранск", desired_position="Администратор",
        )
        employer = platform_core.create_web_account(
            "company@example.com", "strong-password-456", "employer",
            company_name="ООО Проверенная компания", contact_name="Ирина",
        )
        with platform_core.connect() as conn:
            employer_id = conn.execute(
                "SELECT id FROM employer_profiles WHERE user_id=?", (employer["user_id"],)
            ).fetchone()["id"]
        platform_core.verify_employer("review-test-admin", employer_id)
        review_id = platform_core.create_employer_review(
            candidate["user_id"], employer_id, "work", "Администратор",
            "1–2 года", 4, "Хороший коллектив и понятные задачи.",
            "Иногда высокая нагрузка.", "В целом условия были прозрачными, а обязанности соответствовали договорённостям.",
            True,
        )
        self.assertEqual(len(platform_core.list_pending_employer_reviews()), 1)
        platform_core.moderate_employer_review("review-test-admin", review_id, "approved")
        page = platform_core.get_public_employer_page(employer_id)
        self.assertEqual(page["review_count"], 1)
        self.assertEqual(page["average_rating"], 4.0)
        self.assertNotIn("reviewer_user_id", page["reviews"][0])
        platform_core.respond_to_employer_review(
            employer["user_id"], review_id, "Спасибо за подробную обратную связь. Мы учтём замечания."
        )
        page = platform_core.get_public_employer_page(employer_id)
        self.assertIn("Спасибо", page["reviews"][0]["employer_response"])
        with self.assertRaises(ValueError):
            platform_core.create_employer_review(
                candidate["user_id"], employer_id, "work", "Администратор",
                "1–2 года", 4, "Хороший коллектив и понятные задачи.",
                "Иногда высокая нагрузка.", "В целом условия были прозрачными, а обязанности соответствовали договорённостям.",
                True,
            )

    def test_interview_review_requires_platform_application(self):
        candidate = platform_core.create_web_account(
            "interviewee@example.com", "strong-password-123", "candidate",
            display_name="Павел", city="Пенза", desired_position="Водитель",
        )
        employer = platform_core.create_web_account(
            "interviewer@example.com", "strong-password-456", "employer",
            company_name="ООО Интервью", contact_name="Олег",
        )
        with platform_core.connect() as conn:
            employer_id = conn.execute(
                "SELECT id FROM employer_profiles WHERE user_id=?", (employer["user_id"],)
            ).fetchone()["id"]
        platform_core.verify_employer("review-test-admin", employer_id)
        with self.assertRaises(ValueError):
            platform_core.create_employer_review(
                candidate["user_id"], employer_id, "interview", "Водитель", "",
                3, "Собеседование прошло спокойно.", "", "Вопросы были по существу, но обратной связи пришлось ждать.",
                False,
            )

        vacancy_id = platform_core.create_web_vacancy(
            employer["user_id"], "Водитель", "Пенза", "Работа в компании"
        )
        platform_core.moderate_vacancy("review-test-admin", vacancy_id, "active")
        platform_core.apply_web_user(candidate["user_id"], vacancy_id, "Готов к собеседованию")
        review_id = platform_core.create_employer_review(
            candidate["user_id"], employer_id, "interview", "Водитель", "",
            3, "Собеседование прошло спокойно.", "Долго отвечали после встречи.",
            "Вопросы были по существу, условия объяснили, но обратной связи пришлось ждать.",
            False,
        )
        self.assertEqual(len(platform_core.list_pending_employer_reviews()), 1)
        self.assertEqual(platform_core.list_pending_employer_reviews()[0]["id"], review_id)

    def test_public_company_page_renders_only_verified_employers(self):
        employer = platform_core.create_web_account(
            "public-company@example.com", "strong-password-456", "employer",
            company_name="ООО Публичная компания", contact_name="Олег",
        )
        with platform_core.connect() as conn:
            employer_id = conn.execute(
                "SELECT id FROM employer_profiles WHERE user_id=?", (employer["user_id"],)
            ).fetchone()["id"]
        import main
        client = main.app.test_client()
        self.assertEqual(client.get(f"/company/{employer_id}").status_code, 404)
        platform_core.verify_employer("review-test-admin", employer_id)
        response = client.get(f"/company/{employer_id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn("ООО Публичная компания".encode("utf-8"), response.data)

    def test_registration_renders_searchable_profession_picker_and_api(self):
        import main
        client = main.app.test_client()
        page = client.get("/register")
        self.assertEqual(page.status_code, 200)
        self.assertIn("data-profession-picker".encode("utf-8"), page.data)
        self.assertIn("Профессия".encode("utf-8"), page.data)
        suggestions = client.get("/api/professions?q=врач")
        self.assertEqual(suggestions.status_code, 200)
        self.assertIn("Врач-терапевт", suggestions.get_json()["professions"])

    def test_webhook_rejects_requests_without_secret(self):
        import main
        from unittest.mock import patch
        with patch.dict(os.environ, {"TELEGRAM_WEBHOOK_SECRET": "test-secret"}):
            response = main.app.test_client().post(
                "/webhook",
                json={"message": {"chat": {"id": 123}, "from": {"id": 123}, "text": "/start"}},
            )
        self.assertEqual(response.status_code, 403)


    def test_telegram_jobs_include_direct_vacancy_detail_link(self):
        import main
        from unittest.mock import patch
        with platform_core.connect() as conn:
            conn.execute(
                "INSERT INTO vacancies(title, city, status) VALUES (?, ?, 'active')",
                ("Водитель", "Саранск"),
            )
        messages = []
        with patch.dict(os.environ, {"TELEGRAM_WEBHOOK_SECRET": "test-secret"}):
            with patch.object(main, "send", side_effect=lambda chat_id, message, **kwargs: messages.append(message)):
                response = main.app.test_client().post(
                    "/webhook",
                    headers={"X-Telegram-Bot-Api-Secret-Token": "test-secret"},
                    json={"message": {"chat": {"id": 123}, "from": {"id": 123}, "text": "/jobs"}},
                )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any("https://vk-telegram-bot-r7cg.onrender.com/vacancy/1" in item for item in messages))
        self.assertTrue(any("/apply 1" in item for item in messages))


    def test_vacancy_search_is_case_insensitive_and_returns_verified_company(self):
        employer_id = platform_core.save_employer(710, "ООО Завод", "Ирина")
        platform_core.verify_employer(999, employer_id)
        platform_core.create_vacancy(710, "Сварщик", "Саранск", "Работа на производстве", 60000, 90000)
        platform_core.moderate_vacancy(999, 1, "active")
        rows = platform_core.list_active_vacancies(city="сАРАНСК", query="СВАРЩИК")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["company_name"], "ООО Завод")
        self.assertEqual(rows[0]["verification_status"], "verified")

    def test_salary_filter_does_not_show_vacancies_without_salary(self):
        with platform_core.connect() as conn:
            conn.execute("INSERT INTO vacancies(title, city, status) VALUES (?, ?, 'active')", ("Курьер", "Саранск"))
            conn.execute("INSERT INTO vacancies(title, city, salary_min, salary_max, status) VALUES (?, ?, ?, ?, 'active')", ("Водитель", "Саранск", 50000, 70000))
        rows = platform_core.list_active_vacancies(salary_from=60000)
        self.assertEqual([row["title"] for row in rows], ["Водитель"])


    def test_application_statuses_are_human_readable(self):
        import main
        self.assertEqual(main.application_status_label("new"), "Ожидает рассмотрения")
        self.assertEqual(main.application_status_label("interview"), "Приглашение на собеседование")
        self.assertEqual(main.APPLICATION_STATUS_ALIASES["собеседование"], "interview")


    def test_candidate_can_withdraw_only_their_own_open_application(self):
        platform_core.save_candidate(701, "Кандидат", "Саранск")
        employer_id = platform_core.save_employer(702, "ООО Компания", "Контакт")
        vacancy_id = platform_core.create_vacancy(702, "Оператор", "Саранск", "Смена")
        platform_core.verify_employer(999, employer_id)
        platform_core.moderate_vacancy(999, vacancy_id, "active")
        application_id = platform_core.apply_to_vacancy(701, vacancy_id)
        result = platform_core.withdraw_application(701, application_id)
        self.assertEqual(result["channel_user_id"], "702")
        self.assertEqual(platform_core.candidate_applications(701)[0]["status"], "withdrawn")
        with self.assertRaises(ValueError):
            platform_core.withdraw_application(703, application_id)
        with self.assertRaises(ValueError):
            platform_core.withdraw_application(701, application_id)



    def test_candidate_dashboard_shows_profile_completion_guidance(self):
        import main
        account = platform_core.create_web_account(
            "completion@example.com", "StrongPassword123", "candidate",
            display_name="Иван", city="Саранск"
        )
        client = main.app.test_client()
        with client.session_transaction() as session:
            session["web_user_id"] = account["user_id"]
            session["web_role"] = "candidate"
            session["csrf_token"] = "test-token"
        response = client.get("/candidate")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Заполненность анкеты".encode("utf-8"), response.data)
        self.assertIn("Занятость и график".encode("utf-8"), response.data)


    def test_telegram_main_menu_has_balanced_two_button_rows_and_site_link(self):
        import main
        rows = main.MAIN_MENU["keyboard"]
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(len(row) == 2 for row in rows))
        labels = [button["text"] for row in rows for button in row]
        self.assertIn("🌐 Сайт", labels)
        self.assertEqual(main.MENU_COMMANDS["🌐 Сайт"], "/site")
        self.assertEqual(main.MENU_COMMANDS["📨 Отклики"], "/myapplications")
        self.assertEqual(main.MENU_COMMANDS["📥 Входящие"], "/applications")
        self.assertEqual(main.MENU_COMMANDS["🤝 Подбор"], "/matches")
        self.assertEqual(main.MENU_COMMANDS["🔍 Кандидаты"], "/findcandidates")
        self.assertTrue(all(label in main.MENU_COMMANDS for label in labels))

    def test_web_candidate_account_authentication_and_private_profile(self):
        account = platform_core.create_web_account(
            "candidate@example.com", "StrongPassword123", "candidate",
            display_name="Мария", city="Саранск"
        )
        self.assertEqual(account["role"], "candidate")
        self.assertEqual(platform_core.authenticate_web_account(
            "CANDIDATE@example.com", "StrongPassword123"
        )["user_id"], account["user_id"])
        self.assertIsNone(platform_core.authenticate_web_account(
            "candidate@example.com", "wrong-password"
        ))
        dashboard = platform_core.web_candidate_dashboard(account["user_id"])
        self.assertEqual(dashboard["profile"]["visibility"], "private")
        self.assertEqual(dashboard["profile"]["display_name"], "Мария")


    def test_web_candidate_can_save_employment_preferences(self):
        account = platform_core.create_web_account(
            "preferences@example.com", "StrongPassword123", "candidate",
            display_name="Ольга", city="Саранск"
        )
        platform_core.update_web_candidate_profile(
            account["user_id"], "Ольга", "Саранск", 55000,
            "Продажи, касса", "2 года", "employers", "Частичная занятость, сменный график"
        )
        profile = platform_core.web_candidate_dashboard(account["user_id"])["profile"]
        self.assertEqual(profile["employment_type"], "Частичная занятость, сменный график")
        self.assertEqual(profile["visibility"], "employers")

    def test_web_login_locks_after_repeated_bad_passwords(self):
        platform_core.create_web_account(
            "locked@example.com", "StrongPassword123", "candidate"
        )
        for _ in range(5):
            self.assertIsNone(platform_core.authenticate_web_account(
                "locked@example.com", "wrong-password"
            ))
        self.assertIsNone(platform_core.authenticate_web_account(
            "locked@example.com", "StrongPassword123"
        ))

    def test_web_account_rejects_invalid_email_and_weak_password(self):
        with self.assertRaises(ValueError):
            platform_core.create_web_account("not-an-email", "StrongPassword123", "candidate")
        with self.assertRaises(ValueError):
            platform_core.create_web_account("ok@example.com", "short", "candidate")

    def test_web_candidate_can_apply_and_save_vacancy(self):
        account = platform_core.create_web_account(
            "worker@example.com", "StrongPassword123", "candidate",
            display_name="Иван", city="Пенза"
        )
        with platform_core.connect() as conn:
            conn.execute(
                "INSERT INTO vacancies(title, city, status) VALUES (?, ?, 'active')",
                ("Водитель", "Пенза"),
            )
        application_id = platform_core.apply_web_user(account["user_id"], 1, "Готов выйти")
        self.assertEqual(application_id, 1)
        self.assertTrue(platform_core.toggle_saved_vacancy(account["user_id"], 1))
        data = platform_core.web_candidate_dashboard(account["user_id"])
        self.assertEqual(data["applications"][0]["status"], "new")
        self.assertEqual(data["saved"][0]["title"], "Водитель")
        platform_core.withdraw_web_application(account["user_id"], application_id)
        self.assertEqual(platform_core.web_candidate_dashboard(account["user_id"])["applications"][0]["status"], "withdrawn")



    def test_verified_employer_can_invite_opted_in_web_candidate(self):
        candidate = platform_core.create_web_account(
            "invite-candidate@example.com", "StrongPassword123", "candidate",
            display_name="Елена", city="Саранск"
        )
        platform_core.update_web_candidate_profile(
            candidate["user_id"], "Елена", "Саранск", 45000,
            "Бухгалтерия", "2 года", "employers", "Полная занятость"
        )
        employer = platform_core.create_web_account(
            "invite-employer@example.com", "StrongPassword123", "employer",
            company_name="ООО Приглашение", contact_name="HR"
        )
        employer_id = platform_core.web_employer_dashboard(employer["user_id"])["employer"]["id"]
        platform_core.verify_employer(999, employer_id)
        vacancy_id = platform_core.create_web_vacancy(
            employer["user_id"], "Бухгалтер", "Саранск", "Работа в офисе"
        )
        platform_core.moderate_vacancy(999, vacancy_id, "active")
        invitation_id = platform_core.create_candidate_invitation(
            employer["user_id"], candidate["user_id"], vacancy_id, "Готовы обсудить условия."
        )
        dashboard = platform_core.web_candidate_dashboard(candidate["user_id"])
        self.assertEqual(dashboard["invitations"][0]["id"], invitation_id)
        self.assertEqual(dashboard["invitations"][0]["status"], "pending")
        platform_core.respond_to_candidate_invitation(candidate["user_id"], invitation_id, "accepted")
        self.assertEqual(platform_core.web_candidate_dashboard(candidate["user_id"])["invitations"][0]["status"], "accepted")
        self.assertEqual(platform_core.web_employer_dashboard(employer["user_id"])["applications"][0]["status"], "new")
        with self.assertRaises(ValueError):
            platform_core.respond_to_candidate_invitation(candidate["user_id"], invitation_id, "declined")

    def test_employer_cannot_invite_private_or_unverified_candidate(self):
        candidate = platform_core.create_web_account(
            "private-invite@example.com", "StrongPassword123", "candidate",
            display_name="Скрытый"
        )
        verified_employer = platform_core.create_web_account(
            "verified-invite@example.com", "StrongPassword123", "employer",
            company_name="ООО Проверено", contact_name="HR"
        )
        verified_id = platform_core.web_employer_dashboard(verified_employer["user_id"])["employer"]["id"]
        platform_core.verify_employer(999, verified_id)
        vacancy_id = platform_core.create_web_vacancy(
            verified_employer["user_id"], "Оператор", "Саранск", "Смена"
        )
        platform_core.moderate_vacancy(999, vacancy_id, "active")
        with self.assertRaises(ValueError):
            platform_core.create_candidate_invitation(
                verified_employer["user_id"], candidate["user_id"], vacancy_id
            )
        unverified_employer = platform_core.create_web_account(
            "unverified-invite@example.com", "StrongPassword123", "employer",
            company_name="ООО Не проверено", contact_name="HR"
        )
        with self.assertRaises(ValueError):
            platform_core.create_candidate_invitation(
                unverified_employer["user_id"], candidate["user_id"], vacancy_id
            )


    def test_verified_employer_portal_renders_candidate_search_and_invite_controls(self):
        import main
        candidate = platform_core.create_web_account(
            "portal-candidate@example.com", "StrongPassword123", "candidate",
            display_name="Ирина", city="Саранск"
        )
        platform_core.update_web_candidate_profile(
            candidate["user_id"], "Ирина", "Саранск", 50000,
            "Бухгалтерия", "3 года", "employers", "Полная занятость"
        )
        employer = platform_core.create_web_account(
            "portal-employer@example.com", "StrongPassword123", "employer",
            company_name="ООО Портал", contact_name="HR"
        )
        employer_id = platform_core.web_employer_dashboard(employer["user_id"])["employer"]["id"]
        platform_core.verify_employer(999, employer_id)
        vacancy_id = platform_core.create_web_vacancy(
            employer["user_id"], "Бухгалтер", "Саранск", "Работа в офисе"
        )
        platform_core.moderate_vacancy(999, vacancy_id, "active")
        client = main.app.test_client()
        with client.session_transaction() as session:
            session["web_user_id"] = employer["user_id"]
            session["web_role"] = "employer"
            session["csrf_token"] = "test-token"
        response = client.get("/employer")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Поиск соискателей".encode("utf-8"), response.data)
        self.assertIn("Пригласить".encode("utf-8"), response.data)


    def test_candidate_matching_ranks_city_and_skill_overlap(self):
        platform_core.save_candidate(781001, "Иван", "Саранск", 50000, "погрузчик, склад", "2 года склад")
        employer = platform_core.get_or_create_user("telegram", 781002, "employer")
        with platform_core.connect() as conn:
            conn.execute(
                "INSERT INTO employer_profiles(user_id, company_name, contact_name, verification_status) VALUES (?, ?, ?, 'verified')",
                (employer["id"], "Склад", "HR")
            )
            eid = conn.execute("SELECT id FROM employer_profiles WHERE user_id=?", (employer["id"],)).fetchone()["id"]
            conn.execute(
                "INSERT INTO vacancies(employer_id,title,description,city,salary_min,salary_max,status) VALUES (?,?,?,?,?,?, 'active')",
                (eid, "Кладовщик", "Работа на складе, погрузчик", "Саранск", 50000, 70000)
            )
        matches = platform_core.match_vacancies_for_candidate(781001)
        self.assertEqual(len(matches), 1)
        self.assertGreaterEqual(matches[0]["match_score"], 6)
        self.assertIn("ваш город", matches[0]["match_reasons"])

    def test_employer_matching_requires_verified_account_and_candidate_opt_in(self):
        platform_core.save_candidate(781003, "Анна", "Саранск", 40000, "касса, торговля", "продавец")
        employer = platform_core.get_or_create_user("telegram", 781004, "employer")
        with platform_core.connect() as conn:
            cur = conn.execute(
                "INSERT INTO employer_profiles(user_id, company_name, contact_name, verification_status) VALUES (?, ?, ?, 'pending') RETURNING id",
                (employer["id"], "Магазин", "HR")
            )
            eid = cur.fetchone()["id"]
            conn.execute(
                "INSERT INTO vacancies(employer_id,title,description,city,status) VALUES (?,?,?,?, 'active')",
                (eid, "Продавец", "касса и торговля", "Саранск")
            )
        with self.assertRaises(ValueError):
            platform_core.match_candidates_for_employer(781004)


    def test_verified_employer_match_returns_only_candidate_opted_in_profiles(self):
        platform_core.save_candidate(781005, "Ольга", "Саранск", 45000, "касса, торговля", "продавец")
        candidate = platform_core.get_or_create_user("telegram", 781005, "candidate")
        platform_core.set_candidate_visibility(781005, "employers")
        employer = platform_core.get_or_create_user("telegram", 781006, "employer")
        with platform_core.connect() as conn:
            eid = conn.execute(
                "INSERT INTO employer_profiles(user_id, company_name, contact_name, verification_status) VALUES (?, ?, ?, 'verified') RETURNING id",
                (employer["id"], "Магазин", "HR")
            ).fetchone()["id"]
            conn.execute(
                "INSERT INTO vacancies(employer_id,title,description,city,status) VALUES (?,?,?,?, 'active')",
                (eid, "Продавец", "касса и торговля", "Саранск")
            )
        results = platform_core.match_candidates_for_employer(781006)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["display_name"], "Ольга")
        self.assertEqual(results[0]["vacancy_title"], "Продавец")

    def test_web_employer_can_search_only_opted_in_candidate_profiles(self):
        candidate = platform_core.create_web_account(
            "visible-candidate@example.com", "StrongPassword123", "candidate",
            display_name="Мария", city="Саранск"
        )
        platform_core.update_web_candidate_profile(
            candidate["user_id"], "Мария", "Саранск", 50000,
            "Кассир, продажи", "3 года в рознице", "employers", "Полная занятость"
        )
        employer = platform_core.create_web_account(
            "search-employer@example.com", "StrongPassword123", "employer",
            company_name="ООО Поиск", contact_name="Ирина"
        )
        with self.assertRaises(ValueError):
            platform_core.search_web_visible_candidates(employer["user_id"], city="Саранск")
        employer_id = platform_core.web_employer_dashboard(employer["user_id"])["employer"]["id"]
        platform_core.verify_employer(999, employer_id)
        found = platform_core.search_web_visible_candidates(
            employer["user_id"], city="Саранск", query="кассир", employment_type="полная"
        )
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["display_name"], "Мария")
        self.assertNotIn("email", found[0])
        self.assertNotIn("user_id", found[0])



    def test_employer_can_edit_only_own_vacancy_and_resubmit_for_moderation(self):
        employer = platform_core.create_web_account(
            "edit-employer@example.com", "StrongPassword123", "employer",
            company_name="ООО Редактор", contact_name="HR"
        )
        employer_id = platform_core.web_employer_dashboard(employer["user_id"])["employer"]["id"]
        platform_core.verify_employer(999, employer_id)
        vacancy_id = platform_core.create_web_vacancy(
            employer["user_id"], "Оператор", "Саранск", "Старая версия",
            30000, 40000, "2/2", "Полная"
        )
        platform_core.moderate_vacancy(999, vacancy_id, "active")
        platform_core.update_web_vacancy_details(
            employer["user_id"], vacancy_id, "Старший оператор", "Саранск",
            "Обновлённое описание", 40000, 55000, "5/2", "Полная занятость"
        )
        edited = platform_core.get_web_vacancy_for_edit(employer["user_id"], vacancy_id)
        self.assertEqual(edited["title"], "Старший оператор")
        self.assertEqual(edited["status"], "pending")
        with self.assertRaises(ValueError):
            platform_core.get_web_vacancy_for_edit(employer["user_id"] + 999, vacancy_id)

    def test_web_employer_can_filter_applications_by_status_and_vacancy(self):
        candidate = platform_core.create_web_account(
            "filter-candidate@example.com", "StrongPassword123", "candidate",
            display_name="Кандидат"
        )
        employer = platform_core.create_web_account(
            "filter-employer@example.com", "StrongPassword123", "employer",
            company_name="Компания", contact_name="HR"
        )
        employer_id = platform_core.web_employer_dashboard(employer["user_id"])["employer"]["id"]
        platform_core.verify_employer(999, employer_id)
        first = platform_core.create_web_vacancy(employer["user_id"], "Кладовщик", "Саранск", "Склад")
        second = platform_core.create_web_vacancy(employer["user_id"], "Водитель", "Саранск", "Рейсы")
        platform_core.moderate_vacancy(999, first, "active")
        platform_core.moderate_vacancy(999, second, "active")
        first_app = platform_core.apply_web_user(candidate["user_id"], first)
        platform_core.apply_web_user(candidate["user_id"], second)
        platform_core.web_update_application_status(employer["user_id"], first_app, "interview")
        filtered = platform_core.web_employer_dashboard(employer["user_id"], "interview", first)
        self.assertEqual(len(filtered["applications"]), 1)
        self.assertEqual(filtered["applications"][0]["title"], "Кладовщик")

    def test_web_employer_requires_verification_and_admin_can_verify(self):
        account = platform_core.create_web_account(
            "company@example.com", "StrongPassword123", "employer",
            company_name="ООО Тест", contact_name="Ирина"
        )
        employer = platform_core.web_employer_dashboard(account["user_id"])["employer"]
        self.assertEqual(employer["verification_status"], "pending")
        with self.assertRaises(ValueError):
            platform_core.create_web_vacancy(
                account["user_id"], "Кладовщик", "Саранск", "Работа на складе"
            )
        self.assertIsNone(platform_core.verify_employer(999, employer["id"]))
        self.assertEqual(
            platform_core.web_employer_dashboard(account["user_id"])["employer"]["verification_status"],
            "verified"
        )
        vacancy_id = platform_core.create_web_vacancy(
            account["user_id"], "Кладовщик", "Саранск", "Работа на складе"
        )
        self.assertEqual(platform_core.moderation_queue()[0]["id"], vacancy_id)

    def test_application_messaging_is_private_to_candidate_and_employer(self):
        candidate = platform_core.create_web_account(
            "candidate-chat@example.com", "StrongPassword123", "candidate",
            display_name="Кандидат"
        )
        employer = platform_core.create_web_account(
            "employer-chat@example.com", "StrongPassword123", "employer",
            company_name="Компания", contact_name="HR"
        )
        employer_id = platform_core.web_employer_dashboard(employer["user_id"])["employer"]["id"]
        platform_core.verify_employer(999, employer_id)
        vacancy_id = platform_core.create_web_vacancy(
            employer["user_id"], "Менеджер", "Саранск", "Работа в офисе"
        )
        platform_core.moderate_vacancy(999, vacancy_id, "active")
        application_id = platform_core.apply_web_user(candidate["user_id"], vacancy_id)
        platform_core.send_application_message(candidate["user_id"], application_id, "Здравствуйте!")
        thread = platform_core.get_application_messages(employer["user_id"], application_id)
        self.assertEqual(thread["messages"][0]["body"], "Здравствуйте!")
        self.assertEqual(thread["messages"][0]["sender_label"], "Кандидат")
        platform_core.send_application_message(employer["user_id"], application_id, "Добрый день, спасибо за отклик.")
        candidate_thread = platform_core.get_application_messages(candidate["user_id"], application_id)
        self.assertEqual(len(candidate_thread["messages"]), 2)
        self.assertEqual(candidate_thread["messages"][1]["sender_label"], "Компания")
        outsider = platform_core.create_web_account(
            "outsider@example.com", "StrongPassword123", "candidate"
        )
        with self.assertRaises(ValueError):
            platform_core.get_application_messages(outsider["user_id"], application_id)
        with self.assertRaises(ValueError):
            platform_core.send_application_message(outsider["user_id"], application_id, "Чужой чат")

    def test_employer_can_pause_close_and_reopen_own_vacancy(self):
        account = platform_core.create_web_account(
            "vacancy-owner@example.com", "StrongPassword123", "employer",
            company_name="Работодатель"
        )
        employer_id = platform_core.web_employer_dashboard(account["user_id"])["employer"]["id"]
        platform_core.verify_employer(999, employer_id)
        vacancy_id = platform_core.create_web_vacancy(
            account["user_id"], "Сборщик", "Саранск", "Работа на производстве"
        )
        platform_core.moderate_vacancy(999, vacancy_id, "active")
        self.assertEqual(platform_core.web_update_vacancy_status(
            account["user_id"], vacancy_id, "pause"
        ), "paused")
        self.assertEqual(platform_core.web_update_vacancy_status(
            account["user_id"], vacancy_id, "reopen"
        ), "pending")
        platform_core.moderate_vacancy(999, vacancy_id, "active")
        self.assertEqual(platform_core.web_update_vacancy_status(
            account["user_id"], vacancy_id, "close"
        ), "closed")
        with self.assertRaises(ValueError):
            platform_core.web_update_vacancy_status(account["user_id"], vacancy_id, "pause")
        outsider = platform_core.create_web_account(
            "other-company@example.com", "StrongPassword123", "employer",
            company_name="Другая компания"
        )
        with self.assertRaises(ValueError):
            platform_core.web_update_vacancy_status(outsider["user_id"], vacancy_id, "close")

    def test_vacancy_reporting_and_freshness_confirmation(self):
        candidate = platform_core.create_web_account(
            "reporter@example.com", "StrongPassword123", "candidate"
        )
        employer = platform_core.create_web_account(
            "report-owner@example.com", "StrongPassword123", "employer",
            company_name="Работодатель", contact_name="HR"
        )
        employer_id = platform_core.web_employer_dashboard(employer["user_id"])["employer"]["id"]
        platform_core.verify_employer(999, employer_id)
        vacancy_id = platform_core.create_web_vacancy(
            employer["user_id"], "Оператор", "Саранск", "Работа в офисе"
        )
        platform_core.moderate_vacancy(999, vacancy_id, "active")
        first = platform_core.get_active_vacancy(vacancy_id)
        self.assertTrue(first["confirmed_at"])
        platform_core.confirm_vacancy_freshness(employer["user_id"], vacancy_id)
        self.assertTrue(platform_core.report_vacancy(
            candidate["user_id"], vacancy_id, "wrong_salary", "Зарплата отличается"
        ))
        with self.assertRaises(ValueError):
            platform_core.report_vacancy(candidate["user_id"], vacancy_id, "wrong_salary")
        reports = platform_core.list_vacancy_reports()
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0]["reason"], "wrong_salary")
        platform_core.resolve_vacancy_report(999, reports[0]["id"], "dismissed")
        self.assertEqual(platform_core.list_vacancy_reports(), [])
        outsider = platform_core.create_web_account(
            "report-outsider@example.com", "StrongPassword123", "employer",
            company_name="Не владелец"
        )
        with self.assertRaises(ValueError):
            platform_core.confirm_vacancy_freshness(outsider["user_id"], vacancy_id)

    def test_notifications_for_new_applications_status_and_messages(self):
        candidate = platform_core.create_web_account(
            "notice-candidate@example.com", "StrongPassword123", "candidate",
            display_name="Кандидат"
        )
        employer = platform_core.create_web_account(
            "notice-employer@example.com", "StrongPassword123", "employer",
            company_name="Компания", contact_name="HR"
        )
        employer_id = platform_core.web_employer_dashboard(employer["user_id"])["employer"]["id"]
        platform_core.verify_employer(999, employer_id)
        vacancy_id = platform_core.create_web_vacancy(
            employer["user_id"], "Продавец", "Саранск", "Работа в магазине"
        )
        platform_core.moderate_vacancy(999, vacancy_id, "active")
        application_id = platform_core.apply_web_user(candidate["user_id"], vacancy_id)
        employer_notifications = platform_core.get_user_notifications(employer["user_id"])
        self.assertEqual(employer_notifications["unread_count"], 1)
        self.assertEqual(employer_notifications["items"][0]["notification_type"], "application")
        platform_core.web_update_application_status(
            employer["user_id"], application_id, "interview"
        )
        candidate_notifications = platform_core.get_user_notifications(candidate["user_id"])
        self.assertEqual(candidate_notifications["unread_count"], 1)
        self.assertEqual(candidate_notifications["items"][0]["notification_type"], "application_status")
        platform_core.send_application_message(candidate["user_id"], application_id, "Здравствуйте!")
        employer_notifications = platform_core.get_user_notifications(employer["user_id"])
        self.assertEqual(employer_notifications["unread_count"], 2)
        self.assertEqual(employer_notifications["items"][0]["notification_type"], "message")
        marked = platform_core.get_user_notifications(employer["user_id"], mark_read=True)
        self.assertEqual(marked["unread_count"], 2)
        self.assertEqual(platform_core.get_user_notifications(employer["user_id"])["unread_count"], 0)

    def test_saved_search_matches_new_approved_vacancy_and_can_be_deleted(self):
        candidate = platform_core.create_web_account(
            "saved-search-user@example.com", "StrongPassword123", "candidate"
        )
        search_id = platform_core.save_search(
            candidate["user_id"], "водитель", "Саранск", 50000
        )
        self.assertEqual(len(platform_core.list_saved_searches(candidate["user_id"])), 1)
        self.assertEqual(
            platform_core.save_search(candidate["user_id"], "водитель", "Саранск", 50000),
            search_id
        )
        employer = platform_core.create_web_account(
            "saved-search-employer@example.com", "StrongPassword123", "employer",
            company_name="Работодатель", contact_name="HR"
        )
        employer_id = platform_core.web_employer_dashboard(employer["user_id"])["employer"]["id"]
        platform_core.verify_employer(999, employer_id)
        vacancy_id = platform_core.create_web_vacancy(
            employer["user_id"], "Водитель-экспедитор", "Саранск",
            "Доставка по городу", 50000, 70000
        )
        platform_core.moderate_vacancy(999, vacancy_id, "active")
        notifications = platform_core.get_user_notifications(candidate["user_id"])
        self.assertEqual(notifications["unread_count"], 1)
        self.assertEqual(notifications["items"][0]["notification_type"], "saved_search")
        platform_core.delete_saved_search(candidate["user_id"], search_id)
        self.assertEqual(platform_core.list_saved_searches(candidate["user_id"]), [])
        with self.assertRaises(ValueError):
            platform_core.delete_saved_search(candidate["user_id"], search_id)

    def test_shift_work_is_searchable_by_employment_type_and_schedule(self):
        with platform_core.connect() as conn:
            conn.execute(
                "INSERT INTO vacancies (title, city, description, schedule, employment_type, status) VALUES (?, ?, ?, ?, ?, ?)",
                ("Электромонтажник", "Сургут", "Работа на промышленном объекте", "Вахтовый метод 60/30", "Вахта", "active"),
            )
        found = platform_core.list_active_vacancies(query="вахта", limit=10)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["employment_type"], "Вахта")
        self.assertEqual(found[0]["schedule"], "Вахтовый метод 60/30")

    def test_military_recruitment_terms_are_blocked_from_web_vacancies(self):
        employer = platform_core.create_web_account(
            "restricted-employer@example.com", "strong-password-123", "employer",
            company_name="ООО Проверка", contact_name="Иван",
        )
        with platform_core.connect() as conn:
            employer_id = conn.execute(
                "SELECT id FROM employer_profiles WHERE user_id=?", (employer["user_id"],)
            ).fetchone()["id"]
        platform_core.verify_employer("test-admin", employer_id)
        with self.assertRaisesRegex(ValueError, "не принимаются"):
            platform_core.create_web_vacancy(
                employer["user_id"], "Оператор ПВО", "Москва",
                "Служба по контракту, набор на должность.",
            )
        self.assertTrue(platform_core.is_restricted_military_recruitment(
            "Специалист", "Вакансия связана с СВО"
        ))
        self.assertFalse(platform_core.is_restricted_military_recruitment(
            "Водитель погрузчика", "Вахта 30/30, жильё предоставляется."
        ))

    def test_candidate_resume_print_page_is_private_and_renders(self):
        account = platform_core.create_web_account(
            "resume@example.com", "strong-password-123", "candidate",
            display_name="Мария Иванова", city="Саранск",
            desired_position="Бухгалтер",
        )
        import main
        client = main.app.test_client()
        self.assertEqual(client.get("/candidate/resume").status_code, 303)
        with client.session_transaction() as sess:
            sess["web_user_id"] = account["user_id"]
            sess["web_role"] = "candidate"
        response = client.get("/candidate/resume")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Сохранить как PDF".encode("utf-8"), response.data)
        self.assertIn("Мария Иванова".encode("utf-8"), response.data)

    def test_telegram_vacancy_creation_and_admin_approval_reject_military_recruitment(self):
        platform_core.save_employer(88001, "ООО Тест", "Иван")
        with self.assertRaisesRegex(ValueError, "не принимаются"):
            platform_core.create_vacancy(
                88001, "Набор по контракту", "Москва",
                "Военная служба, СВО.",
            )
        with platform_core.connect() as conn:
            cur = conn.execute(
                "INSERT INTO vacancies (title, city, description, status) VALUES (?, ?, ?, 'pending') RETURNING id",
                ("Оператор ПВО", "Москва", "Работа в подразделении"),
            )
            vacancy_id = cur.fetchone()["id"]
        with self.assertRaisesRegex(ValueError, "не может быть опубликована"):
            platform_core.moderate_vacancy(88002, vacancy_id, "active")

    def test_limit_is_bounded(self):
        self.assertEqual(platform_core.list_active_vacancies(limit=500), [])

    def test_onboarding_flow_persists_and_can_be_cleared(self):
        platform_core.set_onboarding_flow(777, "candidate", 2, {"name": "Иван", "city": "Саранск"})
        flow = platform_core.get_onboarding_flow(777)
        self.assertEqual(flow["flow_type"], "candidate")
        self.assertEqual(flow["step"], 2)
        self.assertEqual(flow["payload"]["name"], "Иван")
        platform_core.clear_onboarding_flow(777)
        self.assertIsNone(platform_core.get_onboarding_flow(777))

    def test_onboarding_rejects_unknown_flow_type(self):
        with self.assertRaises(ValueError):
            platform_core.set_onboarding_flow(777, "unknown")


    def test_candidate_visibility_is_opt_in_and_verified_employer_only(self):
        platform_core.save_candidate(601, "Анна", "Саранск", 50000, "касса", "2 года")
        platform_core.save_employer(602, "ООО Работодатель", "Иван")
        with self.assertRaises(ValueError):
            platform_core.search_visible_candidates(602, "Саранск")
        platform_core.verify_employer(902, 1)
        self.assertEqual(platform_core.search_visible_candidates(602, "Саранск"), [])
        platform_core.set_candidate_visibility(601, "employers")
        found = platform_core.search_visible_candidates(602, "Саранск")
        self.assertEqual(found[0]["display_name"], "Анна")
        self.assertNotIn("channel_user_id", found[0])

    def test_employer_dashboard_shows_only_own_vacancies(self):
        platform_core.save_employer(610, "Компания А", "А")
        platform_core.create_vacancy(610, "Кладовщик", "Саранск", "Смена")
        platform_core.save_employer(611, "Компания Б", "Б")
        platform_core.create_vacancy(611, "Водитель", "Пенза", "Рейс")
        self.assertEqual([x["title"] for x in platform_core.employer_vacancies(610)], ["Кладовщик"])
        self.assertEqual(platform_core.employer_dashboard(610)["vacancies"]["total"], 1)



    def test_candidate_can_save_multiple_desired_professions_and_open_to_any(self):
        account = platform_core.create_web_account(
            "multi-profession@example.com", "StrongPassword123", "candidate",
            display_name="Тест", city="Саранск",
            desired_position="Водитель",
            desired_positions=["Курьер", "Механик"],
            open_to_any=True,
        )
        profile = platform_core.web_candidate_dashboard(account["user_id"])["profile"]
        self.assertEqual(profile["desired_positions"], ["Водитель", "Курьер", "Механик"])
        self.assertEqual(profile["desired_position"], "Водитель")
        self.assertEqual(profile["open_to_any"], 1)
        platform_core.update_web_candidate_profile(
            account["user_id"], "Тест", "Саранск", None, "Вождение",
            "Опыт 3 года", "private", desired_position="Курьер",
            desired_positions=["Водитель"], open_to_any=False,
        )
        updated = platform_core.web_candidate_dashboard(account["user_id"])["profile"]
        self.assertEqual(updated["desired_positions"], ["Курьер", "Водитель"])
        self.assertEqual(updated["open_to_any"], 0)

    def test_candidate_legacy_profession_is_migrated(self):
        account = platform_core.create_web_account(
            "legacy-profession@example.com", "StrongPassword123", "candidate",
            desired_position="Водитель",
        )
        profile = platform_core.web_candidate_dashboard(account["user_id"])["profile"]
        self.assertEqual(profile["desired_positions"], ["Водитель"])

    def test_candidate_must_choose_profession_or_any_job(self):
        with self.assertRaises(ValueError):
            platform_core.create_web_account(
                "empty-profession@example.com", "StrongPassword123", "candidate",
            )


if __name__ == "__main__":
    unittest.main()
