# nyangamo_core.py — 냥아모 백엔드 조각(공용: 설정값·작은 도구·플랫폼 어댑터·저장소·catmad.kr 호출·화이트리스트·load·me·인증·구매). app.py 가 순서대로 같은 이름공간에 읽어 들인다 — 따로 import 하지 않는다.
# (피클 미니앱 업로드가 파일당 약 256KB 라 기능별로 나눈다.)

import base64
import hashlib
import json
import math
import os
import re
import sqlite3
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import requests
from flask import Flask, g, jsonify, make_response, request, send_file

API_BASE = os.environ.get("NYANGAMO_API_BASE") or ""
if not re.match(r"https://catmad\.kr/", API_BASE):      # 토큰을 보내는 곳
    API_BASE = "https://catmad.kr/pickle-api.php"
API_V = 1
VERSION = "0.1.15"        # 회원에게 보이는 버전 — 여기 한 곳. 재배포할 때마다 끝자리를 하나 올린다(0.1 → 0.1.1 → … 0.1.9 → 0.1.10 · 큰 기능을 열 때 0.2 · 정식 1.0)(안 올리면 repo_sync.py release 가 멈춘다)
BUILD = "642c1866f580"          # 배포 묶음을 만들 때 판 번호로 바뀐다(scripts/build_release.py) — 개발 사본은 dev
UPDATE_URL = os.environ.get("NYANGAMO_UPDATE_URL", "https://catmad.kr/nyangamo/latest.json")
VERIFY_URL = "https://catmad.kr/pickle-login.php"

CONNECT_TIMEOUT = 2.5      # catmad.kr 연결
READ_TIMEOUT = 3.5         # 응답 대기
REQ_BUDGET = 8.0           # 한 요청에서 catmad.kr 에 쓰는 총 시간(플랫폼 제한 10초)

HEALTH_TTL = 60            # 서버 배포/기능 플래그
HEALTH_STALE_MAX = 600     # 이만큼 늙으면 화면을 세워 두고서라도 다시 받는다
WHOAMI_TTL = 120           # 연결 상태·포인트
PROMPTS_TTL = 120          # 마켓 목록 — 만료 표시용. 다시 받는 건 `prompts=1`(마켓 열기·드롭다운 누름)과 캐시가 없을 때뿐
UPDATE_TTL = 3600          # 새 판 확인 간격
UPDATE_RETRY = 120         # 확인하지 못했으면 이만큼 뒤에 다시
RUNS_TTL = 45              # 오늘 실행 현황

KST = timezone(timedelta(hours=9))

DEFAULT_FEATURES = {"prompt_market": False, "ban_catai": False, "pass": False,
                    "queue_edit": False}

# 캐시를 즉시 버려야 하는 코드 / 토큰까지 지워야 하는 코드
CACHE_DROP_CODES = {"TOKEN_EXPIRED", "TOKEN_INVALID", "TOKEN_REVOKED", "AUTH_REQUIRED",
                    "PROMPT_NOT_OWNED", "PROMPT_DEMO_EXPIRED"}
SIGNOUT_CODES = {"TOKEN_EXPIRED", "TOKEN_INVALID", "TOKEN_REVOKED", "AUTH_REQUIRED"}

