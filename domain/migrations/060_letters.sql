CREATE TABLE IF NOT EXISTS letters (
    letter_ref TEXT NOT NULL CHECK(length(letter_ref) BETWEEN 1 AND 80),
    street TEXT NOT NULL CHECK(length(street) BETWEEN 1 AND 80),
    household TEXT NOT NULL CHECK(length(household) BETWEEN 1 AND 80),
    signature TEXT NOT NULL CHECK(length(signature) BETWEEN 1 AND 80),
    copy_no INTEGER NOT NULL CHECK(copy_no > 0),
    available_on TEXT NOT NULL CHECK(length(available_on)=10),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- 同一封信重抄只是新增副本：一封信对应 1..n 条抄件记录。
    PRIMARY KEY (letter_ref, copy_no)
);
-- 按街/户覆盖索引：去重户数与待访筛选都只走索引，不扫表。
CREATE INDEX IF NOT EXISTS letters_households ON letters (street, household, available_on);
