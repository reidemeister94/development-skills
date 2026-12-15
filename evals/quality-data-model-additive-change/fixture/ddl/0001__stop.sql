CREATE TABLE IF NOT EXISTS equipment.stop (
    stop_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    machine_code text NOT NULL,
    started_at timestamptz NOT NULL,
    ended_at timestamptz,
    CHECK (ended_at IS NULL OR ended_at > started_at)
);
