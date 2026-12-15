from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('crm', '0013_game_host_reservation_audit'),
    ]

    operations = [
        migrations.AlterField(
            model_name='adminauditlog',
            name='action',
            field=models.CharField(choices=[('game.host_reservation_changed', 'Изменение резерва имени игрового хоста'), ('game.schedule_expired', 'Истечение срока публикации по расписанию'), ('game.schedule_published', 'Выпуск публикации по расписанию'), ('game.schedule_retried', 'Повтор публикации по расписанию'), ('game.schedule_failed', 'Ошибка публикации по расписанию'), ('game.schedule_cancelled', 'Отмена публикации по расписанию'), ('game.schedule_started', 'Запуск публикации по расписанию'), ('game.schedule_created', 'Создание публикации по расписанию'), ('staff.role_changed', 'Смена роли сотрудника'), ('staff.activated', 'Активация сотрудника'), ('staff.deactivated', 'Деактивация сотрудника'), ('game.published', 'Публикация версии'), ('game.rolled_back', 'Откат версии'), ('game.manual_reviewed', 'Ручная проверка первой версии'), ('game.epoch_decision', 'Решение об эпохе рекордов'), ('game.candidate_conflict_decided', 'Решение по конфликту кандидата'), ('game.candidate_cancelled', 'Отмена кандидата'), ('game.candidate_published', 'Публикация кандидата'), ('game.candidate_state', 'Смена состояния кандидата'), ('game.candidate_cleaned', 'Очистка кандидата'), ('rating.hidden', 'Скрытие оценки'), ('rating.restored', 'Восстановление оценки'), ('complaint.assigned', 'Назначение жалобы'), ('complaint.resolved', 'Решение по жалобе'), ('complaint.rejected', 'Отклонение жалобы'), ('content.translation_published', 'Публикация перевода'), ('content.translation_drafts_imported', 'Импорт черновиков перевода'), ('content.page_published', 'Публикация контентной страницы'), ('content.legal_version_published', 'Публикация версии юридического документа'), ('user.blocked', 'Блокировка аккаунта'), ('user.unblocked', 'Разблокировка аккаунта'), ('user.deletion_requested', 'Запрос удаления аккаунта'), ('user.deleted', 'Удаление аккаунта'), ('genre.created', 'Создание жанра'), ('genre.updated', 'Изменение жанра'), ('genre.deleted', 'Удаление жанра'), ('tag.created', 'Создание тега'), ('tag.updated', 'Изменение тега'), ('tag.deleted', 'Удаление тега')], max_length=64),
        ),
    ]
