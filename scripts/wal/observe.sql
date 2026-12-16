-- PostgreSQL 18 primary. Set wal_slot using psql -v. All samples are per primary.
WITH state AS (
  SELECT s.slot_name, s.wal_status, s.inactive_since, r.state,
         r.flush_lsn, r.reply_time, r.flush_lag, s.restart_lsn,
         pg_current_wal_flush_lsn() AS head, statement_timestamp() AS observed
  FROM (VALUES (1)) AS seed(n)
  LEFT JOIN pg_replication_slots s
    ON s.slot_type = 'physical' AND s.slot_name = :'wal_slot'
  LEFT JOIN pg_stat_replication r ON r.pid = s.active_pid
)
SELECT name || ' ' || value
FROM state, LATERAL (VALUES
 ('ba_wal_observed_seconds', floor(extract(epoch FROM observed))),
 ('ba_wal_slot_usable', CASE WHEN wal_status IN ('reserved','extended') THEN 1 ELSE 0 END),
 ('ba_wal_streaming', CASE WHEN state = 'streaming' AND flush_lsn IS NOT NULL
                          AND reply_time >= observed - interval '60 seconds' THEN 1 ELSE 0 END),
 ('ba_wal_retained_bytes', coalesce(pg_wal_lsn_diff(head, restart_lsn), -1)),
 ('ba_wal_pending_bytes', coalesce(pg_wal_lsn_diff(head, flush_lsn), -1)),
 ('ba_wal_flush_position', coalesce(pg_wal_lsn_diff(flush_lsn, '0/0'), -1)),
 ('ba_wal_flush_lag_seconds', coalesce(extract(epoch FROM flush_lag), -1)),
 ('ba_wal_inactive_seconds', coalesce(floor(extract(epoch FROM observed - inactive_since)), 0))
) AS measurements(name,value);
