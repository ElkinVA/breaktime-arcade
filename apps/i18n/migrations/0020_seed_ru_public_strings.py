"""RU public rating, leaderboard, error and shared UI strings."""

from django.db import migrations

STRINGS = {
    "ru": {
        "catalog": {
            "leaderboard_achieved_label": "Достигнуто",
            "leaderboard_attempts_title": "Попытки",
            "leaderboard_best_label": "Лучший результат",
            "leaderboard_empty": "Рекордов пока нет.",
            "leaderboard_personal_empty": "У вас пока нет результатов.",
            "leaderboard_personal_title": "Ваши результаты",
            "leaderboard_player_label": "Игрок",
            "leaderboard_rank_label": "Место",
            "leaderboard_score_label": "Счёт",
            "leaderboard_title": "Таблица рекордов",
            "leaderboard_your_row": "Ваша строка",
            "rating_guest_cta": "Создать аккаунт",
            "rating_guest_invitation": "Оценивать игры могут зарегистрированные игроки.",
            "rating_playtime_required": (
                "Сыграйте не менее {min} секунд, чтобы оценить игру. "
                "Ваше подтверждённое игровое время: {verified} с."
            ),
            "rating_vote_error": "Не удалось сохранить оценку. Попробуйте ещё раз.",
            "rating_vote_limit_error": "Достигнут лимит оценок. Попробуйте позже.",
            "rating_vote_playtime_error": (
                "Для оценки нужно больше подтверждённого игрового времени."
            ),
            "rating_vote_saved": "Спасибо! Ваша оценка сохранена.",
            "rating_vote_submit": "Отправить оценку",
            "rating_vote_title": "Оцените игру",
        },
        "error": {
            "400.title": "Неверный запрос",
            "400.message": "Сервер не смог обработать запрос.",
            "403.title": "Доступ запрещён",
            "403.message": "У вас нет доступа к этой странице.",
            "404.title": "Страница не найдена",
            "404.message": "Запрошенная страница не существует или была перемещена.",
            "410.title": "Содержимое удалено",
            "410.message": "Это содержимое больше недоступно.",
            "500.title": "Ошибка сервера",
            "500.message": "Что-то пошло не так. Попробуйте позже.",
        },
        "ui": {
            "skip_to_content": "Перейти к содержимому",
            "no_cover": "Без обложки",
            "no_data": "Нет данных",
        },
        "nav": {
            "genres": "Жанры",
        },
        "account": {
            "rank_label": "Место",
            "achieved_label": "Достигнуто",
            "playtime_label": "Подтверждённое игровое время",
            "playtime_seconds": "{seconds} с",
            "my_games_title": "Мои игры",
            "my_games_empty": (
                "У вас пока нет игровых результатов. Сыграйте в игру, "
                "чтобы увидеть здесь лучшие результаты."
            ),
            "game_label": "Игра",
            "best_result_label": "Лучший результат",
        },
    },
}


def seed_strings(apps, schema_editor):
    Language = apps.get_model("i18n", "Language")
    TranslationEntry = apps.get_model("i18n", "TranslationEntry")
    for code, namespaces in STRINGS.items():
        try:
            language = Language.objects.get(code=code)
        except Language.DoesNotExist:
            continue
        for namespace, entries in namespaces.items():
            for key, value in entries.items():
                TranslationEntry.objects.update_or_create(
                    namespace=namespace,
                    key=key,
                    language=language,
                    defaults={
                        "value": value,
                        "status": "published",
                        "is_machine_translated": False,
                    },
                )


def unseed_strings(apps, schema_editor):
    TranslationEntry = apps.get_model("i18n", "TranslationEntry")
    Language = apps.get_model("i18n", "Language")
    for code, namespaces in STRINGS.items():
        try:
            language = Language.objects.get(code=code)
        except Language.DoesNotExist:
            continue
        for namespace, entries in namespaces.items():
            TranslationEntry.objects.filter(
                language=language, namespace=namespace, key__in=list(entries)
            ).delete()


class Migration(migrations.Migration):
    dependencies = [("i18n", "0019_seed_game_detail_play_strings")]
    operations = [migrations.RunPython(seed_strings, unseed_strings)]