BUY_MESSAGES = {
    "INSUFFICIENT_POINTS": "포인트가 부족해요. 냥아모 화면 위 세트권·포인트 › [포인트 충전]에서 충전해 주세요.",
    "SOLD_OUT": "이 프롬프트는 판매가 끝났습니다.",
    "PROMPT_FREE": "무료 프롬프트입니다. 구매 없이 바로 실행할 수 있어요.",
    "PROMPT_NOT_FOUND": "프롬프트를 찾지 못했습니다. 목록을 새로고침해 주세요.",
    "QUOTA_EXCEEDED": "오늘 실행 한도를 다 썼습니다. 내일 이어서 하세요.",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS user_state (
    x_user       TEXT PRIMARY KEY,
    app_token    TEXT,
    token_id     TEXT,
    device_name  TEXT,
    user_json    TEXT,
    device_json  TEXT,
    points       INTEGER,
    points_known INTEGER NOT NULL DEFAULT 0,
    whoami_at    INTEGER NOT NULL DEFAULT 0,
    auth_error   TEXT,
    send_from    INTEGER NOT NULL DEFAULT 0,      -- 전송 카드가 보여 줄 묶음의 시작(새 묶음·[닫기]가 옮긴다)
    created_at   INTEGER NOT NULL DEFAULT 0,
    updated_at   INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS ent_cache (
    x_user      TEXT PRIMARY KEY,
    payload     TEXT NOT NULL,
    rev         TEXT,
    cache_until INTEGER NOT NULL DEFAULT 0,
    fetched_at  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS prompts_cache (
    x_user    TEXT PRIMARY KEY,
    payload   TEXT NOT NULL,
    owned_rev TEXT,
    fetched_at INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS runs_cache (
    x_user     TEXT NOT NULL,
    ymd        TEXT NOT NULL,
    payload    TEXT NOT NULL,
    fetched_at INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (x_user, ymd)
);
CREATE TABLE IF NOT EXISTS pending_auth (
    x_user      TEXT PRIMARY KEY,
    device_code TEXT,
    user_code   TEXT,
    verify_url  TEXT,
    expires_at  INTEGER,
    interval_s  INTEGER,
    created_at  INTEGER
);
CREATE TABLE IF NOT EXISTS global_cache (
    k          TEXT PRIMARY KEY,
    payload    TEXT,
    fetched_at INTEGER
);
CREATE TABLE IF NOT EXISTS feat2 (
    feature    TEXT PRIMARY KEY,
    ready      INTEGER NOT NULL DEFAULT 0,
    checked_at INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS biz_cache (
    x_user     TEXT PRIMARY KEY,
    payload    TEXT NOT NULL,
    fetched_at INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sourcing_cache (
    x_user     TEXT NOT NULL,
    cache_key  TEXT NOT NULL,
    payload    TEXT NOT NULL,
    fetched_at INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (x_user, cache_key)
);
CREATE TABLE IF NOT EXISTS gift_cache (
    x_user     TEXT NOT NULL,
    biz_id     TEXT NOT NULL,
    cache_key  TEXT NOT NULL DEFAULT '',
    payload    TEXT NOT NULL,
    fetched_at INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (x_user, biz_id, cache_key)
);
-- 공급사 추가 상품 적합 — kind none: 후보 0개 또는 AI 가 후보 전체를 «어느 본품에도 쓰기 어려움» · nomerge: 서버 NOT_MERGEABLE
-- (30일 동안 후보 조회를 건너뛴다 · 사용자가 그 공급사 추가 상품을 저장하면 지운다 · 매칭은 여전히 상품마다)
CREATE TABLE IF NOT EXISTS gift_fit (
    x_user      TEXT NOT NULL,
    biz_id      TEXT NOT NULL,
    supplier_id TEXT NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'none',
    at          INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (x_user, biz_id, supplier_id)
);
CREATE TABLE IF NOT EXISTS rate_limit (
    x_user       TEXT NOT NULL,
    action       TEXT NOT NULL,
    window_start INTEGER NOT NULL DEFAULT 0,
    count        INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (x_user, action)
);
CREATE TABLE IF NOT EXISTS curation_logs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    x_user        TEXT NOT NULL,
    biz_id        TEXT NOT NULL,
    item_no       TEXT NOT NULL,
    dome_no       TEXT NOT NULL DEFAULT '',       -- 도매매(도매꾹) 상품번호 — 마이박스 삭제 큐가 같이 쓴다
    supplier_id   TEXT NOT NULL DEFAULT '',
    supplier_nick TEXT NOT NULL DEFAULT '',
    seller_name   TEXT NOT NULL DEFAULT '',       -- 공급사 이름(닉네임과 다를 때) — 화면 식별용
    before_title  TEXT NOT NULL DEFAULT '',
    after_title   TEXT NOT NULL DEFAULT '',
    after_bytes   INTEGER NOT NULL DEFAULT 0,
    category      TEXT NOT NULL DEFAULT '',
    supply_price  INTEGER,
    sale_price    INTEGER,
    before_image  TEXT NOT NULL DEFAULT '',
    after_image   TEXT NOT NULL DEFAULT '',
    crop_image    TEXT NOT NULL DEFAULT '',        -- 캡쳐 대표(가공 전 잘라낸 대표 이미지)
    banner_image  TEXT NOT NULL DEFAULT '',
    banner_color  TEXT NOT NULL DEFAULT '',        -- 배너에 실제로 쓴 강조색 #RRGGBB(자동이면 AI 가 고른 팔레트 색)
    keywords      TEXT NOT NULL DEFAULT '[]',
    gift_enabled  INTEGER NOT NULL DEFAULT 0,
    gift_summary  TEXT NOT NULL DEFAULT '없음',
    market_status TEXT NOT NULL DEFAULT '',
    sent          INTEGER NOT NULL DEFAULT 0,     -- 전송 완료(=목록에서 감춤). market_status 로 계산해 둔다
    brand         TEXT NOT NULL DEFAULT '',       -- 마켓 전송 필수값(SEND_REQUIRED)
    ss_cate_code  TEXT NOT NULL DEFAULT '',       -- 스마트스토어 카테고리 코드(숫자)
    send_state    TEXT NOT NULL DEFAULT '',       -- '' · queued · sending · sent(전부 성공) · partial(일부) · failed(전부 실패)
    send_note     TEXT NOT NULL DEFAULT '',
    send_queued_at INTEGER NOT NULL DEFAULT 0,
    sent_markets  TEXT NOT NULL DEFAULT '',       -- {마켓: bool} 마켓별 전송 결과
    send_markets  TEXT NOT NULL DEFAULT '',       -- 재전송할 마켓 목록(비면 켜 둔 마켓 전부)
    sent_at       INTEGER NOT NULL DEFAULT 0,     -- 마지막 전송 결과 시각(7일 정리 기준)
    market_notes  TEXT NOT NULL DEFAULT '',       -- {마켓: 실패 사유}
    send_act_at   INTEGER NOT NULL DEFAULT 0,     -- 마지막 전송 소식(시작·결과 ack) 시각
    archived      INTEGER NOT NULL DEFAULT 0,     -- 1 = 목록에서 감춤(지우지 않음)
    gift_item_no  TEXT NOT NULL DEFAULT '',       -- AI 가 고른 추가 상품(gift_pick) — 이름은 gift_summary · 켜짐은 gift_enabled
    gift_price    INTEGER,
    gift_thumb    TEXT NOT NULL DEFAULT '',
    gift_why      TEXT NOT NULL DEFAULT '',       -- 고른(또는 안 고른) 이유 한 줄
    gift_opt_code TEXT NOT NULL DEFAULT '',       -- 추가 상품이 옵션 상품이면 고른 옵션
    gift_opt_name TEXT NOT NULL DEFAULT '',
    gift_opt_count INTEGER NOT NULL DEFAULT 0,    -- 옵션 수 — 2 이상이면 배너에 «색상·디자인 랜덤»
    price_step    TEXT NOT NULL DEFAULT '',       -- 보낼 때 쓴 판매가 단계(nyangamo_send.py 묶음 번호) — 빠진 마켓만 다시 보낼 때 같은 값
    banner_wait   INTEGER NOT NULL DEFAULT 0,     -- 1 = 추가 상품을 바꿔 배너·대표이미지를 다시 만들 때까지 전송 보류(재생성 ack 가 푼다)
    note          TEXT NOT NULL DEFAULT '',
    created_at    INTEGER NOT NULL DEFAULT 0,
    updated_at    INTEGER NOT NULL DEFAULT 0,
    UNIQUE (x_user, biz_id, item_no)
);
CREATE INDEX IF NOT EXISTS curation_biz_time
    ON curation_logs (x_user, biz_id, created_at DESC);
-- 마이박스 삭제 큐 — 앱에서 지운 항목. 피클이 스피드고에서 실제로 지운 뒤 ack 로 완료 처리한다.
CREATE TABLE IF NOT EXISTS curation_delete_queue (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    x_user       TEXT NOT NULL,
    biz_id       TEXT NOT NULL DEFAULT '',
    item_no      TEXT NOT NULL,
    dome_no      TEXT NOT NULL DEFAULT '',
    seller_id    TEXT NOT NULL DEFAULT '',
    seller_name  TEXT NOT NULL DEFAULT '',
    title        TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'pending',   -- pending | done | failed
    requested_at INTEGER NOT NULL DEFAULT 0,
    done_at      INTEGER NOT NULL DEFAULT 0,
    note         TEXT NOT NULL DEFAULT '',
    UNIQUE (x_user, biz_id, item_no)
);
CREATE INDEX IF NOT EXISTS curation_delete_status
    ON curation_delete_queue (x_user, status, requested_at);
-- 재생성 요청 — 전후 비교 [재생성] 이 쌓고, 피클이 GET api/curation/regen 으로 읽어 처리한 뒤 ack(지운다).
-- prompt: 링크는 HTML 원문의 고정 문구만 먹어서 상품번호·단계를 링크에 실을 수 없다
CREATE TABLE IF NOT EXISTS curation_regen (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    x_user     TEXT NOT NULL,
    biz_id     TEXT NOT NULL DEFAULT '',
    item_no    TEXT NOT NULL,
    part       TEXT NOT NULL,                      -- name | image | banner | thumb | all
    created_at INTEGER NOT NULL DEFAULT 0,
    UNIQUE (x_user, biz_id, item_no, part)
);
-- 자동 작업 설정 — 미니앱 DB 에만 둔다(피클이 «예약 등록» 요청을 받을 때·예약 실행 전에 읽는 값).
-- 진짜 값은 start_time·goal_sets·rest_min. mode·times·interval_min·per_run 은 옛 판 열(읽어서 환산만 한다).
CREATE TABLE IF NOT EXISTS loop_schedule (
    x_user       TEXT PRIMARY KEY,
    enabled      INTEGER NOT NULL DEFAULT 0,
    mode         TEXT NOT NULL DEFAULT 'daily',     -- 옛 판: daily | interval
    times        TEXT NOT NULL DEFAULT '["09:00","15:00"]',
    interval_min INTEGER NOT NULL DEFAULT 30,
    per_run      INTEGER NOT NULL DEFAULT 20,
    updated_at   INTEGER NOT NULL DEFAULT 0,
    start_time   TEXT NOT NULL DEFAULT '',          -- '' = 아직 새 값 없음(옛 times 로 환산)
    goal_sets    INTEGER NOT NULL DEFAULT 0,        -- 0 = 아직 새 값 없음
    rest_min     INTEGER NOT NULL DEFAULT -1,       -- -1 = 아직 새 값 없음
    precise      TEXT NOT NULL DEFAULT '',          -- 정밀 예약 {on,start_time,lots,rest,agreed} — 기본 예약과 따로 켠다
    booking      TEXT NOT NULL DEFAULT '',          -- 피클에 걸린 예약 {basic|precise: {at: 피클이 걸었다고 알린 시각, asked: 회원이 보낸 때(초), why: 못 건 까닭}}
    registered   TEXT NOT NULL DEFAULT ''           -- 옛 판이 [피클에 예약 등록]을 누르기만 해도 남기던 값 — 확인 창에서 취소했을 수 있어 믿지 않는다(_booking)
);
-- 세트 실행 기록 — 피클 AI 가 세트를 시작·끝낼 때 POST api/schedule/run 으로 남긴다(예약·수동 공통).
-- «오늘 몇 세트 했나»·«지금 도는 중인가»의 근거. catmad run_status 에는 «도는 중»이 없다.
CREATE TABLE IF NOT EXISTS schedule_runs (
    x_user     TEXT NOT NULL,
    run_id     TEXT NOT NULL,
    ymd        TEXT NOT NULL,                       -- 시작한 날(KST)
    started_at INTEGER NOT NULL DEFAULT 0,
    ended_at   INTEGER NOT NULL DEFAULT 0,          -- 0 = 아직 안 끝남
    beat_at    INTEGER NOT NULL DEFAULT 0,          -- 마지막 «진행 중» 알림
    stop_at    INTEGER NOT NULL DEFAULT 0,          -- 사용자가 [중단하기]를 누른 때(0 = 안 누름)
    clean      TEXT NOT NULL DEFAULT '',            -- 공간 확보: '' 신호 없음 · run · done · skip · fail
    failed     INTEGER NOT NULL DEFAULT 0,          -- 실패 신호가 온 상품 수
    done_items INTEGER NOT NULL DEFAULT -1,         -- 끝 보고의 저장 성공 수(-1 = 안 옴 · 0 = 헛돈 세트)
    supplier   TEXT NOT NULL DEFAULT '',
    items      INTEGER NOT NULL DEFAULT 0,          -- 이 세트가 받은 블록의 상품 수(0 = 모름 → 20)
    note       TEXT NOT NULL DEFAULT '',            -- 블록을 기다리는 동안의 한 줄(상품 목록 받는 중 3/12쪽)
    detail     TEXT NOT NULL DEFAULT '',            -- 세부 한 줄(이미지 7/16) — detail_step 이 지금 큰 단계일 때만 보인다
    detail_step TEXT NOT NULL DEFAULT '',
    results    TEXT NOT NULL DEFAULT '',            -- 완료 보고(queue/finish)에 온 상품별 결과 JSON {상품번호: [state, 사유 키, 원문]}
    warn       TEXT NOT NULL DEFAULT '',            -- 추가 상품 조회 경고 JSON {공급사: 문구} — 그 공급사가 성공하면 그 칸만 지운다
    nos        TEXT NOT NULL DEFAULT '',            -- 받은 블록의 상품번호 JSON 배열 — 신호가 없어도 카드로 보인다
    paid_at    INTEGER NOT NULL DEFAULT 0,          -- 세트권 결제가 확인된 때 = 상품명 단계 시작
    settled_at INTEGER NOT NULL DEFAULT 0,          -- 정산(sets/finish)이 끝난 때 — 화면이 세트권 잔액을 다시 읽는다
    news_at    INTEGER NOT NULL DEFAULT 0,          -- 마지막으로 일이 나아간 때(점유 연장·beat 는 뺀다)
    detail_at  INTEGER NOT NULL DEFAULT 0,          -- 밖(스크립트·AI)에서 온 세부 줄의 시각 — 서버가 쓴 줄이면 0
    engine     TEXT NOT NULL DEFAULT '',            -- 대표이미지를 무엇으로 만들었나 JSON {flow, own, unknown, why}
    skips      TEXT NOT NULL DEFAULT '',            -- 칸에서 작업하지 않는 상품 JSON {상품번호: 사유 키} — 서버가 뺀 것(already_sent·removed · nos 밖) + 추가 상품(gift · nos 안)
    key_notice TEXT NOT NULL DEFAULT '',            -- 본인 도매꾹 키가 없어 블록을 못 받은 세트의 등록 안내 JSON — 키가 확인되면 지운다
    PRIMARY KEY (x_user, run_id)
);
-- 상품마다 서버에 마지막으로 알린 전송 상태 — 지금 상태와 다르면 다음에 또 알린다(30일)
CREATE TABLE IF NOT EXISTS queue_state (
    x_user  TEXT NOT NULL,
    run_id  TEXT NOT NULL,
    item_no TEXT NOT NULL,
    ts      INTEGER NOT NULL,
    said    TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (x_user, run_id, item_no)
);
-- 대기열 블록에서 done 으로 끝낸 상품 — 마켓 전송이 확인되면 서버 장부에도 sent 로 올린다(성공하면 지운다)
CREATE TABLE IF NOT EXISTS queue_done (
    x_user  TEXT NOT NULL,
    run_id  TEXT NOT NULL,
    item_no TEXT NOT NULL,
    ts      INTEGER NOT NULL,
    sent    INTEGER NOT NULL DEFAULT 0,             -- 1 = 전송 확인됨 · 아직 서버에 못 알림
    part    INTEGER NOT NULL DEFAULT 0,             -- 일부 마켓만 성공: 1 = 아직 서버에 못 알림 · 2 = 알림(나머지까지 가면 sent 로 다시)
    PRIMARY KEY (x_user, run_id, item_no)
);
CREATE INDEX IF NOT EXISTS schedule_runs_day ON schedule_runs (x_user, ymd);
-- 맞춤설정 — 사람마다 따로 두고, 자동 루프가 도는 쪽(피클·뮤즈)이 읽어 가공에 쓴다.
-- use_flow(썸네일 엔진) · 상품명 byte·금칙어 · 상단 배너 테마·폰트·강조색. 값이 없으면 SETTINGS_DEFAULTS.
-- (app_settings 는 바로 아래) 정밀모드에서 고른 상품 하나씩 — 고른 추가 상품 · 만든 그림·영상 이름(nyangamo_precise.py)
CREATE TABLE IF NOT EXISTS pair_marks (          -- 메인 상품마다 골라 둔 짝(nyangamo_pairs.py)
    x_user  TEXT NOT NULL,
    kind    TEXT NOT NULL,
    item_no TEXT NOT NULL,
    doc     TEXT NOT NULL,
    at      INTEGER NOT NULL,
    PRIMARY KEY (x_user, kind, item_no)
);
CREATE TABLE IF NOT EXISTS pair_items (          -- 한 번 알아낸 출고지 — 짝 후보를 처음부터 거르는 데 쓴다(nyangamo_pairs.py)
    x_user  TEXT NOT NULL,
    item_no TEXT NOT NULL,
    area    TEXT NOT NULL,                       -- 출고지의 짧은 지문('' = 묶음배송 안 됨)
    off     INTEGER NOT NULL,                    -- 품절·내려감
    at      INTEGER NOT NULL,
    PRIMARY KEY (x_user, item_no)
);
CREATE TABLE IF NOT EXISTS item_ship (           -- 도매매가 알려 준 1개 주문 배송비(원) — 모르는 상품은 줄이 없다(nyangamo_gift.py)
    x_user  TEXT NOT NULL,
    item_no TEXT NOT NULL,
    ship    INTEGER NOT NULL,
    at      INTEGER NOT NULL,
    PRIMARY KEY (x_user, item_no)
);
CREATE TABLE IF NOT EXISTS precise_jobs (
    x_user     TEXT NOT NULL,
    item_no    TEXT NOT NULL,
    doc        TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (x_user, item_no)
);
CREATE TABLE IF NOT EXISTS app_settings (
    x_user         TEXT PRIMARY KEY,
    use_flow       INTEGER NOT NULL DEFAULT 1,
    updated_at     INTEGER NOT NULL DEFAULT 0,
    name_src_bytes INTEGER NOT NULL DEFAULT 50,
    name_out_bytes INTEGER NOT NULL DEFAULT 60,
    ban_filter     INTEGER NOT NULL DEFAULT 1,
    banner_style   TEXT NOT NULL DEFAULT 'ai_auto',
    banner_font    TEXT NOT NULL DEFAULT 'Pretendard',
    banner_color   TEXT NOT NULL DEFAULT 'auto',
    auto_send      INTEGER NOT NULL DEFAULT 0,
    gift_auto_send INTEGER NOT NULL DEFAULT 0,
    strip_supplier_top_banner INTEGER NOT NULL DEFAULT 1,
    gift_photo_size  TEXT NOT NULL DEFAULT 'large',
    gift_photo_pos   TEXT NOT NULL DEFAULT 'tr',
    gift_photo_theme TEXT NOT NULL DEFAULT 'basic',
    name_prompt_id   TEXT NOT NULL DEFAULT '',
    precise_rate     REAL NOT NULL DEFAULT 3.0,
    precise_add      INTEGER NOT NULL DEFAULT 1000,
    min_margin       INTEGER NOT NULL DEFAULT 25,
    margin_cap       INTEGER NOT NULL DEFAULT 200000,
    gift_pct         INTEGER NOT NULL DEFAULT 30,
    nyang_price      INTEGER NOT NULL DEFAULT 1,
    -- margin_set 0 = 최소 마진이 생기기 전부터 쓰던 회원, 아직 직접 저장하지 않음(settings_view 의 old_way)
    margin_set       INTEGER NOT NULL DEFAULT 1,
    nyang_asked      INTEGER NOT NULL DEFAULT 1       -- 0 = 권장가격이 생기기 전부터 쓰던 회원, 아직 묻지 않음
);
-- 상단 «작업 현황» 알약용 짧은 캐시 — 같은 사람의 잇단 폴링(10~15초)을
-- catmad.kr 한 번으로 접는다. 대기열 전체를 매번 주고받지 않으려고 만든 작은 표다.
CREATE TABLE IF NOT EXISTS activity_cache (
    x_user     TEXT PRIMARY KEY,
    payload    TEXT NOT NULL DEFAULT '{}',
    fetched_at INTEGER NOT NULL DEFAULT 0
);
-- 앱 운영 표시 — 첫 기동 자동 시드(seed) 를 한 번 심었는지 같은 작은 기록.
--   seed_done = 'existing' | 'seeded:<x_user>'  (값이 있으면 다시는 심지 않는다)
CREATE TABLE IF NOT EXISTS app_meta (
    k          TEXT PRIMARY KEY,
    v          TEXT NOT NULL DEFAULT '',
    updated_at INTEGER NOT NULL DEFAULT 0
);
-- 스피드고 처음 세팅 — 피클이 상태 스크립트 결과를 POST api/setup/report 로 올린 것(화이트리스트로
-- 다시 짠 값만) + 배수 설정(prefs). 키·비번·쿠키 원문은 담지 않는다.
CREATE TABLE IF NOT EXISTS speedgo_setup (
    x_user     TEXT NOT NULL,
    biz        TEXT NOT NULL DEFAULT 'default',
    state_json TEXT NOT NULL DEFAULT '',
    prefs_json TEXT NOT NULL DEFAULT '',
    contact_json TEXT NOT NULL DEFAULT '',          -- 대표 템플릿 연락처 {shop_name, as_phone, as_content}
    updated_at INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (x_user, biz)
);
-- 처음 쓰는 사람 안내(api/next) — 데이터로 알 수 없는 것만 {began, ack[], set_ok, done} · since = 계정을 바꾼 때(그 앞의 기록은 안 센다)
CREATE TABLE IF NOT EXISTS start_guide (
    x_user     TEXT PRIMARY KEY,
    state_json TEXT NOT NULL DEFAULT '',
    updated_at INTEGER NOT NULL DEFAULT 0
);
-- 공간 확보(세트 전 안 팔린 상품 삭제) — 계획·켜짐·확인·마지막 결과·등록 수. 'default' = 지금 사업자, 'id:<도매매 아이디>' = 다른 사업자로 바꾸며 치워 둔 것
CREATE TABLE IF NOT EXISTS cleanup_plan (
    x_user          TEXT NOT NULL,
    biz             TEXT NOT NULL DEFAULT 'default',
    plan_json       TEXT NOT NULL DEFAULT '',
    enabled         INTEGER NOT NULL DEFAULT 0,      -- «세트 전 삭제» 스위치(on 은 SQL 예약어라 이름만 다르다)
    confirmed       INTEGER NOT NULL DEFAULT 0,      -- 사용자가 미리보기를 보고 [이대로 지우기 시작]
    last_json       TEXT NOT NULL DEFAULT '',
    registered_json TEXT NOT NULL DEFAULT '',
    limits_json     TEXT NOT NULL DEFAULT '',        -- 마켓이 막아서 알게 된 «실제 한도» {마켓: {n, since, full}}
    updated_at      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (x_user, biz)
);
-- 가공 진행 라이브 — 작은 신호(공정·상품번호·짧은 이름·상대경로 썸네일)만. 사람마다 최근 LIVE_KEEP 건.
-- 피클 신호(POST api/live) + curation/log(완료)·schedule/run(세트 시작·끝)이 자동으로 남긴다.
CREATE TABLE IF NOT EXISTS live_signals (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    x_user       TEXT NOT NULL,
    ts           INTEGER NOT NULL DEFAULT 0,
    stage        TEXT NOT NULL,
    item_no      TEXT NOT NULL DEFAULT '',
    title        TEXT NOT NULL DEFAULT '',
    before_title TEXT NOT NULL DEFAULT '',
    after_title  TEXT NOT NULL DEFAULT '',
    thumb        TEXT NOT NULL DEFAULT '',
    after_thumb  TEXT NOT NULL DEFAULT '',
    state        TEXT NOT NULL DEFAULT ''           -- 'fail' = 이 공정에서 실패
);
CREATE INDEX IF NOT EXISTS live_signals_user ON live_signals (x_user, id);
"""

app = Flask(__name__)

# 응답은 UTF-8 그대로 내보낸다(기본값은 한글을 \uXXXX 로 부풀려 바이트를 두 배로 만든다).
# 미니앱 응답 한도가 192KB 라 한글 대기열·상품 목록에서 이 차이가 실제로 갈린다.
try:
    app.json.ensure_ascii = False
except AttributeError:                     # Flask 2.1 이하 — 그대로 둔다
    pass


# --------------------------------------------------------------------------
# 작은 도구들
# --------------------------------------------------------------------------
def now():
    return int(time.time())


def today_kst():
    return datetime.now(KST).strftime("%Y-%m-%d")


WORKDAY_CUTOFF_HOUR = 4     # ⛔ 자정으로 바꾸지 말 것 — 피클 하루 한도가 KST 04:00 에 초기화된다


def workday_kst(ts=None):
    """작업일(KST 04:00 경계) — 00:00~03:59 는 전날로 센다. 오늘 세트·진행 카드가 같은 날을 본다."""
    base = datetime.fromtimestamp(ts, KST) if ts is not None else datetime.now(KST)
    return (base - timedelta(hours=WORKDAY_CUTOFF_HOUR)).strftime("%Y-%m-%d")


def _epoch(value):
    """ISO 문자열·에폭(초/밀리초) 가리지 않고 유닉스 초로. 해석 불가면 0."""
    if value is None or value == "" or isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        v = int(value)
        return v // 1000 if v > 10 ** 11 else v
    s = str(value).strip()
    if not s:
        return 0
    try:
        v = int(float(s))
        return v // 1000 if v > 10 ** 11 else v
    except ValueError:
        pass
    iso = s.replace("Z", "+00:00")
    dt = None
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(s, fmt)
                break
            except ValueError:
                continue
    if dt is None:
        return 0
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)
    return int(dt.timestamp())


def _text(value, limit=200):
    if value is None:
        return ""
    return str(value)[:limit]


def _num(value):
    try:
        if isinstance(value, bool):
            return None
        return int(value)
    except (TypeError, ValueError):
        try:
            return float(value)
        except (TypeError, ValueError):
            return None


def _days_num(value):
    """출고일 — 소수(0.2·0.4·0.5)를 그대로 살린다.

    _num 은 int() 를 먼저 보므로 float 0.4 가 0 으로 잘린다. 출고일은 소수가 뜻이 있어
    따로 둔다(실서버가 0.4·0.5 를 내려 준다).
    """
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        days = float(value.strip() if isinstance(value, str) else value)
    except (TypeError, ValueError, AttributeError):
        return None
    if days != days or days in (float("inf"), float("-inf")):      # NaN·inf 방어
        return None
    return round(days, 2)


def _points_value(value):
    """포인트를 손대지 않고 보관한다(소수 둘째 자리까지). 정수는 정수로."""
    if value is None or value == "" or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value
    try:
        text = str(value).strip().replace(",", "")
        number = float(text)
    except (TypeError, ValueError):
        return None
    return int(number) if number.is_integer() else number


def _json(raw):
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return None


def _scrub(value):
    """본문 계열 키를 재귀적으로 제거한다(없어야 하지만 마지막 방어선)."""
    if isinstance(value, dict):
        return {k: _scrub(v) for k, v in value.items()
                if str(k).lower() not in ("content", "content_preview", "body", "prompt_text", "text")}
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    return value


# --------------------------------------------------------------------------
# 플랫폼 어댑터 — 피클(Pickle) / 뮤즈(Muse) / 일반 웹
# --------------------------------------------------------------------------
# NYANGAMO_PLATFORM=auto | pickle | muse | web  (기본 auto)
#
# 보안 규칙(어기면 남의 데이터가 보인다)
# - 피클: 신원은 X-User 하나뿐이다. 뮤즈 헤더·Bearer·쿠키·기본 사용자로 절대 대신하지 않고,
#   X-User 가 없으면 신원 없음(개인 라우트는 지금처럼 400 NO_USER). 피클 호스트는 앱이 붙인
#   X-User 를 지우거나 바꿀 수 없으므로 이 규칙이 곧 격리다.
# - 뮤즈/웹: X-User 를 무시하고 그 플랫폼의 세션에서 신원을 만든다. 그래야 뮤즈/웹 쪽에서
#   X-User 를 임의로 보내 다른 사람(피클 사용자)의 데이터에 닿을 수 없다.
# - 저장 키는 플랫폼 접두어를 붙인다(muse:, web:). 피클 키는 지금까지 쓴 값 그대로라
#   기존 데이터가 그대로 살아 있다.
# - auto 는 X-User(피클)와 X-Muse-User(뮤즈)만 플랫폼 표시로 본다. Bearer·쿠키는 피클 호스트도
#   붙일 수 있어 auto 에서 웹으로 단정하지 않는다(오탐이 격리를 흔든다). 뮤즈/웹에서 Bearer·쿠키로
#   신원을 만들려면 NYANGAMO_PLATFORM 을 muse 또는 web 으로 명시한다.
PLATFORM_MODES = ("auto", "pickle", "muse", "web")
USER_KEY_LIMIT = 128
MUSE_USER_HEADER = "X-Muse-User"
SESSION_COOKIES = ("muse_user", "muse_session", "session", "sessionid")
DEFAULT_USER_ENV = "NYANGAMO_DEFAULT_USER"


def platform_mode():
    """설정된 플랫폼 모드. 모르는 값은 auto 로 본다."""
    raw = (os.environ.get("NYANGAMO_PLATFORM") or "auto").strip().lower()
    return raw if raw in PLATFORM_MODES else "auto"


def _digest(value):
    """세션 토큰·쿠키를 그대로 저장 키로 쓰지 않게 짧은 지문으로."""
    return hashlib.sha256(value.encode("utf-8", "ignore")).hexdigest()[:32]


def _bearer(req):
    raw = (req.headers.get("Authorization") or "").strip()
    parts = raw.split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return ""


def _session_cookie(req):
    for name in SESSION_COOKIES:
        try:
            value = (req.cookies.get(name) or "").strip()
        except Exception:            # 쿠키 헤더가 깨져도 요청을 죽이지 않는다
            value = ""
        if value:
            return name, value
    return "", ""


def resolve_platform_context(req=None):
    """요청 하나를 {platform, user_key, source, mode} 로 해석한다.

    user_key 가 비면 "신원 없음"이다(피클에서 X-User 가 안 왔을 때와 같은 상태).
    """
    req = req if req is not None else request
    mode = platform_mode()
    x_user = (req.headers.get("X-User") or "").strip()[:USER_KEY_LIMIT]
    muse_user = (req.headers.get(MUSE_USER_HEADER) or "").strip()[:USER_KEY_LIMIT]

    if mode == "auto":
        # X-User 가 오면 피클로 확정(기존 격리 규칙 우선). 그게 아니면 X-Muse-User 로 뮤즈 판정.
        if muse_user and not x_user:
            platform = "muse"
        else:
            platform = "pickle"
    else:
        platform = mode

    if platform == "pickle":
        return {"platform": "pickle", "user_key": x_user, "source": "x-user" if x_user else "", "mode": mode}

    prefix = "muse:" if platform == "muse" else "web:"
    if platform == "muse" and muse_user:
        return {"platform": platform, "user_key": prefix + muse_user, "source": "x-muse-user", "mode": mode}

    bearer = _bearer(req)
    if bearer:
        return {"platform": platform, "user_key": prefix + "tok:" + _digest(bearer), "source": "bearer", "mode": mode}

    cookie_name, cookie_value = _session_cookie(req)
    if cookie_value:
        return {"platform": platform,
                "user_key": prefix + "sess:" + _digest(cookie_name + "=" + cookie_value),
                "source": "cookie", "mode": mode}

    default_user = (os.environ.get(DEFAULT_USER_ENV) or "").strip()[:USER_KEY_LIMIT]
    if default_user:            # 로컬에서 한 명으로 돌려 볼 때
        return {"platform": platform, "user_key": prefix + "local:" + default_user,
                "source": "default-user", "mode": mode}

    return {"platform": platform, "user_key": "", "source": "", "mode": mode}


def platform_context():
    """한 요청 안에서 한 번만 해석한다."""
    ctx = getattr(g, "_nyangamo_ctx", None)
    if ctx is None:
        ctx = resolve_platform_context(request)
        g._nyangamo_ctx = ctx
    return ctx


def platform_name():
    return platform_context()["platform"]


# --------------------------------------------------------------------------
# 저장소
# --------------------------------------------------------------------------
def data_base():
    """DATA_DIR 우선. 없으면 기존 ./.data 를 그대로 쓰고, 그것도 없으면 ./data."""
    raw = (os.environ.get("DATA_DIR") or "").strip()
    if raw:
        return raw
    here = os.path.dirname(os.path.abspath(__file__))
    legacy = os.path.join(here, ".data")      # 예전 로컬 실행이 남긴 자리(데이터 보존)
    if os.path.isdir(legacy):
        return legacy
    return os.path.join(here, "data")


def db_path():
    base = data_base()
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "nyangamo.db")


def db():
    conn = sqlite3.connect(db_path(), timeout=5)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    migrate(conn)
    return conn


_MIGRATED = set()       # 이미 맞춘 DB 경로 — 프로세스마다 한 번만 본다


def migrate(conn):
    """예전에 만들어진 DB 에 새 열을 더한다(이미 있으면 그대로).

    CREATE TABLE IF NOT EXISTS 는 기존 표의 열을 바꾸지 않으므로, 앱을 계속 쓰던
    기기에서도 새 열이 생기도록 여기서 한 번 맞춘다.
    """
    path = db_path()
    if path in _MIGRATED:
        return
    cols = [row["name"] for row in conn.execute("PRAGMA table_info(curation_logs)").fetchall()]
    added = False
    if "gift_source" in cols:            # 옛 «전송 뒤 추가 상품 반영» 칸 — AI 고르기로 바뀌며 이름·뜻을 옮긴다
        conn.execute("ALTER TABLE curation_logs RENAME COLUMN gift_source TO gift_item_no")
        conn.execute("ALTER TABLE curation_logs RENAME COLUMN gift_note TO gift_why")
        conn.execute("UPDATE curation_logs SET gift_item_no='', gift_why=''")
        cols = [row["name"] for row in conn.execute("PRAGMA table_info(curation_logs)").fetchall()]
        added = True
    for name, ddl in (("sent", "INTEGER NOT NULL DEFAULT 0"),
                      ("seller_name", "TEXT NOT NULL DEFAULT ''"),
                      ("dome_no", "TEXT NOT NULL DEFAULT ''"),
                      ("crop_image", "TEXT NOT NULL DEFAULT ''"),
                      ("banner_color", "TEXT NOT NULL DEFAULT ''"),
                      ("brand", "TEXT NOT NULL DEFAULT ''"),
                      ("ss_cate_code", "TEXT NOT NULL DEFAULT ''"),
                      ("send_state", "TEXT NOT NULL DEFAULT ''"),
                      ("send_note", "TEXT NOT NULL DEFAULT ''"),
                      ("send_queued_at", "INTEGER NOT NULL DEFAULT 0"),
                      ("gift_item_no", "TEXT NOT NULL DEFAULT ''"),
                      ("gift_price", "INTEGER"),
                      ("gift_thumb", "TEXT NOT NULL DEFAULT ''"),
                      ("gift_why", "TEXT NOT NULL DEFAULT ''"),
                      ("gift_opt_code", "TEXT NOT NULL DEFAULT ''"),
                      ("gift_opt_name", "TEXT NOT NULL DEFAULT ''"),
                      ("gift_opt_count", "INTEGER NOT NULL DEFAULT 0"),
                      ("banner_wait", "INTEGER NOT NULL DEFAULT 0"),
                      ("price_step", "TEXT NOT NULL DEFAULT ''"),
                      ("sent_markets", "TEXT NOT NULL DEFAULT ''"),
                      ("send_markets", "TEXT NOT NULL DEFAULT ''"),
                      ("sent_at", "INTEGER NOT NULL DEFAULT 0"),
                      ("market_notes", "TEXT NOT NULL DEFAULT ''"),
                      ("send_act_at", "INTEGER NOT NULL DEFAULT 0"),
                      ("archived", "INTEGER NOT NULL DEFAULT 0")):
        if name not in cols:
            conn.execute("ALTER TABLE curation_logs ADD COLUMN %s %s" % (name, ddl))
            added = True
    user_cols = [row["name"] for row in conn.execute("PRAGMA table_info(user_state)").fetchall()]
    if user_cols and "send_from" not in user_cols:
        conn.execute("ALTER TABLE user_state ADD COLUMN send_from INTEGER NOT NULL DEFAULT 0")
        added = True
    if added:
        conn.commit()
    sched_cols = [row["name"] for row in conn.execute("PRAGMA table_info(loop_schedule)").fetchall()]
    for name, ddl in (("start_time", "TEXT NOT NULL DEFAULT ''"),
                      ("goal_sets", "INTEGER NOT NULL DEFAULT 0"),
                      ("rest_min", "INTEGER NOT NULL DEFAULT -1"),
                      ("registered", "TEXT NOT NULL DEFAULT ''"),
                      ("precise", "TEXT NOT NULL DEFAULT ''"),
                      ("booking", "TEXT NOT NULL DEFAULT ''")):
        if sched_cols and name not in sched_cols:
            conn.execute("ALTER TABLE loop_schedule ADD COLUMN %s %s" % (name, ddl))
            conn.commit()
    set_cols = [row["name"] for row in conn.execute("PRAGMA table_info(app_settings)").fetchall()]
    for name, ddl in (("name_src_bytes", "INTEGER NOT NULL DEFAULT 50"),
                      ("name_out_bytes", "INTEGER NOT NULL DEFAULT 60"),
                      ("ban_filter", "INTEGER NOT NULL DEFAULT 1"),
                      ("banner_style", "TEXT NOT NULL DEFAULT 'ai_auto'"),
                      ("banner_font", "TEXT NOT NULL DEFAULT 'Pretendard'"),
                      ("banner_color", "TEXT NOT NULL DEFAULT 'auto'"),
                      ("auto_send", "INTEGER NOT NULL DEFAULT 0"),
                      ("gift_auto_send", "INTEGER NOT NULL DEFAULT 0"),
                      ("strip_supplier_top_banner", "INTEGER NOT NULL DEFAULT 1"),
                      ("gift_photo_size", "TEXT NOT NULL DEFAULT 'large'"),
                      ("gift_photo_pos", "TEXT NOT NULL DEFAULT 'tr'"),
                      ("gift_photo_theme", "TEXT NOT NULL DEFAULT 'basic'"),
                      ("name_prompt_id", "TEXT NOT NULL DEFAULT ''"),
                      ("precise_rate", "REAL NOT NULL DEFAULT 3.0"),
                      ("precise_add", "INTEGER NOT NULL DEFAULT 1000"),
                      ("min_margin", "INTEGER NOT NULL DEFAULT 20"),
                      ("nyang_price", "INTEGER NOT NULL DEFAULT 0"),
                      ("margin_cap", "INTEGER NOT NULL DEFAULT 200000"),
                      ("gift_pct", "INTEGER NOT NULL DEFAULT 30"),
                      ("margin_set", "INTEGER NOT NULL DEFAULT 0"),
                      ("nyang_asked", "INTEGER NOT NULL DEFAULT 0")):
        if set_cols and name not in set_cols:
            conn.execute("ALTER TABLE app_settings ADD COLUMN %s %s" % (name, ddl))
            conn.commit()
            if name == "nyang_asked":        # 설정을 한 번도 저장하지 않은 기존 회원도 물어본 뒤에 켠다 — updated_at 0 은 «저장한 적 없음» 그대로
                conn.execute("INSERT OR IGNORE INTO app_settings(x_user, min_margin, nyang_price, nyang_asked) SELECT x_user, 25, 0, 0 FROM user_state")
                conn.commit()
    if set_cols:
        for old, new in BANNER_STYLE_OLD.items():
            conn.execute("UPDATE app_settings SET banner_style=? WHERE banner_style=?", (new, old))
        # 강조색 «자동(AI)»이 새 기본 — 옛 기본색 그대로인 사람만 한 번 옮긴다(직접 고른 색은 그대로)
        if conn.execute("SELECT 1 FROM app_meta WHERE k='banner_color_auto'").fetchone() is None:
            conn.execute("UPDATE app_settings SET banner_color='auto' WHERE banner_color='#00A8C6'")
            conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES('banner_color_auto', 'done', ?)", (now(),))
        conn.commit()
    setup_cols = [row["name"] for row in conn.execute("PRAGMA table_info(speedgo_setup)").fetchall()]
    if setup_cols and "contact_json" not in setup_cols:
        conn.execute("ALTER TABLE speedgo_setup ADD COLUMN contact_json TEXT NOT NULL DEFAULT ''")
        conn.commit()
    clean_cols = [row["name"] for row in conn.execute("PRAGMA table_info(cleanup_plan)").fetchall()]
    if clean_cols and "limits_json" not in clean_cols:
        conn.execute("ALTER TABLE cleanup_plan ADD COLUMN limits_json TEXT NOT NULL DEFAULT ''")
        conn.commit()
    run_cols = [row["name"] for row in conn.execute("PRAGMA table_info(schedule_runs)").fetchall()]
    for name, ddl in (("beat_at", "INTEGER NOT NULL DEFAULT 0"), ("stop_at", "INTEGER NOT NULL DEFAULT 0"),
                      ("clean", "TEXT NOT NULL DEFAULT ''"), ("failed", "INTEGER NOT NULL DEFAULT 0"),
                      ("done_items", "INTEGER NOT NULL DEFAULT -1"), ("supplier", "TEXT NOT NULL DEFAULT ''"),
                      ("items", "INTEGER NOT NULL DEFAULT 0"), ("note", "TEXT NOT NULL DEFAULT ''"),
                      ("detail", "TEXT NOT NULL DEFAULT ''"), ("detail_step", "TEXT NOT NULL DEFAULT ''"),
                      ("results", "TEXT NOT NULL DEFAULT ''"), ("warn", "TEXT NOT NULL DEFAULT ''"),
                      ("nos", "TEXT NOT NULL DEFAULT ''"), ("paid_at", "INTEGER NOT NULL DEFAULT 0"), ("settled_at", "INTEGER NOT NULL DEFAULT 0"),
                      ("news_at", "INTEGER NOT NULL DEFAULT 0"), ("detail_at", "INTEGER NOT NULL DEFAULT 0"),
                      ("engine", "TEXT NOT NULL DEFAULT ''"), ("skips", "TEXT NOT NULL DEFAULT ''"), ("key_notice", "TEXT NOT NULL DEFAULT ''")):
        if run_cols and name not in run_cols:
            conn.execute("ALTER TABLE schedule_runs ADD COLUMN %s %s" % (name, ddl))
    if "part" not in [row["name"] for row in conn.execute("PRAGMA table_info(queue_done)").fetchall()]:
        conn.execute("ALTER TABLE queue_done ADD COLUMN part INTEGER NOT NULL DEFAULT 0")
        conn.commit()
    live_cols = [row["name"] for row in conn.execute("PRAGMA table_info(live_signals)").fetchall()]
    if live_cols and "state" not in live_cols:
        conn.execute("ALTER TABLE live_signals ADD COLUMN state TEXT NOT NULL DEFAULT ''")
        conn.commit()
    if "sent" not in cols:
        # 이미 쌓인 행의 전송 상태를 market_status 로 한 번 계산해 둔다
        rows = conn.execute("SELECT id, market_status FROM curation_logs").fetchall()
        for row in rows:
            if is_sent_status(row["market_status"]):
                conn.execute("UPDATE curation_logs SET sent=1 WHERE id=?", (row["id"],))
        conn.commit()
    _MIGRATED.add(path)


def user_key():
    """이 요청의 사용자 키 — 피클이면 X-User, 뮤즈/웹이면 플랫폼 세션에서 만든 키."""
    key = platform_context()["user_key"]
    if key:
        _seed_for_first_use(key)       # 빈 DB 로 처음 쓰는 사람에게 시드 1회(이미 심었으면 한 줄 보고 끝)
    return key


def get_user(conn, x_user):
    return conn.execute("SELECT * FROM user_state WHERE x_user=?", (x_user,)).fetchone()


def ensure_user(conn, x_user):
    row = get_user(conn, x_user)
    if row is None:
        ts = now()
        conn.execute(
            "INSERT INTO user_state(x_user, created_at, updated_at) VALUES(?,?,?)",
            (x_user, ts, ts),
        )
        conn.commit()
        row = get_user(conn, x_user)
    return row


def drop_cache(conn, x_user, drop_ent=False):
    """그 사용자의 캐시(목록·현황·본문 계열)를 즉시 버린다."""
    conn.execute("DELETE FROM prompts_cache WHERE x_user=?", (x_user,))
    conn.execute("DELETE FROM runs_cache WHERE x_user=?", (x_user,))
    if drop_ent:
        conn.execute("DELETE FROM ent_cache WHERE x_user=?", (x_user,))
    conn.commit()


def drop_account(conn, x_user):
    """연결을 끊거나 새로 이을 때 — 앞 계정에서 받아 둔 목록이 다음 계정 화면에 섞이지 않게 모두 버린다."""
    for table in ("biz_cache", "sourcing_cache", "gift_cache", "activity_cache"):
        conn.execute("DELETE FROM %s WHERE x_user=?" % table, (x_user,))
    _sets_cache.pop(x_user, None)
    _thumb_prompt_cache.pop(x_user, None)
    conn.executemany("DELETE FROM app_meta WHERE k=?", [(k + x_user,) for k in ("keypull:", "okey:", "okey_done:", "biz_main:", "setup_park:")])
    conn.execute("DELETE FROM app_meta WHERE k IN (?,?,?,?)", ("biz_wait:" + x_user, "domeme:" + x_user, "send_park:" + x_user, "biz_logins:" + x_user))       # 사업자는 다음 점검·세트 시작 때 다시 맞춘다
    drop_cache(conn, x_user, drop_ent=True)


def note_account(conn, x_user, user):
    """냥허브 계정이 바뀌었으면 «처음 세팅» 단계와 스피드고 점검 결과를 처음부터 다시 센다(가공 기록·연락처·배수는 그대로)."""
    key, account = "account:" + x_user, _text((user or {}).get("id"), 64)
    prev = conn.execute("SELECT v FROM app_meta WHERE k=?", (key,)).fetchone()
    if not account or (prev and prev["v"] == account):
        return
    conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", (key, account, now()))
    if prev:
        conn.execute("INSERT OR REPLACE INTO start_guide(x_user, state_json, updated_at) VALUES(?,?,?)",
                     (x_user, json.dumps({"began": now(), "since": now()}), now()))
        conn.execute("UPDATE speedgo_setup SET state_json='' WHERE x_user=?", (x_user,))


def read_ent(conn, x_user):
    row = conn.execute("SELECT payload FROM ent_cache WHERE x_user=?", (x_user,)).fetchone()
    return _json(row["payload"]) if row else None


def save_entitlement(conn, x_user, ent):
    """권한(entitlement — 세트권 전환 뒤엔 늘 valid) 저장. rev 가 바뀌면 그 사용자 캐시 전량 폐기."""
    if not isinstance(ent, dict) or not ent:
        return None
    rev = "" if ent.get("rev") is None else str(ent.get("rev"))
    prev = conn.execute("SELECT rev FROM ent_cache WHERE x_user=?", (x_user,)).fetchone()
    if prev is not None:
        prev_rev = str(prev["rev"] or "")
        if rev and prev_rev and rev != prev_rev:
            drop_cache(conn, x_user, drop_ent=False)
    payload = {
        "valid": bool(ent.get("valid")),
        "plan": _text(ent.get("plan") or ("trial" if ent.get("valid") else "revoked"), 16),
        "expires_at": ent.get("expires_at"),
        "cache_until": ent.get("cache_until"),
        "rev": ent.get("rev"),
    }
    conn.execute(
        "INSERT OR REPLACE INTO ent_cache(x_user, payload, rev, cache_until, fetched_at) VALUES(?,?,?,?,?)",
        (x_user, json.dumps(payload, ensure_ascii=False), rev,
         _epoch(ent.get("cache_until")), now()),
    )
    conn.commit()
    return payload


def ent_view(ent):
    if not isinstance(ent, dict) or not ent:
        return None
    plan = _text(ent.get("plan") or "trial", 16)
    if not ent.get("valid"):
        plan = "revoked"
    expires_at = ent.get("expires_at")
    exp = _epoch(expires_at)
    days_left = max(0, int(math.ceil((exp - now()) / 86400.0))) if exp else None
    return {
        "valid": bool(ent.get("valid")),
        "plan": plan,
        "expires_at": expires_at,
        "days_left": days_left,
        "rev": ent.get("rev"),
        "cache_until": ent.get("cache_until"),
    }


# --------------------------------------------------------------------------
# catmad.kr 호출
# --------------------------------------------------------------------------
def _named_not_found(resp):
    """404 라도 서버가 «그 세트·초대 코드·카드 없음»(SET_NOT_FOUND · SALE_CARD_NONE 등)을 JSON 으로 답했으면 엔드포인트 없음이 아니다."""
    try:
        data = resp.json()
    except ValueError:
        return False
    return isinstance(data, dict) and str(data.get("code") or "").endswith(("_NOT_FOUND", "_NONE"))


def upstream(action, payload=None, token=None, deadline=None, read_timeout=None):
    """POST pickle-api.php. 본문·토큰은 절대 로그에 남기지 않는다."""
    body = {"action": action, "v": API_V}
    if isinstance(payload, dict):
        body.update(payload)
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["X-Pickle-Token"] = token
    read_t = read_timeout or READ_TIMEOUT
    if deadline:
        read_t = max(0.8, min(read_t, deadline - time.time()))
    try:
        resp = requests.post(API_BASE, json=body, headers=headers,
                             timeout=(CONNECT_TIMEOUT, read_t), allow_redirects=False)      # 토큰이 다른 곳으로 넘어가지 않게
    except requests.exceptions.RequestException:
        return {"success": False, "code": "NETWORK_ERROR",
                "error": "catmad.kr 에 연결하지 못했습니다.", "_transport": True}
    status = resp.status_code
    if status == 404 and not _named_not_found(resp):
        return {"success": False, "code": "ENDPOINT_MISSING",
                "error": "pickle-api.php 가 아직 서버에 없습니다.", "_transport": True, "_http": 404}
    try:
        data = resp.json() if not 300 <= status < 400 else None
    except ValueError:
        return {"success": False, "code": "BAD_RESPONSE",
                "error": "서버 응답을 읽지 못했습니다.", "_http": status}
    if not isinstance(data, dict):
        return {"success": False, "code": "BAD_RESPONSE",
                "error": "서버 응답 형식이 예상과 다릅니다.", "_http": status}
    if "success" not in data:
        data["success"] = bool(resp.ok) and not data.get("code")
    if not data.get("success"):
        data.setdefault("code", "HTTP_%d" % status)
        data.setdefault("error", "요청이 처리되지 않았습니다.")
    data["_http"] = status
    return data


def _health_cached(conn):
    """저장된 health 와 그 나이(초). 없으면 (None, None)."""
    row = conn.execute("SELECT payload, fetched_at FROM global_cache WHERE k='health'").fetchone()
    if row is None:
        return None, None
    cached = _json(row["payload"])
    if not isinstance(cached, dict):
        return None, None
    return cached, now() - int(row["fetched_at"] or 0)


def _health_state(res):
    """health 응답 → 저장·화면용 상태. 서버가 없으면 미배포 상태로 접는다."""
    if res.get("success"):
        raw_features = res.get("features") if isinstance(res.get("features"), dict) else {}
        features = {k: bool(raw_features.get(k)) for k in DEFAULT_FEATURES}
        for k, v in raw_features.items():
            if k not in features:
                features[_text(k, 32)] = bool(v)
        return {
            "server_deployed": True,
            "features": features,
            "limits": res.get("limits") if isinstance(res.get("limits"), dict) else {},
            "reason": None,
        }
    code = str(res.get("code") or "")
    reason = ("endpoint_missing" if code == "ENDPOINT_MISSING"
              else "network" if code in ("NETWORK_ERROR", "BAD_RESPONSE")
              else (code.lower() or "unknown"))
    return {"server_deployed": False, "features": dict(DEFAULT_FEATURES),
            "limits": {}, "reason": reason}


def save_health(conn, state):
    conn.execute("INSERT OR REPLACE INTO global_cache(k, payload, fetched_at) VALUES('health',?,?)",
                 (json.dumps(state, ensure_ascii=False), now()))
    conn.commit()
    return state


def health_state(conn, force=False, stale_ok=False):
    """health 한 벌. stale_ok 이면 조금 늙은 캐시로도 답한다(화면을 세우지 않는다)."""
    cached, age = _health_cached(conn)
    if cached is not None and not force:
        if age < HEALTH_TTL:
            return cached
        if stale_ok and age < HEALTH_STALE_MAX:
            return cached
    res = upstream("health", deadline=time.time() + 3.5)
    return save_health(conn, _health_state(res))


def parallel_upstream(calls, token=None, deadline=None):
    """여러 action 을 동시에 부른다 — 업스트림 HTTP 만 스레드에서.

    SQLite 연결은 스레드 사이에서 공유하면 안 되므로 저장은 부르는 쪽(메인 스레드)이 한다.
    실패·시간 초과는 그 action 만 실패한 것으로 접고 나머지는 그대로 쓴다.
    """
    if not calls:
        return {}
    out = {}
    with ThreadPoolExecutor(max_workers=min(4, len(calls))) as pool:
        futures = [(name, pool.submit(upstream, action, payload, token, deadline))
                   for name, (action, payload) in calls.items()]
        for name, fut in futures:
            try:
                out[name] = fut.result(timeout=max(0.5, (deadline or time.time()) - time.time() + 1.0))
            except Exception:
                out[name] = {"success": False, "code": "NETWORK_ERROR",
                             "error": "catmad.kr 에 연결하지 못했습니다.", "_transport": True}
    return out


def note_auth_failure(conn, x_user, res):
    """401/403 계열이면 그 사용자 캐시 즉시 삭제. 토큰 만료면 토큰도 지운다."""
    code = str(res.get("code") or "")
    if code in CACHE_DROP_CODES:
        drop_cache(conn, x_user)
    if code in SIGNOUT_CODES:
        conn.execute(
            "UPDATE user_state SET app_token=NULL, token_id=NULL, user_json=NULL, device_json=NULL,"
            " whoami_at=0, auth_error=?, updated_at=? WHERE x_user=?",
            (_text(res.get("error") or "로그인이 만료되었습니다. 다시 연결해 주세요.", 200), now(), x_user),
        )
        drop_cache(conn, x_user, drop_ent=True)
        conn.commit()
        return True
    conn.commit()
    return False


# --------------------------------------------------------------------------
# 응답 화이트리스트 — 본문·내부 필드가 새지 않게
# --------------------------------------------------------------------------
def prompt_view(item):
    if not isinstance(item, dict):
        return None
    price = item.get("price") if isinstance(item.get("price"), dict) else {}
    owned = item.get("owned") if isinstance(item.get("owned"), dict) else None
    return {
        "id": _text(item.get("id"), 64),
        "title": _text(item.get("title"), 200),
        "description": _text(item.get("description"), 400),
        "category": _text(item.get("category"), 40),
        "thumbnail_icon": _text(item.get("thumbnail_icon"), 16),
        "price": {"base": _num(price.get("base")), "current": _num(price.get("current"))},
        "buyer_count": _num(item.get("buyer_count")),
        "max_buyers": _num(item.get("max_buyers")),
        "sold_out": bool(item.get("sold_out")),
        "updated_at": _text(item.get("updated_at"), 40),
        "owned": None if owned is None else {
            "type": _text(owned.get("type"), 20),
            "expires_at": _text(owned.get("expires_at"), 40),
            "needs_update": bool(owned.get("needs_update")),
        },
        "accessible": True if item.get("accessible") is None else bool(item.get("accessible")),
    }


def owned_view(owned):
    if isinstance(owned, dict):
        return {
            "type": _text(owned.get("type"), 20),
            "expires_at": _text(owned.get("expires_at"), 40),
            "needs_update": bool(owned.get("needs_update")),
        }
    return owned


def runs_view(payload):
    if not isinstance(payload, dict):
        return None
    runs = []
    for row in (payload.get("runs") or []):
        if not isinstance(row, dict):
            continue
        runs.append({
            "run_id": _text(row.get("run_id"), 40),
            "prompt_id": _text(row.get("prompt_id"), 64),
            "sets": _num(row.get("sets")) or 0,
            "done": _num(row.get("done")) or 0,
            "ban_hit": _num(row.get("ban_hit")) or 0,
            "failed": _num(row.get("failed")) or 0,
            "updated_at": _text(row.get("updated_at"), 40),
        })
    totals = payload.get("totals") if isinstance(payload.get("totals"), dict) else {}
    totals_out = {
        "done": int(_num(totals.get("done")) or 0),
        "ban_hit": int(_num(totals.get("ban_hit")) or 0),
        "failed": int(_num(totals.get("failed")) or 0),
        "sets": int(_num(totals.get("sets")) or 0),
    }
    if not totals:
        totals_out = {
            "done": sum(r["done"] for r in runs),
            "ban_hit": sum(r["ban_hit"] for r in runs),
            "failed": sum(r["failed"] for r in runs),
            "sets": sum(int(r["sets"] or 0) for r in runs),
        }
    return {
        "date": _text(payload.get("date") or workday_kst(), 10),
        "runs": runs,
        "totals": totals_out,
        "fetched_at": now(),
    }


def user_view(raw):
    data = _scrub(_json(raw))
    if not isinstance(data, dict):
        return None
    out = {}
    for k in ("id", "name", "nickname", "email"):
        if data.get(k) not in (None, ""):
            out[k] = _text(data.get(k), 120)
    return out or None


def device_view(raw):
    data = _scrub(_json(raw))
    if not isinstance(data, dict):
        return None
    out = {}
    for k in ("name", "device_name", "id", "token_id"):
        if data.get(k) not in (None, ""):
            out[k] = _text(data.get(k), 120)
    return out or None


def _device_token_id(res):
    """auth_whoami 응답에서 지금 토큰의 기기 ID(= auth_revoke 의 token_id)를 찾는다.

    auth_revoke 는 token_id 가 필수라서, 예전에 token_id 를 저장하지 못한
    연결(예: 예약 실행 쪽에서 발급된 토큰)은 여기서 먼저 확인한다.
    """
    if not isinstance(res, dict):
        return None
    device = res.get("device") if isinstance(res.get("device"), dict) else {}
    for key in ("token_id", "id", "device_id"):
        for src in (device, res):
            if not isinstance(src, dict):
                continue
            value = src.get(key)
            if value is None or value == "" or isinstance(value, bool):
                continue
            return _text(value, 64)
    return None


# --------------------------------------------------------------------------
# /api/load — 개인 데이터 금지
# --------------------------------------------------------------------------
@app.get("/api/load")
def load():
    ctx = resolve_platform_context(request)      # 신원은 싣지 않는다. 플랫폼 이름만.
    conn = db()
    try:
        health = health_state(conn, stale_ok=True)     # 늙은 캐시로도 답한다 — 열 때 세우지 않게
        features = effective_features(conn, stale_ok=True)
        # 자동 루프 설정 — 첫 화면을 그릴 때 한 번에 같이 받는다(없으면 기본값)
        sched_row = None
        settings_row = None
        cleanup_row = None
        if ctx.get("user_key"):
            _seed_for_first_use(ctx["user_key"])
            cleanup_row = _cleanup_row(conn, ctx["user_key"])
            sched_row = conn.execute("SELECT * FROM loop_schedule WHERE x_user=?",
                                    (ctx["user_key"],)).fetchone()
            settings_row = _settings_row(conn, ctx["user_key"])
        schedule = schedule_view(sched_row)
        if ctx.get("user_key"):
            prog = schedule_progress(conn, ctx["user_key"], schedule)
            schedule.update(today_done_sets=prog["today_done_sets"], running=prog["running"],
                            resting=prog["resting"], next_at=prog["next_at"])
        settings = settings_view(settings_row)
        cleanup = cleanup_summary(cleanup_row)
    finally:
        conn.close()
    deployed = bool(health.get("server_deployed"))
    limits = health.get("limits") or {}
    trial_days = limits.get("trial_days")
    return jsonify(
        ok=True,
        app="nyangamo",
        product="냥아모",
        build=BUILD,
        version=VERSION,
        platform=ctx["platform"],
        trial_days=int(trial_days) if isinstance(trial_days, (int, float)) else 14,
        server_deployed=deployed,
        features=features,
        limits=limits,
        schedule=schedule,
        settings=settings,
        cleanup=cleanup,
        notice=None if deployed else "서버 배포 대기 중 — catmad.kr/pickle-api.php 가 아직 올라오지 않았습니다.",
    )


def _latest_build(conn):
    """서버가 알린 최신 판 번호 — 확인하지 못하면 빈 글(화면은 띠를 띄우지 않는다)."""
    row = conn.execute("SELECT payload, fetched_at FROM global_cache WHERE k='latest_build'").fetchone()
    if row is not None and now() - int(row["fetched_at"] or 0) < UPDATE_TTL:
        return row["payload"] or ""
    try:
        info = requests.get(UPDATE_URL, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT)).json()
        build = info.get("build") if isinstance(info, dict) else ""
    except (requests.exceptions.RequestException, ValueError):
        build = ""
    build = build if isinstance(build, str) and re.fullmatch(r"[0-9a-z][0-9a-z.-]{0,39}", build) else ""
    seen = now() if build else now() - UPDATE_TTL + UPDATE_RETRY
    conn.execute("INSERT OR REPLACE INTO global_cache(k, payload, fetched_at) VALUES('latest_build',?,?)", (build, seen))
    conn.commit()
    return build


@app.get("/api/update")
def update_get():
    """새 판이 있나 — 적용은 피클이 scripts/nyangamo_update.py 로 한다. busy = 세트가 도는 중(끝난 뒤에 업데이트)."""
    if BUILD == "dev":
        return jsonify(ok=True, build=BUILD, latest="", available=False, busy=False)
    x_user = user_key()
    conn = db()
    try:
        latest = _latest_build(conn)
        busy = bool(x_user) and schedule_progress(conn, x_user)["running"]
    finally:
        conn.close()
    return jsonify(ok=True, build=BUILD, latest=latest, available=bool(latest) and latest != BUILD, busy=busy)


def _base_me(conn, health):
    deployed = bool(health.get("server_deployed"))
    return {
        "ok": True,
        "platform": platform_name(),
        "server_deployed": deployed,
        "features": effective_features(conn, stale_ok=True),
        "connected": False,
        "auth_error": None,
        "user": None,
        "device": None,
        "entitlement": None,
        "points": None,
        "owned_rev": None,
        "prompts": [],
        "prompt_error": None,
        "run_status": None,
        "run_error": None,
        "stale": [],
        "notice": None if deployed else "서버 배포 대기 중이라 catmad.kr 정보를 아직 읽을 수 없습니다.",
    }


# --------------------------------------------------------------------------
# /api/me — 이 사람의 상태 전부
#
# 예전에는 health → whoami → prompts → run_status 를 차례로 불러서, 캐시가 늙으면
# 첫 화면이 3~4초를 기다렸다. 지금은 두 가지로 줄인다.
#  1) 받아야 할 것(whoami·prompts·runs·health)을 모아 ThreadPoolExecutor 로 **동시에**
#     부른다 → 걸리는 시간이 '합'이 아니라 '가장 느린 하나'(실측 3~4초 → 1초 안쪽).
#     스레드에서는 HTTP 만 하고 SQLite 연결은 메인 스레드에서만 만진다.
#  2) 저장된 값은 응답 전에 먼저 채워 둔다 → 일부가 실패해도 화면은 빈 채로 남지 않는다.
#     화면은 열자마자 직전 스냅샷(localStorage)으로 그리고 이 응답이 오면 숫자만 바꾼다.
#     시간이 모자라 못 받은 게 있으면 needs_refresh 로 알려 화면이 한 번 더 부르게 한다.
# --------------------------------------------------------------------------
def _mark_stale(out, name):
    if name not in out["stale"]:
        out["stale"].append(name)


def _mark_fresh(out, name):
    out["stale"] = [s for s in out["stale"] if s != name]


def _cached_prompts(out, row, ts):
    """저장된 프롬프트 목록을 화면용으로 채운다(늘었으면 stale 표시)."""
    if row is None:
        return False
    payload = _json(row["payload"]) or {}
    out["owned_rev"] = row["owned_rev"]
    out["prompts"] = [p for p in (prompt_view(i) for i in payload.get("prompts") or []) if p]
    return True


def _apply_whoami(conn, x_user, out, res):
    """auth_whoami 결과 반영. 토큰이 죽어 로그아웃된 경우 True."""
    if res.get("success"):
        save_whoami(conn, x_user, res)
        if isinstance(res.get("entitlement"), dict):
            save_entitlement(conn, x_user, res["entitlement"])
        row = get_user(conn, x_user)
        out["user"] = user_view(row["user_json"])
        out["device"] = device_view(row["device_json"])
        out["auth_error"] = None
        out["points"] = row["points"] if row["points_known"] else None
        _mark_fresh(out, "auth")
        return False
    if note_auth_failure(conn, x_user, res):
        out["connected"] = False
        row = get_user(conn, x_user)
        out["auth_error"] = ((row["auth_error"] if row is not None else None)
                             or "로그인이 만료되었습니다. 다시 연결해 주세요.")
        return True
    _mark_stale(out, "auth")
    out["notice"] = "연결 상태를 확인하지 못했습니다. 저장된 정보로 보여 드립니다."
    return False


def _apply_prompts(conn, x_user, out, res, cached_row):
    if res.get("success"):
        if isinstance(res.get("entitlement"), dict):
            save_entitlement(conn, x_user, res["entitlement"])
        saved = save_prompts(conn, x_user, res)
        out["owned_rev"] = saved["owned_rev"]
        out["prompts"] = saved["prompts"]
        out["entitlement"] = ent_view(read_ent(conn, x_user))
        out["prompt_error"] = None
        _mark_fresh(out, "prompts")
        return False
    if note_auth_failure(conn, x_user, res):
        out["connected"] = False
        out["auth_error"] = "로그인이 만료되었습니다. 다시 연결해 주세요."
        return True
    out["prompt_error"] = prompt_error_text(res)
    if cached_row is not None:
        _mark_stale(out, "prompts")
    elif isinstance(res.get("entitlement"), dict):
        save_entitlement(conn, x_user, res["entitlement"])
        out["entitlement"] = ent_view(read_ent(conn, x_user))
    return False


def _apply_runs(conn, x_user, out, res, cached_row, ymd):
    if res.get("success"):
        view = runs_view(res)
        out["run_status"] = view
        conn.execute(
            "INSERT OR REPLACE INTO runs_cache(x_user, ymd, payload, fetched_at, expires_at)"
            " VALUES(?,?,?,?,?)",
            (x_user, ymd, json.dumps(view, ensure_ascii=False), now(), now() + RUNS_TTL))
        conn.commit()
        _mark_fresh(out, "runs")
        return
    note_auth_failure(conn, x_user, res)
    if cached_row is not None:
        out["run_status"] = _json(cached_row["payload"])
        _mark_stale(out, "runs")
    else:
        out["run_error"] = prompt_error_text(res)


@app.get("/api/me")
def me():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", platform=platform_name(),
                       error="사용자 식별자가 없습니다."), 400
    force = request.args.get("refresh") in ("1", "true", "yes")
    # 프롬프트 목록은 화면이 «마켓을 열 때 · 쓸 프롬프트 드롭다운을 누를 때»만 prompts=1 로 새로 받는다.
    # ⛔ refresh=1 이나 TTL 만료로 다시 받지 말 것 — 맞춤설정을 열 때마다 부르지 않는다
    want_prompts = request.args.get("prompts") in ("1", "true", "yes")
    deadline = time.time() + REQ_BUDGET
    conn = db()
    try:
        # ① health — 저장된 게 있으면 (조금 늙었어도) 그걸로 판단한다. 없을 때만 먼저 받는다.
        health, health_age = _health_cached(conn)
        if health is None:
            health = health_state(conn)          # 첫 열기 1회 (보통 0.2~0.5초)
            health_age = 0
        out = _base_me(conn, health)
        row = get_user(conn, x_user)
        if row is None or not row["app_token"]:
            if row is not None:
                out["auth_error"] = row["auth_error"]
            return jsonify(out)

        out["connected"] = True
        out["user"] = user_view(row["user_json"])
        out["device"] = device_view(row["device_json"])
        out["auth_error"] = row["auth_error"]
        if row["points_known"]:
            out["points"] = row["points"]

        if not health.get("server_deployed"):
            # 서버가 없으면 catmad.kr 호출은 시간만 쓴다. 저장된 표시만 내보낸다.
            out["entitlement"] = ent_view(read_ent(conn, x_user))
            out["stale"] = ["auth", "prompts", "runs"]
            return jsonify(out)

        token = row["app_token"]
        ts = now()
        ymd = workday_kst()          # 진행 카드도 자동 작업과 같은 04:00 경계의 «오늘»

        # ② 저장된 것부터 채운다 — 화면이 곧바로 뜬다.
        ent = read_ent(conn, x_user)
        out["entitlement"] = ent_view(ent)
        cached_prompts = conn.execute("SELECT * FROM prompts_cache WHERE x_user=?",
                                      (x_user,)).fetchone()
        _cached_prompts(out, cached_prompts, ts)
        cached_run = conn.execute("SELECT * FROM runs_cache WHERE x_user=? AND ymd=?",
                                  (x_user, ymd)).fetchone()
        if cached_run is not None:
            out["run_status"] = _json(cached_run["payload"])
            if int(cached_run["expires_at"] or 0) <= ts:
                _mark_stale(out, "runs")

        # ③ 신선한가 / 지금 받아야 하나 — 규칙은 예전과 같고, 받을 것을 모아 한꺼번에 부른다
        whoami_fresh = (
            not force
            and int(row["whoami_at"] or 0) > 0
            and ts - int(row["whoami_at"]) < WHOAMI_TTL
            and isinstance(ent, dict)
            and _epoch(ent.get("cache_until")) > ts
        )
        prompts_fresh = not want_prompts and cached_prompts is not None
        runs_fresh = (not force and cached_run is not None
                      and int(cached_run["expires_at"] or 0) > ts)
        health_fresh = health_age < HEALTH_TTL

        calls = {}
        if not whoami_fresh:
            calls["whoami"] = ("auth_whoami", None)
        if not prompts_fresh:
            calls["prompts"] = ("prompts", {})
        if not runs_fresh:
            calls["runs"] = ("run_status", {"date": ymd})
        if not health_fresh:
            calls["health"] = ("health", None)

        skipped = bool(calls) and time.time() >= deadline - 0.5   # 시간이 모자라 못 받았다
        if calls and not skipped:
            # 세 요청이 시간의 합이 아니라 가장 느린 하나만큼만 걸린다(3~4초 → 1초 안쪽)
            results = parallel_upstream(calls, token=token, deadline=deadline)

            # health 가 바뀌었으면 배포 여부·기능 플래그부터 다시 맞춘다
            if "health" in results:
                state = save_health(conn, _health_state(results["health"]))
                if (state["server_deployed"] != out["server_deployed"]
                        or state["features"] != out["features"]):
                    out["server_deployed"] = state["server_deployed"]
                    out["features"] = effective_features(conn)
                    out["notice"] = (None if state["server_deployed"] else
                                     "서버 배포 대기 중이라 catmad.kr 정보를 아직 읽을 수 없습니다.")
                    if not state["server_deployed"]:
                        out["stale"] = ["auth", "prompts", "runs"]
                        return jsonify(out)

            signed_out = False
            if "whoami" in results:
                signed_out = _apply_whoami(conn, x_user, out, results["whoami"])
            if signed_out:
                return jsonify(out)
            out["entitlement"] = ent_view(read_ent(conn, x_user))   # whoami 가 rev 를 바꿨을 수 있다
            if "prompts" not in results and cached_prompts is not None:
                # whoami 의 rev 가 바뀌어 목록이 버려졌으면 이때 한 번 더 받는다(드문 길)
                still = conn.execute("SELECT 1 FROM prompts_cache WHERE x_user=?", (x_user,)).fetchone()
                if still is None and time.time() < deadline - 0.5:
                    results["prompts"] = upstream("prompts", {}, token=token, deadline=deadline)
                    cached_prompts = None
            if "prompts" in results and _apply_prompts(conn, x_user, out, results["prompts"],
                                                       cached_prompts):
                return jsonify(out)
            if "runs" in results:
                _apply_runs(conn, x_user, out, results["runs"], cached_run, ymd)

        out["cached"] = not calls          # catmad.kr 에 묻지 않고 답했는가
        out["needs_refresh"] = skipped     # 못 받은 게 있으니 화면이 뒤에서 한 번 더 부른다
        return jsonify(out)
    finally:
        conn.close()


def save_whoami(conn, x_user, res):
    user = res.get("user") if isinstance(res.get("user"), dict) else None
    device = res.get("device") if isinstance(res.get("device"), dict) else None
    points = _points_value(res.get("points"))
    token_id = None
    for src in (res, device or {}):
        if isinstance(src, dict) and src.get("token_id"):
            token_id = _text(src.get("token_id"), 64)
            break
    conn.execute(
        "UPDATE user_state SET user_json=?, device_json=?, points=?, points_known=?, whoami_at=?,"
        " token_id=COALESCE(?, token_id), auth_error=NULL, updated_at=? WHERE x_user=?",
        (json.dumps(_scrub(user), ensure_ascii=False) if user else None,
         json.dumps(_scrub(device), ensure_ascii=False) if device else None,
         points,
         1 if points is not None else 0,
         now(), token_id, now(), x_user),
    )
    note_account(conn, x_user, user)
    conn.commit()


def save_prompts(conn, x_user, res):
    items = [p for p in (prompt_view(i) for i in (res.get("prompts") or [])) if p]
    owned_rev = "" if res.get("owned_rev") is None else _text(res.get("owned_rev"), 64)
    payload = {"prompts": items}
    conn.execute(
        "INSERT OR REPLACE INTO prompts_cache(x_user, payload, owned_rev, fetched_at, expires_at)"
        " VALUES(?,?,?,?,?)",
        (x_user, json.dumps(payload, ensure_ascii=False), owned_rev, now(), now() + PROMPTS_TTL))
    conn.commit()
    return {"prompts": items, "owned_rev": owned_rev}


def prompt_error_text(res):
    code = str(res.get("code") or "")
    if code in ("NETWORK_ERROR", "BAD_RESPONSE", "ENDPOINT_MISSING"):
        return "catmad.kr 에 연결하지 못했습니다."
    return _text(res.get("error") or "정보를 불러오지 못했습니다.", 200)


# --------------------------------------------------------------------------
# 인증
# --------------------------------------------------------------------------
@app.post("/api/auth/start")
def auth_start():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    data = request.get_json(silent=True) or {}
    device_name = _text(data.get("device_name") or os.environ.get("NYANGAMO_DEVICE_NAME") or "냥아모 미니앱", 64)
    conn = db()
    try:
        health = health_state(conn)
        if not health.get("server_deployed"):
            return jsonify(ok=False, code="SERVER_NOT_DEPLOYED", retryable=False,
                           error="catmad.kr 서버 배포 전입니다. 배포되면 연결할 수 있어요."), 503
        res = upstream("auth_start", {"device_name": device_name},
                       deadline=time.time() + REQ_BUDGET)
        if not res.get("success"):
            return jsonify(ok=False, code=res.get("code") or "AUTH_START_FAILED",
                           error=prompt_error_text(res), retryable=True), 502
        verify_url = _text(res.get("verify_url") or "", 300)
        if not verify_url.startswith("https://catmad.kr/"):
            verify_url = VERIFY_URL
        expires_in = _num(res.get("expires_in")) or 600
        interval = _num(res.get("interval")) or 3
        ensure_user(conn, x_user)
        conn.execute(
            "INSERT OR REPLACE INTO pending_auth(x_user, device_code, user_code, verify_url,"
            " expires_at, interval_s, created_at) VALUES(?,?,?,?,?,?,?)",
            (x_user, _text(res.get("device_code"), 120), _text(res.get("user_code"), 32),
             verify_url, now() + int(expires_in), int(interval), now()))
        conn.commit()
        return jsonify(ok=True, user_code=_text(res.get("user_code"), 32),
                       verify_url=verify_url, expires_in=int(expires_in),
                       interval=int(interval))
    finally:
        conn.close()


@app.post("/api/auth/poll")
def auth_poll():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    conn = db()
    try:
        pending = conn.execute("SELECT * FROM pending_auth WHERE x_user=?", (x_user,)).fetchone()
        if pending is None:
            return jsonify(ok=False, code="NO_PENDING", retryable=False,
                           error="진행 중인 로그인이 없습니다. [로그인 코드 받기]를 다시 눌러 주세요."), 409
        if int(pending["expires_at"] or 0) < now():
            conn.execute("DELETE FROM pending_auth WHERE x_user=?", (x_user,))
            conn.commit()
            return jsonify(ok=True, status="expired",
                           error="코드가 만료되었습니다. [로그인 코드 받기]를 다시 눌러 주세요.")
        res = upstream("auth_poll", {"device_code": pending["device_code"]},
                       deadline=time.time() + REQ_BUDGET)
        if not res.get("success"):
            return jsonify(ok=False, code=res.get("code") or "AUTH_POLL_FAILED",
                           error=prompt_error_text(res), retryable=True, status="pending"), 502
        status = _text(res.get("status") or "pending", 20)
        if status == "approved":
            token = _text(res.get("app_token"), 200)
            if not token:
                return jsonify(ok=False, code="BAD_RESPONSE", status="pending", retryable=True,
                               error="승인은 됐지만 토큰을 받지 못했습니다. 다시 확인해 주세요."), 502
            ensure_user(conn, x_user)
            drop_account(conn, x_user)
            token_id = _text(res.get("token_id"), 64) or None
            conn.execute(
                "UPDATE user_state SET app_token=?, token_id=COALESCE(?, token_id),"
                " device_name=?, auth_error=NULL, whoami_at=0, updated_at=? WHERE x_user=?",
                (token, token_id, _text(pending["user_code"]), now(), x_user))
            if isinstance(res.get("entitlement"), dict):
                save_entitlement(conn, x_user, res["entitlement"])
            if isinstance(res.get("user"), dict) or isinstance(res.get("device"), dict):
                save_whoami(conn, x_user, res)
            conn.execute("DELETE FROM pending_auth WHERE x_user=?", (x_user,))
            conn.commit()
            return jsonify(ok=True, status="approved", connected=True,
                           entitlement=ent_view(read_ent(conn, x_user)))
        if status in ("denied", "expired", "consumed"):
            conn.execute("DELETE FROM pending_auth WHERE x_user=?", (x_user,))
            conn.commit()
            message = {
                "denied": "승인이 거절되었습니다. catmad.kr 에서 다시 승인해 주세요.",
                "expired": "코드가 만료되었습니다. [로그인 코드 받기]를 다시 눌러 주세요.",
                "consumed": "이미 사용된 코드입니다. [로그인 코드 받기]를 다시 눌러 주세요.",
            }[status]
            return jsonify(ok=True, status=status, error=message)
        return jsonify(ok=True, status="pending", user_code=_text(pending["user_code"], 32),      # 다시 열린 화면이 같은 코드로 이어 간다
                       expires_in=max(0, int(pending["expires_at"]) - now()), interval=int(pending["interval_s"] or 3))
    finally:
        conn.close()


@app.post("/api/auth/logout")
def auth_logout():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    conn = db()
    try:
        row = get_user(conn, x_user)
        revoked = False
        note = None
        if row is not None and row["app_token"]:
            token = row["app_token"]
            token_id = row["token_id"]
            deadline = time.time() + REQ_BUDGET
            if not token_id:
                # auth_revoke 는 token_id 가 필수다. 이 기기의 토큰 ID 를 모르면
                # whoami 의 device.id 로 지금 토큰의 기기 ID 를 먼저 확인한다.
                who = upstream("auth_whoami", token=token, deadline=deadline)
                if who.get("success"):
                    token_id = _device_token_id(who)
                    if token_id:
                        conn.execute(
                            "UPDATE user_state SET token_id=?, updated_at=? WHERE x_user=?",
                            (token_id, now(), x_user))
                        conn.commit()
            if token_id and time.time() < deadline - 0.5:
                res = upstream("auth_revoke", {"token_id": token_id}, token=token, deadline=deadline)
                revoked = bool(res.get("success"))
                if not revoked:
                    note = _text(res.get("error") or "", 200) or note
            elif not token_id:
                note = "이 기기의 토큰 ID를 확인하지 못해 이 기기에서만 연결을 해제했습니다."
        conn.execute(
            "UPDATE user_state SET app_token=NULL, token_id=NULL, user_json=NULL, device_json=NULL,"
            " points=NULL, points_known=0, whoami_at=0, auth_error=NULL, updated_at=? WHERE x_user=?",
            (now(), x_user))
        conn.execute("DELETE FROM pending_auth WHERE x_user=?", (x_user,))
        drop_account(conn, x_user)
        conn.commit()
        return jsonify(ok=True, status="logged_out", revoked=revoked,
                       note=None if revoked else (note or "이 기기에서만 연결을 해제했습니다."))
    finally:
        conn.close()


# --------------------------------------------------------------------------
# 구매 — 502 는 자동 재시도 금지, [다시 시도] 는 같은 request_id 로
# --------------------------------------------------------------------------
@app.post("/api/prompts/buy")
def prompts_buy():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    data = request.get_json(silent=True) or {}
    prompt_id = _text(data.get("prompt_id"), 64)
    if not prompt_id:
        return jsonify(ok=False, code="BAD_REQUEST", error="어떤 프롬프트인지 알 수 없습니다."), 400
    request_id = _text(data.get("request_id"), 64) or ("buy-" + uuid.uuid4().hex[:16])
    conn = db()
    try:
        health = health_state(conn)
        if not health.get("server_deployed"):
            return jsonify(ok=False, code="SERVER_NOT_DEPLOYED", retryable=False,
                           error="catmad.kr 서버 배포 전이라 구매할 수 없습니다."), 503
        row = get_user(conn, x_user)
        if row is None or not row["app_token"]:
            return jsonify(ok=False, code="NOT_CONNECTED", retryable=False,
                           error="먼저 catmad.kr 계정을 연결해 주세요."), 401
        res = upstream("prompt_buy", {"prompt_id": prompt_id, "request_id": request_id},
                       token=row["app_token"], deadline=time.time() + REQ_BUDGET)
        if not res.get("success"):
            signed_out = note_auth_failure(conn, x_user, res)
            code = _text(res.get("code") or "BUY_FAILED", 40)
            pending = code in ("PURCHASE_PENDING", "PURCHASE_UNKNOWN")
            message = BUY_MESSAGES.get(code) or _text(res.get("error") or "구매를 마치지 못했습니다.", 200)
            if pending:
                message = ("결제 상태를 확인하는 중입니다. 포인트가 이미 빠졌을 수 있으니 "
                           "같은 프롬프트로 [다시 시도]를 눌러 주세요. 같은 요청이라 추가 차감은 없습니다.")
            status = 502 if pending else {
                "INSUFFICIENT_POINTS": 402, "SOLD_OUT": 409, "PROMPT_FREE": 400,
                "NOT_CONNECTED": 401,
            }.get(code, 502 if signed_out is False else 401)
            return jsonify(ok=False, code=code, error=message, retryable=pending,
                           request_id=request_id, connected=not signed_out), status
        if isinstance(res.get("entitlement"), dict):
            save_entitlement(conn, x_user, res["entitlement"])
        balance = _num(res.get("balance_after"))
        if balance is not None:
            conn.execute("UPDATE user_state SET points=?, points_known=1, updated_at=? WHERE x_user=?",
                         (_points_value(balance), now(), x_user))
        # 보유 상태가 바뀌었으니 목록 캐시는 버린다(페이지가 /api/me 로 다시 받는다)
        conn.execute("DELETE FROM prompts_cache WHERE x_user=?", (x_user,))
        conn.commit()
        return jsonify(ok=True, purchased=bool(res.get("purchased")),
                       owned=owned_view(res.get("owned")), price=_num(res.get("price")),
                       balance_after=balance,
                       owned_rev=_text(res.get("owned_rev"), 64) or None,
                       request_id=request_id)
    finally:
        conn.close()
