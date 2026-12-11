CREATE TABLE IF NOT EXISTS visit_slips (
    slip_ref TEXT NOT NULL PRIMARY KEY CHECK(length(slip_ref) BETWEEN 1 AND 80),
    visit_on TEXT NOT NULL CHECK(length(visit_on)=10),
    street TEXT NOT NULL CHECK(length(street) BETWEEN 1 AND 80),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    opened_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- 一天只够跑一条街：同一天同一条街只能开出一张回访单。
    UNIQUE (visit_on, street)
);
CREATE INDEX IF NOT EXISTS visit_slips_by_day ON visit_slips (visit_on, street);

CREATE TABLE IF NOT EXISTS visit_appointments (
    slip_ref TEXT NOT NULL REFERENCES visit_slips(slip_ref),
    household TEXT NOT NULL CHECK(length(household) BETWEEN 1 AND 80),
    street TEXT NOT NULL CHECK(length(street) BETWEEN 1 AND 80),
    letter_ref TEXT NOT NULL CHECK(length(letter_ref) BETWEEN 1 AND 80),
    PRIMARY KEY (slip_ref, household)
);
-- 同一户一旦被某张单约走，后续的单不能重复约访。
CREATE UNIQUE INDEX IF NOT EXISTS visit_appointments_household ON visit_appointments (household);
CREATE INDEX IF NOT EXISTS visit_appointments_slip ON visit_appointments (slip_ref, household);
