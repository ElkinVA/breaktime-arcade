"""Account cabinet: personal records, ranks and verified playtime (§2.10.4)."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from django.db import connection
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.accounts.models import User, UserProfile
from apps.catalog.models import Game, GameTranslation, GameVersion, Genre
from apps.gameplay.models import GameResult, GameSession, LeaderboardEntry, UserGamePlaytime
from apps.i18n.models import Language
from apps.leaderboards.services.queries import get_leaderboard, get_personal_best

LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "throttle": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}


def _user(login: str, nickname: str) -> User:
    user = User.objects.create_user(login=login, password="correct horse battery staple")
    UserProfile.objects.create(
        user=user,
        nickname=nickname,
        nickname_skeleton=nickname.lower(),
    )
    return user


def _game(
    technical_id: str,
    *,
    name: str | None = None,
    direction: str = "higher_is_better",
    leaderboard_enabled: bool = True,
) -> Game:
    genre = Genre.objects.create(code=f"genre_{technical_id}")
    game = Game.objects.create(
        technical_id=technical_id,
        host_label=f"{technical_id.replace('_', '-')}.games.test",
        slug=f"slug-{technical_id}",
        primary_genre=genre,
        status=Game.STATUS_PUBLISHED,
        published_at=timezone.now(),
        score_direction=direction,
        leaderboard_enabled=leaderboard_enabled,
    )
    version = GameVersion.objects.create(
        game=game,
        semver="1.0.0",
        package_hash="a" * 64,
        runtime_hash="b" * 64,
        sdk_version="1.1.0",
        size_bytes=1000,
        manifest={},
        supported_languages=["en"],
    )
    game.current_version = version
    game.save(update_fields=["current_version"])
    if name is not None:
        GameTranslation.objects.create(
            game=game,
            language=Language.objects.get(code="en"),
            name=name,
            slug=f"tr-{technical_id}",
            short_description="Short description",
            description="Description",
        )
    return game


def _entry(
    game: Game,
    user: User,
    value: int,
    *,
    achieved_at=None,
    is_public: bool = True,
    result_is_public: bool = True,
    epoch: int | None = None,
) -> LeaderboardEntry:
    now = timezone.now()
    entry_epoch = game.leaderboard_epoch if epoch is None else epoch
    session = GameSession.objects.create(
        game=game,
        game_version=game.current_version,
        subject_type=GameSession.SUBJECT_USER,
        subject_id=user.id,
        mode=GameSession.MODE_USER,
        state=GameSession.STATE_FINISHED,
        seed="seed",
        max_session_seconds=1800,
        activated_at=now - timedelta(seconds=30),
        last_heartbeat_at=now,
        finished_at=now,
    )
    result = GameResult.objects.create(
        session=session,
        game=game,
        game_version=game.current_version,
        subject_type=GameResult.SUBJECT_USER,
        user=user,
        epoch=entry_epoch,
        value=value,
        unit=game.score_unit,
        duration_ms=30_000,
        is_public=result_is_public,
        idempotency_key=f"key-{user.pk}-{game.pk}-{value}",
    )
    moment = achieved_at or result.created_at
    if achieved_at is not None:
        GameResult.objects.filter(pk=result.pk).update(created_at=achieved_at)
        result.refresh_from_db()
        moment = result.created_at
    return LeaderboardEntry.objects.create(
        game=game,
        epoch=entry_epoch,
        user=user,
        best_result=result,
        value=value,
        achieved_at=moment,
        is_public=is_public,
        trust_level=GameResult.TRUST_CLIENT_REPORTED,
    )


def _hidden_result(
    game: Game,
    user: User,
    value: int,
    *,
    achieved_at=None,
    epoch: int | None = None,
) -> GameResult:
    now = timezone.now()
    session = GameSession.objects.create(
        game=game,
        game_version=game.current_version,
        subject_type=GameSession.SUBJECT_USER,
        subject_id=user.id,
        mode=GameSession.MODE_USER,
        state=GameSession.STATE_FINISHED,
        seed=f"hidden-{uuid.uuid4().hex}",
        max_session_seconds=1800,
        activated_at=now - timedelta(seconds=30),
        last_heartbeat_at=now,
        finished_at=now,
    )
    result = GameResult.objects.create(
        session=session,
        game=game,
        game_version=game.current_version,
        subject_type=GameResult.SUBJECT_USER,
        user=user,
        epoch=game.leaderboard_epoch if epoch is None else epoch,
        value=value,
        unit=game.score_unit,
        duration_ms=30_000,
        is_public=False,
        idempotency_key=f"hidden-{user.pk}-{game.pk}-{value}",
    )
    if achieved_at is not None:
        GameResult.objects.filter(pk=result.pk).update(created_at=achieved_at)
        result.refresh_from_db()
    return result


def _playtime(user: User, game: Game, seconds: int) -> UserGamePlaytime:
    return UserGamePlaytime.objects.create(
        user=user,
        game=game,
        verified_seconds=seconds,
    )


def _records(response) -> dict[str, dict]:
    return {item["game"].technical_id: item for item in response.context["my_games"]}


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_profile_lists_best_result_rank_playtime_and_links() -> None:
    target = _user("target", "Target")
    higher = _game("alpha_game", name="Alpha Game")
    lower = _game("beta_game", name="Beta Game", direction="lower_is_better")
    detail_only = _game("gamma_game", name="Gamma Game", leaderboard_enabled=False)

    _entry(higher, _user("rival_one", "Rival One"), 100)
    _entry(higher, target, 50)
    _entry(lower, _user("rival_two", "Rival Two"), 5)
    _entry(lower, target, 10)

    _playtime(target, higher, 125)
    _playtime(target, lower, 60)
    _playtime(target, detail_only, 15)

    client = Client()
    client.force_login(target)
    response = client.get("/en/account/")

    assert response.status_code == 200
    records = _records(response)
    assert set(records) == {"alpha_game", "beta_game", "gamma_game"}

    alpha = records["alpha_game"]
    assert alpha["name"] == "Alpha Game"
    assert alpha["best_value"] == 50
    assert alpha["rank"] == 2
    assert alpha["playtime_seconds"] == 125

    beta = records["beta_game"]
    assert beta["name"] == "Beta Game"
    assert beta["best_value"] == 10
    assert beta["rank"] == 2
    assert beta["playtime_seconds"] == 60

    gamma = records["gamma_game"]
    assert gamma["best_value"] is None
    assert gamma["rank"] is None
    assert gamma["playtime_seconds"] == 15

    content = response.content.decode()
    assert "My games" in content
    assert "Alpha Game" in content
    assert "Beta Game" in content
    assert "Gamma Game" in content
    assert 'href="/en/games/slug-alpha_game/leaderboard/"' in content
    assert 'href="/en/games/slug-gamma_game/"' in content
    assert "125 s" in content


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_profile_rank_matches_existing_leaderboard_tie_break() -> None:
    target = _user("target", "Target")
    rival = _user("rival", "Rival")
    game = _game("rank_tie_game", name="Rank Tie Game")
    early = timezone.now() - timedelta(hours=1)

    _entry(game, rival, 50, achieved_at=early)
    _entry(game, target, 50)

    client = Client()
    client.force_login(target)
    record = _records(client.get("/en/account/"))["rank_tie_game"]

    expected = get_personal_best(game, target)["rank"]
    assert expected == 2
    assert record["rank"] == expected
    assert get_leaderboard(game, limit=10, user=target)["me"]["rank"] == expected


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_profile_playtime_only_and_record_only_games_are_both_listed() -> None:
    target = _user("target", "Target")
    played = _game("played_only_game", name="Played Only")
    recorded = _game("recorded_only_game", name="Recorded Only")

    _playtime(target, played, 90)
    _entry(recorded, target, 7)

    client = Client()
    client.force_login(target)
    records = _records(client.get("/en/account/"))

    assert records["played_only_game"]["best_value"] is None
    assert records["played_only_game"]["rank"] is None
    assert records["played_only_game"]["playtime_seconds"] == 90
    assert records["recorded_only_game"]["best_value"] == 7
    assert records["recorded_only_game"]["rank"] == 1
    assert records["recorded_only_game"]["playtime_seconds"] is None


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_profile_empty_state_is_friendly() -> None:
    user = _user("empty_user", "Empty User")
    client = Client()
    client.force_login(user)

    response = client.get("/en/account/")

    assert response.status_code == 200
    assert response.context["my_games"] == []
    assert 'data-testid="my-games-empty"' in response.content.decode()
    assert "You have no game records yet." in response.content.decode()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_profile_requires_authentication() -> None:
    response = Client().get("/en/account/")

    assert response.status_code == 302
    assert "/en/auth/login/" in response["Location"]


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_profile_record_queries_do_not_grow_with_game_count() -> None:
    target = _user("query_user", "Query User")
    first = _game("query_game_0", name="Query Game 0")
    _entry(first, target, 10)
    _hidden_result(first, target, 99)
    _playtime(target, first, 20)

    client = Client()
    client.force_login(target)
    client.get("/en/account/")  # warm the i18n dictionary cache

    with CaptureQueriesContext(connection) as baseline:
        assert client.get("/en/account/").status_code == 200

    for index in range(1, 5):
        game = _game(f"query_game_{index}", name=f"Query Game {index}")
        _entry(game, target, index)
        _hidden_result(game, target, 100 + index)
        _playtime(target, game, index * 10)

    with CaptureQueriesContext(connection) as many:
        assert client.get("/en/account/").status_code == 200

    assert len(many) == len(baseline)


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_profile_shows_owner_hidden_entry_with_marker_and_no_rank() -> None:
    target = _user("hidden_entry_owner", "Hidden Entry Owner")
    game = _game("hidden_entry_game", name="Hidden Entry Game")
    _entry(game, target, 77, is_public=False)

    client = Client()
    client.force_login(target)
    response = client.get("/en/account/")

    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    record = _records(response)["hidden_entry_game"]
    assert record["best_value"] == 77
    assert record["rank"] is None
    assert record["visibility"] == "hidden"
    assert record["is_public"] is False
    assert record["hidden_best_value"] is None

    content = response.content.decode()
    assert 'data-testid="my-game-hidden-badge"' in content
    assert "Hidden result" in content
    assert 'data-testid="my-game-rank">—<' in content

    assert get_personal_best(game, target) == {
        "value": None,
        "achieved_at": None,
        "rank": None,
    }
    assert get_leaderboard(game, limit=10, user=target)["entries"] == []
    assert get_leaderboard(game, limit=10, user=target)["me"] is None


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_hidden_result_is_visible_only_to_its_owner() -> None:
    owner = _user("hidden_owner", "Hidden Owner")
    rival = _user("hidden_rival", "Hidden Rival")
    game = _game("hidden_visibility_game", name="Hidden Visibility Game")
    _hidden_result(game, owner, 987654)

    owner_client = Client()
    owner_client.force_login(owner)
    owner_content = owner_client.get("/en/account/").content.decode()
    assert "987654" in owner_content
    assert "Hidden result" in owner_content

    rival_client = Client()
    rival_client.force_login(rival)
    rival_response = rival_client.get("/en/account/")
    rival_content = rival_response.content.decode()
    assert "987654" not in rival_content
    assert _records(rival_response) == {}

    guest_content = Client().get(f"/en/games/{game.slug}/leaderboard/").content.decode()
    assert "987654" not in guest_content
    public_api = Client().get(f"/api/v1/games/{game.technical_id}/leaderboard")
    assert public_api.status_code == 200
    assert public_api.json()["entries"] == []


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_hidden_result_does_not_change_public_rank_or_personal_best() -> None:
    owner = _user("hidden_rank_owner", "Hidden Rank Owner")
    leader = _user("hidden_rank_leader", "Hidden Rank Leader")
    runner_up = _user("hidden_rank_second", "Hidden Rank Second")
    game = _game("hidden_rank_game", name="Hidden Rank Game")
    _entry(game, leader, 100)
    _entry(game, runner_up, 50)
    _hidden_result(game, owner, 999)

    board = get_leaderboard(game, limit=10, user=owner)
    assert [item["value"] for item in board["entries"]] == [100, 50]
    assert [item["rank"] for item in board["entries"]] == [1, 2]
    assert board["me"] is None
    assert get_personal_best(game, owner)["value"] is None

    public_api = Client().get(f"/api/v1/games/{game.technical_id}/leaderboard").json()
    assert [item["value"] for item in public_api["entries"]] == [100, 50]
    assert all(item["value"] != 999 for item in public_api["entries"])

    owner_client = Client()
    owner_client.force_login(owner)
    best_api = owner_client.get(f"/api/v1/games/{game.technical_id}/me/best")
    assert best_api.status_code == 200
    assert best_api.json()["value"] is None
    assert best_api.json()["rank"] is None


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_public_and_hidden_records_coexist_without_replacing_public_pb() -> None:
    owner = _user("coexist_owner", "Coexist Owner")
    leader = _user("coexist_leader", "Coexist Leader")
    game = _game("coexist_game", name="Coexist Game")
    _entry(game, leader, 100)
    _entry(game, owner, 50)
    _hidden_result(game, owner, 80)

    client = Client()
    client.force_login(owner)
    response = client.get("/en/account/")
    record = _records(response)["coexist_game"]

    assert record["best_value"] == 50
    assert record["rank"] == 2
    assert record["visibility"] == "public"
    assert record["is_public"] is True
    assert record["hidden_best_value"] == 80
    assert record["hidden_achieved_at"] is not None

    content = response.content.decode()
    assert 'data-testid="my-game-hidden-result"' in content
    assert "Hidden result: 80" in content
    assert get_personal_best(game, owner)["value"] == 50
    assert [item["value"] for item in get_leaderboard(game, limit=10, user=owner)["entries"]] == [
        100,
        50,
    ]


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_hidden_records_from_stale_epoch_or_unpublished_game_are_not_exposed() -> None:
    owner = _user("stale_hidden_owner", "Stale Hidden Owner")
    game = _game("stale_hidden_game", name="Stale Hidden Game")
    game.leaderboard_epoch = 2
    game.save(update_fields=["leaderboard_epoch"])
    _entry(game, owner, 888, is_public=False, epoch=1)
    _hidden_result(game, owner, 777, epoch=1)

    unpublished = _game("unpublished_hidden_game", name="Unpublished Hidden Game")
    unpublished.status = Game.STATUS_HIDDEN
    unpublished.save(update_fields=["status"])
    _hidden_result(unpublished, owner, 666)

    client = Client()
    client.force_login(owner)
    response = client.get("/en/account/")
    records = _records(response)

    assert records == {}
    content = response.content.decode()
    for value in (888, 777, 666):
        assert str(value) not in content


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_hidden_best_candidate_uses_game_direction() -> None:
    owner = _user("hidden_direction_owner", "Hidden Direction Owner")
    game = _game("hidden_direction_game", name="Hidden Direction Game", direction="lower_is_better")
    base = timezone.now() - timedelta(hours=1)
    _hidden_result(game, owner, 50, achieved_at=base)
    _hidden_result(game, owner, 10, achieved_at=base + timedelta(minutes=1))

    client = Client()
    client.force_login(owner)
    record = _records(client.get("/en/account/"))["hidden_direction_game"]

    assert record["best_value"] == 10
    assert record["visibility"] == "hidden"
    assert record["rank"] is None


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_hidden_result_keeps_playtime_visible() -> None:
    owner = _user("hidden_playtime_owner", "Hidden Playtime Owner")
    game = _game("hidden_playtime_game", name="Hidden Playtime Game")
    _entry(game, owner, 77, is_public=False)
    _playtime(owner, game, 42)

    client = Client()
    client.force_login(owner)
    response = client.get("/en/account/")
    record = _records(response)["hidden_playtime_game"]

    assert record["playtime_seconds"] == 42
    assert record["playtime_display"] == "42 s"
    assert "42 s" in response.content.decode()


@pytest.mark.django_db
@override_settings(CACHES=LOCMEM_CACHES)
def test_hidden_result_marker_is_localized_in_russian() -> None:
    owner = _user("ru_hidden_owner", "RU Hidden Owner")
    game = _game("ru_hidden_game", name="RU Hidden Game")
    _entry(game, owner, 77, is_public=False)

    client = Client()
    client.force_login(owner)
    content = client.get("/ru/account/").content.decode()

    assert "Скрытый результат" in content
    assert "77" in content
    assert "Hidden result" not in content
