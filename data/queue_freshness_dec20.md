# Outreach queue freshness, Dec 20 2026

Checked 2026-12-20T09:42:05.568572+05:00 (+05) against live OLX. Method: per-offer detail endpoint (GET /api/v1/offers/{id}/), raw price compared in the seller's own currency (UYE/USD or UZS, never via FX conversion), structured OLX params (motor_mileage) correct regex characteristic parses. OLX conversion rate at check time: 12205.4 so'm per USD. No seller was contacted. Phones below are masked only.

## Summary

- Queue listings checked: 30
- Live and active: 29
- Dead (removed/sold): 1
- Price changed vs queue: 0
- Title changed vs queue: 0
- Dropped from queue: 2
- Replacements promoted: 2
- Entries regenerated (characteristic corrections): 1
- Unverified (fetch failed, kept, not dropped): 0
- Queue final size: 30 (cap 30), eligible pool now 90

Opening offers use the queue's own rule: 88% of ask, capped by the buyer budget, floored to 100 000 so'm (scripts/pick_first3.py opening_offer). Hard max is the originating request budget. A listing whose 90% seller floor sits above the hard max cannot close inside the budget and leaves the queue.

## Per listing (original queue order)

| Rank was | Listing | Price was (so'm) | Price now (so'm) | Live status | Action | Notes |
|---|---|---|---|---|---|---|
| 1 | [Iphone 15 pro max](https://www.olx.uz/d/obyavlenie/iphone-15-pro-max-ID4xWpN.html) | 6 944 873 | 6 944 873 | active | kept_unchanged | no change |
| 2 | [Iphone 15pro max 256](https://www.olx.uz/d/obyavlenie/iphone-15pro-max-256-ID4vmMU.html) | 6 468 862 | 6 468 862 | active | kept_regenerated | regenerated: characteristics; storage_gb None -> 256 |
| 3 | [Nexia 3 Avtomat 2019](https://www.olx.uz/d/obyavlenie/nexia-3-avtomat-2019-ID4vS3t.html) | 90 319 960 | 90 319 960 | active | kept_unchanged | no change |
| 4 | [Iphone 15 pro max](https://www.olx.uz/d/obyavlenie/iphone-15-pro-max-ID4x5Nj.html) | 6 300 000 | 6 300 000 | active | kept_unchanged | no change |
| 5 | [Chevrolet Lacceti 1.6](https://www.olx.uz/d/obyavlenie/chevrolet-lacceti-1-6-ID4xWBT.html) | 87 878 880 | 87 878 880 | active | kept_unchanged | no change |
| 6 | [Jentra avtomat evro 2016](https://www.olx.uz/d/obyavlenie/jentra-avtomat-evro-2016-ID4xzhu.html) | 87 878 880 | 87 878 880 | active | kept_unchanged | no change |
| 7 | [NEXIA 3 нексия выкуп](https://www.olx.uz/d/obyavlenie/nexia-3-neksiya-vykup-ID4xVbd.html) | 87 878 880 | 87 878 880 | active | kept_unchanged | no change |
| 8 | [Nexia 3  Chevrolet](https://www.olx.uz/d/obyavlenie/nexia-3-chevrolet-ID4xWPO.html) | 87 878 880 | 87 878 880 | active | kept_unchanged | no change |
| 9 | [Nexia 3 mexanika 2018 / 60 000 km / Kraska toza, urilmagan](https://www.olx.uz/d/obyavlenie/nexia-3-mexanika-2018-60-000-km-kraska-toza-urilmagan-ID4xT2o.html) | 87 878 880 | 87 878 880 | active | kept_unchanged | no change |
| 10 | [Neksa 3 avtamat +gaz + shumka](https://www.olx.uz/d/obyavlenie/neksa-3-avtamat-gaz-shumka-ID4xV2m.html) | 86 658 340 | 86 658 340 | active | kept_unchanged | no change |
| 11 | [СРОЧНО Спарк мокрый 2016](https://www.olx.uz/d/obyavlenie/srochno-spark-mokryy-2016-ID4xV0X.html) | 57 365 380 | 57 365 380 | active | kept_unchanged | no change |
| 12 | [Gentra 2016. Qora yaxwi holatda. GEN BOR](https://www.olx.uz/d/obyavlenie/gentra-2016-qora-yaxwi-holatda-gen-bor-ID4lLsQ.html) | 85 437 800 | 85 437 800 | active | kept_unchanged | no change |
| 13 | [Nexia 3 2019 mexanika Некия 3 2019 механика](https://www.olx.uz/d/obyavlenie/nexia-3-2019-mexanika-nekiya-3-2019-mehanika-ID4xzq2.html) | 85 437 800 | 85 437 800 | active | kept_unchanged | no change |
| 14 | [Cobalt 2022 Ltz 76000 yurgan](https://www.olx.uz/d/obyavlenie/cobalt-2022-ltz-76000-yurgan-ID4uJuH.html) | 113 000 000 | 113 000 000 | active | kept_unchanged | no change |
| 15 | [Iphone 15 pro max](https://www.olx.uz/d/obyavlenie/iphone-15-pro-max-ID4xb20.html) | 6 000 000 | 6 000 000 | active | kept_unchanged | no change |
| 16 | [Gentra 2018 mexanika](https://www.olx.uz/d/obyavlenie/gentra-2018-mexanika-ID4wCzc.html) | 84 217 260 | 84 217 260 | active | kept_unchanged | no change |
| 17 | [Jentra ideal holatda](https://www.olx.uz/d/obyavlenie/jentra-ideal-holatda-ID4vqtj.html) | 82 996 720 | 82 996 720 | active | kept_unchanged | no change |
| 18 | [Nexia 3 Автомат](https://www.olx.uz/d/obyavlenie/nexia-3-avtomat-ID4xM42.html) | 82 996 720 | 82 996 720 | active | kept_unchanged | no change |
| 19 | [Ласетти афтомат 1,6 луйк](https://www.olx.uz/d/obyavlenie/lasetti-aftomat-1-6-luyk-ID4wmIf.html) | 82 996 720 | 82 996 720 | active | kept_unchanged | no change |
| 20 | [Cobalt 2022 yil, 108 000 yurgan](https://www.olx.uz/d/obyavlenie/cobalt-2022-yil-108-000-yurgan-ID4xB75.html) | 109 848 600 | 109 848 600 | active | dropped_ineligible | mileage_km 2022 -> 108000 (structured OLX param); verdict=fails |
| 21 | [Chevrolet Gentra](https://www.olx.uz/d/obyavlenie/chevrolet-gentra-ID4tvg8.html) | 81 776 180 | 81 776 180 | active | kept_unchanged | no change |
| 22 | [Nexia 3 2020 yil AVTOMAT metan gaz](https://www.olx.uz/d/obyavlenie/nexia-3-2020-yil-avtomat-metan-gaz-ID4x7Gu.html) | 81 776 180 | 81 776 180 | active | kept_unchanged | no change |
| 23 | [Продаётся кобалт 4 позиция автомат 2022год пробег 55 500 сос](https://www.olx.uz/d/obyavlenie/prodaetsya-kobalt-4-pozitsiya-avtomat-2022god-probeg-55-500-sostoyanie-ID4xawj.html) | 108 628 060 | 108 628 060 | active | kept_unchanged | no change |
| 24 | [Iphone 15 pro max](https://www.olx.uz/d/obyavlenie/iphone-15-pro-max-ID4vd8b.html) | 5 797 565 | 5 797 565 | active | kept_unchanged | no change |
| 25 | [COBALT 2022 yil 33000km yurgan](https://www.olx.uz/d/obyavlenie/cobalt-2022-yil-33000km-yurgan-ID4xJz5.html) | 107 407 520 | 107 407 520 | removed_by_user | dropped_dead | OLX status removed_by_user (HTTP 410) |
| 26 | [Nexia 3 chevrolet](https://www.olx.uz/d/obyavlenie/nexia-3-chevrolet-ID4cjI2.html) | 80 555 640 | 80 555 640 | active | kept_unchanged | no change |
| 27 | [Кобалт 2021, Автомат 4-позиция](https://www.olx.uz/d/obyavlenie/kobalt-2021-avtomat-4-pozitsiya-ID4xI0Q.html) | 106 186 980 | 106 186 980 | active | kept_unchanged | no change |
| 28 | [Продаётся Cobalt Ravon R4](https://www.olx.uz/d/obyavlenie/prodaetsya-cobalt-ravon-r4-ID4slvb.html) | 106 000 000 | 106 000 000 | active | kept_unchanged | no change |
| 29 | [Chevrolet Cobalt 2021](https://www.olx.uz/d/obyavlenie/chevrolet-cobalt-2021-ID4x2uf.html) | 105 000 000 | 105 000 000 | active | kept_unchanged | no change |
| 30 | [KOBALT 2022 COBALT 36000 km GEN bor](https://www.olx.uz/d/obyavlenie/kobalt-2022-cobalt-36000-km-gen-bor-ID4x5Rf.html) | 104 356 170 | 104 356 170 | active | kept_unchanged | no change; OLX previous price 8600 (already reflected in the queue price) |

## Replacement candidates checked

| Listing | Action | Notes |
|---|---|---|
| Нексия 3. Nexia 3 белого цвета. ок ранг 2017 йил 132 минг пр (id 67014653) | promoted | mileage_km 3201 -> 132000 (structured OLX param); regenerated: characteristics |
| Нексия3 ок ранг автомат коробка , (id 67184608) | skipped_ineligible | same seller already in queue (one conversation per seller) |
| Iphone 15 promax 256gb (id 67183817) | promoted | no change |

## Notes

- Survivors keep their original rank order; replacements append at the end in pipeline priority order. Ranks were renumbered 1..30 after drops.
- Pipeline totals (100 analyzed, 79 simulated deals, $41,431 simulated savings) remain the generation snapshot from 2026-12-20T05:23:42.984930+05:00. Freshness corrections that flip a verdict are recorded per item in data/pipeline100.json under freshness and remove the listing from the queue; the snapshot totals were not rewritten.
- Full seller phones for the final queue live only in data/outreach_phones.local.json (gitignored, mode 0600), regenerated by scripts/prepare_outreach_local.py. The queue and this log carry masked phones only.
- All queue rows stay queued_pending_approval. Nothing was sent to any seller.

## Pass 2 (round 7, 11:02 +05)
Top 10 re-fetched from OLX detail endpoint: 10/10 active (HTTP 200), 0 price changes in seller currency, 0 dropped, first 3 unchanged, all deals possible inside hard max. No message regeneration needed.
