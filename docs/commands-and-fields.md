# 请求字段和参照关系

- `district` 读取 ward, postcode, boundaries，关联 无外部记录。示例请求 `{"ref": "d-north", "ward": "北埠", "postcode": "310201", "boundaries": "北至埠桥，南至虹路"}`。
- `road-range` 读取 official, first_no, last_no, parity，关联 districts。示例请求 `{"ref": "road-carp", "official": "鲤鱼巷", "first_no": 2, "last_no": 62, "parity": "even", "districts": "d-north"}`。
- `spoken-alias` 读取 spoken, locale, reviewed, evidence，关联 roads。示例请求 `{"ref": "a-carp", "spoken": "鱼仔巷", "locale": "local", "reviewed": true, "evidence": "北埠老门牌照片第8页", "roads": "road-carp"}`。
- `address-edition` 读取 edition, effective, approver，关联 aliases。示例请求 `{"ref": "release-north", "edition": 7, "effective": "2026-12-10", "approver": "公共地名审订席", "aliases": "a-carp"}`。
- `address-slip` 读取 house_no, incoming, purpose，关联 editions, roads。示例请求 `{"ref": "slip-32", "house_no": 32, "incoming": "鱼仔巷三十二号", "purpose": "问路", "editions": "release-north", "roads": "road-carp"}`。
- `letter-intake` 读取 street, household, signature, available_on，登记一封词证来信。同一 `ref` 再次登记视为重抄，`copy_no` 递增但不增加户数。示例请求 `{"ref": "letter-ferry", "street": "渡口街", "household": "渡口船家周伯", "signature": "周", "available_on": "2026-12-11"}`。
- `list-letter-households` 按街（可选 `street`）逐户返回来信户与副本数；同一户同一封信抄多少遍都只占一户。
- `open-visit-slip` 读取 ref, visit_on, street，为当天指定街道开回访单，只约该街待访且当天可见面的来信户。同一天同一条街只能开一张单；带 `Idempotency-Key` 重试返回原单，不重复约访。示例请求 `{"ref": "slip-2026-12-11", "visit_on": "2026-12-11", "street": "渡口街"}`。
- `inspect-visit-slip` 读取 visit_on（可选 street），按当天日期找回原单，并逐户给出 scheduled / pending 去向。
