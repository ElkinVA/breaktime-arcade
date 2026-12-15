"""Keep the write portion of a verified submission in one PostgreSQL call."""

from django.db import migrations

CREDIT = """
CREATE FUNCTION gameplay_credit_play(
    p_game uuid, p_kind text, p_subject uuid, p_time timestamptz,
    p_duration bigint, p_complete boolean
) RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE
    credited boolean;
BEGIN
    INSERT INTO gameplay_play_credit AS pc
        (game_id, subject_type, subject_id, last_credited_at)
    VALUES (p_game, p_kind, p_subject, p_time)
    ON CONFLICT (game_id, subject_type, subject_id) DO UPDATE
        SET last_credited_at = EXCLUDED.last_credited_at
        WHERE pc.last_credited_at <= EXCLUDED.last_credited_at - interval '30 minutes';
    credited := FOUND;

    INSERT INTO gameplay_daily_stats AS ds
        (game_id, date, sessions, unique_sessions, completions, avg_duration_ms)
    VALUES (p_game, (p_time AT TIME ZONE 'UTC')::date, 1, credited::int,
            p_complete::int, p_duration)
    ON CONFLICT (game_id, date) DO UPDATE
        SET sessions = ds.sessions + 1,
            unique_sessions = ds.unique_sessions + EXCLUDED.unique_sessions,
            completions = ds.completions + EXCLUDED.completions,
            avg_duration_ms = (ds.avg_duration_ms * ds.sessions + p_duration)
                              / (ds.sessions + 1);
    RETURN credited;
END;
$$;
"""

WRITE = """
CREATE FUNCTION gameplay_write_result(
    p_session uuid, p_user uuid, p_time timestamptz, p_key text,
    p_value bigint, p_duration bigint, p_unit text, p_epoch integer,
    p_lower boolean, p_trust text, p_flags jsonb, p_quarantine boolean,
    p_board_key bigint, p_min_credit bigint
) RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE
    run gameplay_session%ROWTYPE;
    result_id uuid;
    achieved timestamptz := clock_timestamp();
    best_value bigint := p_value;
    best_time timestamptz := achieved;
    personal boolean := false;
    visible boolean := true;
    place bigint;
    answer jsonb;
BEGIN
    -- The caller holds the account and session locks and has verified the run.
    UPDATE gameplay_session SET state='finished', finished_at=p_time, updated_at=achieved
        WHERE id=p_session AND subject_type='user' AND subject_id=p_user AND state='active'
        RETURNING * INTO STRICT run;

    INSERT INTO gameplay_result
        (session_id, game_id, game_version_id, subject_type, user_id, epoch,
         value, unit, duration_ms, trust_level, is_public, is_quarantined, is_test,
         idempotency_key, response, verifier_flags, created_at)
    VALUES (run.id, run.game_id, run.game_version_id, 'user', p_user, p_epoch,
            p_value, p_unit, p_duration, p_trust, true, p_quarantine, run.mode <> 'user',
            p_key, '{}'::jsonb, p_flags, achieved)
    RETURNING id INTO result_id;

    IF p_board_key IS NOT NULL AND run.mode='user' AND NOT p_quarantine THEN
        PERFORM pg_advisory_xact_lock(p_board_key);
        INSERT INTO gameplay_leaderboard_entry AS le
            (game_id, epoch, user_id, best_result_id, value, achieved_at,
             is_public, trust_level, created_at, updated_at)
        VALUES (run.game_id, p_epoch, p_user, result_id, p_value, achieved,
                true, p_trust, achieved, achieved)
        ON CONFLICT (game_id, epoch, user_id) DO UPDATE
            SET best_result_id=EXCLUDED.best_result_id, value=EXCLUDED.value,
                achieved_at=EXCLUDED.achieved_at, is_public=true,
                trust_level=EXCLUDED.trust_level, updated_at=EXCLUDED.updated_at
            WHERE (p_lower AND p_value < le.value)
               OR (NOT p_lower AND p_value > le.value)
               OR (p_value=le.value AND achieved < le.achieved_at);
        personal := FOUND;

        -- Rank the user's existing best when this attempt did not improve it.
        IF NOT personal THEN
            SELECT value, achieved_at, is_public INTO STRICT best_value, best_time, visible
            FROM gameplay_leaderboard_entry
            WHERE game_id=run.game_id AND epoch=p_epoch AND user_id=p_user;
        END IF;
        -- A private best has no position on the public leaderboard.
        IF visible THEN
            SELECT count(*) + 1 INTO place
            FROM gameplay_leaderboard_entry
            WHERE game_id=run.game_id AND epoch=p_epoch AND is_public
              AND ((p_lower AND value < best_value)
                OR (NOT p_lower AND value > best_value)
                OR (value=best_value AND (achieved_at,user_id) < (best_time,p_user)));
        END IF;
    END IF;

    answer := jsonb_build_object(
        'status', CASE WHEN p_quarantine THEN 'quarantined' ELSE 'saved' END,
        'rank', place, 'is_personal_best', personal,
        'is_record', personal AND place = 1, 'trust_level', p_trust
    );
    UPDATE gameplay_result SET response=answer WHERE id=result_id;
    IF run.mode='user' AND run.credited_ms >= p_min_credit THEN
        PERFORM gameplay_credit_play(run.game_id, run.subject_type, run.subject_id,
                                     p_time, run.credited_ms, true);
    END IF;
    RETURN answer;
END;
$$;
"""


class Migration(migrations.Migration):
    dependencies = [("gameplay", "0015_session_score_rules")]
    operations = [
        migrations.RunSQL(
            CREDIT, "DROP FUNCTION gameplay_credit_play(uuid,text,uuid,timestamptz,bigint,boolean)"
        ),
        migrations.RunSQL(
            WRITE,
            "DROP FUNCTION gameplay_write_result(uuid,uuid,timestamptz,text,bigint,bigint,"
            "text,integer,boolean,text,jsonb,boolean,bigint,bigint)",
        ),
    ]
