# -*- coding: utf-8 -*-
"""맛집 후기 도우미 — 폰 사진(맥 사진 보관함, iCloud 동기화)에서 새 식당 방문을 찾고, 대표님께 텔레그램으로 묻고, 답을 모은다.

2026-11-20 대표님:
  "앞으로도 내가 폰으로 음식이랑 식당 사진같은거 추가해두면 너가 주기적으로 한번씩 보고 맛집 후기 글 올리도록 세팅"
  "사진에 보이는거랑 식당 정보만 쓰면 … 재미가 없으니까 … 나에게 질문할 것들을 텔레그램으로 질문하도록 세팅해"
  "이번주거부터만 시작하자" → 첫 기준점 2026-11-16 00:00 (KST, 사진이 보관함에 들어온 시각 기준)

⚠️ 이 레포는 공개다. 사진·좌표·대표님 답은 전부 레포 밖 DATA 폴더에만 둔다(아래). 커밋 금지.

사용: scripts/matjip.sh <명령>
  scan                   사진 앱을 깨워 동기화 → 기준점 뒤로 들어온 카메라 사진을 방문 단위로 묶는다(토큰 0).
                         새 방문마다 DATA/visits/<id>/sheet.jpg(밀착 인화) 와 visit.json 을 만든다.
  status                 방문 목록과 상태(new·asked·answered·posted·skip)
  skip <id> [이유]       음식·식당 방문이 아니면 건너뜀 표시
  ask <id> <질문파일>    고른 사진 몇 장 + 질문을 대표님 텔레그램으로. 질문 메시지에 「답장」으로 답하시게 안내.
                         --photos 1,4,7 (sheet 번호, 기본 앞에서 4장)
  collect [--wait 분]    텔레그램 답을 모은다(답장 연결 → 해당 방문, 아니면 질문 뒤 온 일반 메시지). 받아 둔 답은 visit.json 에.
                         --wait 이면 첫 답이 올 때까지 기다리고, 답이 오면 2분 더 조용할 때까지 이어 받는다.
  export <id> <번호...>  고른 사진의 원본을 사진 앱에서 받아 1400px JPEG 로 줄이고 위치 등 메타데이터를 지운다 → DATA/visits/<id>/img/
  near <id> [키워드...]  사진 위치를 지도 가운데 두고 카카오맵 검색(기본 「음식점」) — 가게 이름을 위치로 찾는다(대표님 11/20 「식당 이름은 사진 위치 보고 파악해서」)
  map <id> --label 이름  그 위치의 작은 지도 그림(OpenStreetMap, 출처 표기) → img/<id>_map.jpg
  clip <id>              그 방문 시간·위치의 영상을 찾아 원본을 받고, 영상마다 장면 6컷 확인판(vids/v<n>_sheet.jpg)을 만든다
  clip <id> <n> [--start 초] [--len 초]
                         n번 영상을 소리 없는 반복 움짤(GIF, 폭 480, 최대 6초)로 → img/<id>_v<n>.gif — 본문에 사진처럼 넣는다
                         (대표님 11/22 「거기서 찍은 영상도 있으면 같이 올리려면」)
  assign <id> <update_id...>  collect 의 UNMATCHED(답장 없이 온 답) 를 내용 보고 그 방문 답으로 붙인다. 맛집 답이 아니면 assign none <update_id>
  rotate <id> <n> <deg>  n 번 사진이 누워 있으면 시계 방향 deg(90·180·270)로 돌려서 보내고 올린다(대표님 11/28 「회전돼있으면 알아서 돌려서」)
  posted <id> <주소> [--name 가게]
                         올린 뒤 표시 + 내보낸 사본 삭제(대표님 11/13 「업로드 끝나면 용량 정리, 백업 없이」).
                         즐겨찾기로 잡은 방문이면 그 사진들 즐겨찾기를 해제한다(대표님 11/30). --name 은 같은 가게 찾기용.
  favs                   사진 앱 「즐겨찾기」 중 아직 안 다룬 카메라 사진 → 날짜별 방문 → 같은 곳(FAV_SAME_M 안)은 날짜가 달라도
                         한 방문으로 묶는다(대표님 11/30 「과거에 갔던 곳들도 즐겨찾기에 추가해놨거든 … 서로 다른 날 갔더라도
                         같은 곳이면 같은 글에」). id 는 fav-<첫날>. 이미 글이 있는 곳 근처면 SAME_PLACE 로 알린다.
  merge <id> <id2...>    같은 가게로 확인된 방문들을 첫 id 하나로 합친다(날짜가 달라도 한 글).
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import http.client
import json
import math
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tg_inbox  # noqa: E402

LIB = Path.home() / "Pictures/Photos Library.photoslibrary"
DB = LIB / "database/Photos.sqlite"
PSI = LIB / "database/search/psi.sqlite"
LEO = LIB / "database/search/leo.sqlite"       # macOS 27 부터 psi.sqlite 대신 이것(2026-12-04 실측 — psi 가 사라져 장소 힌트가 비었었다)
LEO_CAT = {2220: "1700", 2230: "1701", 4000: "1500", 2120: "6", 2090: "5"}   # leo 분류 → 옛 psi 키
DATA = Path.home() / ".local/share/oddo-matjip"
STATE = DATA / "state.json"
START = "2026-11-16 00:00"          # 「이번주거부터」
APPLE_EPOCH = dt.datetime(2001, 1, 1, tzinfo=dt.timezone.utc)
KST = dt.timezone(dt.timedelta(hours=9))
GAP_MIN = 90                        # 이만큼 사진이 끊기면 다른 방문
GAP_M = 400                         # 이만큼 떨어져도 다른 방문
Q_MARK = "🍽"                        # 질문 메시지 머리 — CHACAP 은 이 메시지에 단 답장을 캡챠 답으로 쓰지 않는다


def now_kst() -> dt.datetime:
    return dt.datetime.now(KST)


def apple(ts: float) -> dt.datetime:
    return (APPLE_EPOCH + dt.timedelta(seconds=ts)).astimezone(KST)


def to_apple(s: str) -> float:
    return (dt.datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=KST) - APPLE_EPOCH).total_seconds()


def load_state() -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"checkpoint": START, "visits": {}}


def save_state(st: dict) -> None:
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STATE)


def vdir(vid: str) -> Path:
    return DATA / "visits" / vid


def dist_m(a, b) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371000 * 2 * math.asin(math.sqrt(h))


# ── 사진 보관함 ──────────────────────────────────────────────────────────
def photos_running() -> bool:
    return subprocess.run(["pgrep", "-x", "Photos"], capture_output=True).returncode == 0


def sync_photos(max_wait: int = 180) -> bool:
    """사진 앱이 꺼져 있으면 보관함이 iCloud 와 안 맞춰진다(2026-11-20 실측: 앱이 꺼진 채 5일치가 안 들어와 있었음).
    뒤에서 열고, 들어온 장수가 1분 동안 안 바뀌면 끝. 우리가 연 거면 True(나중에 닫는다)."""
    opened = not photos_running()
    if opened:
        subprocess.run(["open", "-g", "-a", "Photos"], capture_output=True)
    last, stable_since, t0 = None, time.time(), time.time()
    while time.time() - t0 < max_wait:
        time.sleep(15)
        try:
            c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True).execute("select count(*), max(ZADDEDDATE) from ZASSET").fetchone()
        except sqlite3.Error:
            continue
        if c != last:
            last, stable_since = c, time.time()
        elif time.time() - stable_since >= 60 and time.time() - t0 >= 75:
            break
    return opened


def warn_if_phone_not_uploading(days: float = 2.0) -> None:
    """맥 보관함의 가장 최근 사진이 며칠째 그대로면 폰 → iCloud 업로드가 멈춘 것(11/23 실측: 맥 동기화는 정상, 받을 게 0).
    맥에선 못 고친다 — 대표님 텔레그램으로 폰에서 확인할 곳을 알린다(tg-alert 가 같은 문구 6시간 1회로 거른다)."""
    try:
        newest = sqlite3.connect(f"file:{DB}?mode=ro", uri=True).execute(
            "select max(ZADDEDDATE) from ZASSET where ZTRASHEDSTATE=0").fetchone()[0]
    except sqlite3.Error:
        return
    if newest is None:
        return
    age_d = (time.time() - (newest + 978307200)) / 86400
    if age_d < days:
        return
    since = time.strftime("%m/%d %H:%M", time.localtime(newest + 978307200))
    print(f"WARN\t폰 사진이 {since} 뒤로 맥에 안 들어옴({age_d:.0f}일) — 폰의 iCloud 사진 업로드 확인 필요")
    msg = (f"📷 [맛집 후기] 폰 사진이 {since} 뒤로 iCloud 에 안 올라와요(맥은 정상 동기화). "
           "폰 사진 앱 → 보관함 맨 아래 상태(일시 정지·저전력·저장 공간)를 보고 「재개」, "
           "LTE 에서도 올리려면 설정 → 사진 → 셀룰러 데이터 켜기.")
    subprocess.run([str(Path.home() / ".claude/tools/tg-alert.sh"), msg], capture_output=True, timeout=60)


def quit_photos() -> None:
    subprocess.run(["osascript", "-e", 'tell application "Photos" to quit'], capture_output=True, timeout=30)


def derivative(u: str) -> str | None:
    fs = sorted(glob.glob(str(LIB / "resources/derivatives" / u[0] / f"{u}_1_*.jpeg"))) \
        + sorted(glob.glob(str(LIB / "resources/derivatives" / u[0] / f"{u}_*.jpeg"))) \
        + sorted(glob.glob(str(LIB / "resources/derivatives/masters" / u[0] / f"{u}_*.jpeg")))
    return fs[0] if fs else None


VID_PAD_MIN = 15                    # 방문 사진 앞뒤 이만큼 안에 찍힌 영상까지 그 방문 것으로 본다


def find_videos(con, v: dict) -> list[dict]:
    """방문(첫 사진~끝 사진 ± VID_PAD_MIN, 방문 좌표 GAP_M 안)에 찍힌 영상. 위치 없는 영상은 어디 건지 몰라 뺀다."""
    out = []
    for w0, w1 in windows(v):                     # 날짜가 여러 날인 방문(즐겨찾기 묶음)은 그날그날 창만 본다
        t0 = dt.datetime.fromisoformat(w0).timestamp() - APPLE_EPOCH.timestamp() - VID_PAD_MIN * 60
        t1 = dt.datetime.fromisoformat(w1).timestamp() - APPLE_EPOCH.timestamp() + VID_PAD_MIN * 60
        for u, cr, dur, la, lo in con.execute(
                "select ZUUID, ZDATECREATED, ZDURATION, ZLATITUDE, ZLONGITUDE from ZASSET where ZTRASHEDSTATE=0 and ZHIDDEN=0 and ZKIND=1 "
                "and ZDATECREATED >= ? and ZDATECREATED < ? order by ZDATECREATED", (t0, t1)):
            if la is None or la < -90 or dist_m((la, lo), (v["lat"], v["lon"])) > GAP_M:
                continue
            out.append({"uuid": u, "t": apple(cr).strftime("%Y-%m-%d %H:%M:%S"), "dur": round(dur or 0, 1)})
    return out


def windows(v: dict) -> list[tuple[str, str]]:
    return [tuple(w) for w in v.get("windows") or [(v["t0"], v["t1"])]]


def leo_tags(uuids: list[str]) -> dict[str, dict]:
    """psi_tags 와 같은 모양을 leo.sqlite(items.lexeme_ids = int32 배열 → lexicon)에서. 도로명(2)은 leo 에 없다."""
    import struct
    out: dict[str, dict] = {}
    try:
        s = sqlite3.connect(f"file:{str(LEO).replace(' ', '%20')}?mode=ro", uri=True)
        lex = {}
        for lid, cat, c in s.execute(f"select lexeme_id, category, content from lexicon where type=1 and category in ({','.join(map(str, LEO_CAT))})"):
            lex.setdefault(lid, (LEO_CAT[cat], c))
        want = list(uuids)
        for i in range(0, len(want), 500):
            part = want[i:i + 500]
            for ident, blob in s.execute(f"select identifier, lexeme_ids from items where identifier in ({','.join('?' * len(part))})", part):
                if not blob:
                    continue
                d = out.setdefault(ident, {})
                for lid in struct.unpack(f"<{len(blob) // 4}i", blob):
                    if lid in lex:
                        k, c = lex[lid]
                        if c and c not in d.setdefault(k, []):
                            d[k].append(c)
    except sqlite3.Error:
        pass
    return out


def psi_tags(uuids: list[str]) -> dict[str, dict]:
    """사진 앱 검색 색인에서 장소 이름(1700)·장소 분류(1701)·도로명(2)·동(6)·시(5). 새 사진은 색인이 늦을 수 있다."""
    import struct
    if not PSI.exists() and LEO.exists():
        return leo_tags(uuids)
    out: dict[str, dict] = {}
    try:
        s = sqlite3.connect(f"file:{PSI}?mode=ro", uri=True)
        want = set(uuids)
        ids = {}
        for rid, a, b in s.execute("select rowid, uuid_0, uuid_1 from assets"):
            u = str(uuid.UUID(bytes=struct.pack("<q", a) + struct.pack("<q", b))).upper()
            if u in want:
                ids[rid] = u
        if not ids:
            return out
        q = f"select ga.assetid, g.category, g.content_string from ga join groups g on g.rowid = ga.groupid where ga.assetid in ({','.join(map(str, ids))}) and g.category in (1700,1701,2,5,6,1500)"
        for rid, cat, txt in s.execute(q):
            d = out.setdefault(ids[rid], {})
            d.setdefault(str(cat), [])
            t = (txt or "").strip("\x00")
            if t and t not in d[str(cat)]:
                d[str(cat)].append(t)
    except sqlite3.Error:
        pass
    return out


def cmd_scan(a) -> int:
    st = load_state()
    opened = sync_photos() if not a.no_sync else False
    if not a.no_sync:
        warn_if_phone_not_uploading()
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        q = ("select ZUUID, ZDATECREATED, ZADDEDDATE, ZLATITUDE, ZLONGITUDE, ZFILENAME, ZKINDSUBTYPE from ZASSET "
             "where ZTRASHEDSTATE=0 and ZHIDDEN=0 and ZKIND=0 and ")
        if a.date:
            # 대표님이 날짜를 집어 주신 옛 방문 — 찍은 날짜로 고르고 체크포인트는 건드리지 않는다
            conds = " or ".join("(ZDATECREATED >= ? and ZDATECREATED < ?)" for _ in a.date)
            args = [x for d in a.date for x in (to_apple(d + " 00:00"), to_apple(d + " 00:00") + 86400)]
            rows = con.execute(q + f"({conds}) order by ZDATECREATED", args).fetchall()
        else:
            rows = con.execute(q + "ZADDEDDATE > ? order by ZDATECREATED", (to_apple(st["checkpoint"]),)).fetchall()
    finally:
        if opened:
            quit_photos()
    known = {u for v in st["visits"].values() for u in v["uuids"]}
    cams, max_added = [], None
    for u, cr, ad, la, lo, fn, sub in rows:
        max_added = max(max_added or ad, ad)
        if u in known or sub == 10 or str(fn).lower().endswith(".png"):   # 스크린샷·PNG(저장 이미지) 제외
            continue
        if la is None or la < -90:                                         # 위치 없는 사진(받은 사진 등) 제외
            continue
        cams.append({"uuid": u, "t": apple(cr), "lat": la, "lon": lo})
    groups: list[list[dict]] = []
    for c in cams:
        g = groups[-1] if groups else None
        if g and (c["t"] - g[-1]["t"]).total_seconds() <= GAP_MIN * 60 and dist_m((c["lat"], c["lon"]), (g[0]["lat"], g[0]["lon"])) <= GAP_M:
            g.append(c)
        else:
            groups.append([c])
    new = []
    for g in groups:
        # 동기화가 덜 된 채 지난 scan 이 만든 방문(아직 안 물어본 것)과 붙어 있으면 거기에 합친다
        host = None
        for v in st["visits"].values():
            if v["status"] != "new" or "t0" not in v or v.get("src") in ("fav", "wine"):
                continue
            t0, t1 = dt.datetime.fromisoformat(v["t0"]), dt.datetime.fromisoformat(v["t1"])
            near_t = (g[0]["t"] - t1).total_seconds() <= GAP_MIN * 60 and (t0 - g[-1]["t"]).total_seconds() <= GAP_MIN * 60
            if near_t and dist_m((g[0]["lat"], g[0]["lon"]), (v["lat"], v["lon"])) <= GAP_M:
                host = v
                break
        if host:
            old = [{"uuid": u, "t": dt.datetime.fromisoformat(host["t0"]), "lat": host["lat"], "lon": host["lon"]} for u in host["uuids"]]
            g = sorted(old + g, key=lambda x: x["t"])
            del st["visits"][host["id"]]
        vid = host["id"] if host else g[0]["t"].strftime("%Y%m%d-%H%M")
        while vid in st["visits"]:
            vid += "b"
        tags = psi_tags([x["uuid"] for x in g])
        agg: dict[str, list] = {}
        for t in tags.values():
            for k, vals in t.items():
                for v in vals:
                    agg.setdefault(k, [])
                    if v not in agg[k]:
                        agg[k].append(v)
        d = vdir(vid)
        d.mkdir(parents=True, exist_ok=True)
        sheet = make_sheet([x["uuid"] for x in g], d / "sheet.jpg")
        lat = sum(x["lat"] for x in g) / len(g)
        lon = sum(x["lon"] for x in g) / len(g)
        v = {"id": vid, "status": "new", "from": g[0]["t"].strftime("%Y-%m-%d %H:%M"), "to": g[-1]["t"].strftime("%H:%M"),
             "t0": g[0]["t"].isoformat(), "t1": g[-1]["t"].isoformat(),
             "lat": round(lat, 6), "lon": round(lon, 6), "uuids": [x["uuid"] for x in g],
             "place_hint": agg.get("1700", []), "place_kind": agg.get("1701", []),
             "addr_hint": " ".join((agg.get("5", [])[:1] + agg.get("6", [])[:1] + agg.get("2", [])[:1])),
             "scenes": agg.get("1500", [])[:8], "sheet": str(sheet) if sheet else None}
        v["videos"] = find_videos(con, v)
        st["visits"][vid] = v
        new = [x for x in new if x["id"] != vid] + [v]
    if max_added is not None and not a.date:
        st["checkpoint"] = max(st["checkpoint"], apple(max_added).strftime("%Y-%m-%d %H:%M"))
    save_state(st)
    pending = [v for v in st["visits"].values() if v["status"] in ("new", "asked", "answered")]
    print(f"NEW={len(new)} PENDING={len(pending)} CHECKPOINT={st['checkpoint']}")
    print_visits(st, pending)
    return 0


def same_place(st: dict, v: dict) -> list[dict]:
    """다른 날 같은 가게일 수 있는 방문(좌표 FAV_SAME_M 안, 건너뛴 것 제외). 가게 이름은 near 로 확인한 뒤 merge·기존 글 수정."""
    return [o for o in st["visits"].values() if o["id"] != v["id"] and o["status"] != "skip" and "lat" in o
            and dist_m((o["lat"], o["lon"]), (v["lat"], v["lon"])) <= FAV_SAME_M]


def print_visits(st: dict, vs: list[dict]) -> None:
    for v in vs:
        print(f"VISIT\t{v['id']}\t{v['status']}\t{v['from']}~{v['to']}\t{len(v['uuids'])}장\t"
              f"장소힌트={','.join(v['place_hint'][:3]) or '-'}\t분류={','.join(v['place_kind'][:3]) or '-'}\t"
              f"주소={v['addr_hint'] or '-'}\t좌표={v['lat']},{v['lon']}\t장면={','.join(v['scenes'][:5])}\t영상={len(v.get('videos', []))}개\tSHEET={v['sheet']}"
              + (f"\t날짜={','.join(v['days'])}\t즐겨찾기={len(v.get('fav_uuids', []))}장" if v.get("days") else ""))
        for o in same_place(st, v):
            print(f"SAME_PLACE\t{v['id']}\t→ {o['id']}\t{o['status']}\t{o.get('name', '')}\t{o.get('url', '')}\t{int(dist_m((o['lat'], o['lon']), (v['lat'], v['lon'])))}m")


FAV_SAME_M = 60                     # 날짜가 달라도 이 안이면 같은 가게 후보(종각 골목은 가게가 붙어 있어 이름으로 꼭 확인)
FAV_SINCE = "2026-11-30 20:00"      # 대표님이 맛집 사진에 즐겨찾기를 달기 시작한 때. 이전 즐겨찾기는 처음 favs 때 제외 목록으로
FAV_MIN_PHOTOS = 3                  # 즐겨찾기가 이보다 적은 날은 그 방문의 다른 사진을 몇 장 곁들인다(확인판 뒤쪽 번호)


def build_visit(vid: str, groups: list[list[dict]], favs: set[str], extra: list[dict], src: str) -> dict:
    allp = sorted([x for g in groups for x in g], key=lambda x: x["t"])
    tags = psi_tags([x["uuid"] for x in allp])
    agg: dict[str, list] = {}
    for t in tags.values():
        for k, vals in t.items():
            for val in vals:
                agg.setdefault(k, [])
                if val not in agg[k]:
                    agg[k].append(val)
    uuids = [x["uuid"] for x in allp] + [x["uuid"] for x in extra if x["uuid"] not in {y["uuid"] for y in allp}]
    d = vdir(vid)
    d.mkdir(parents=True, exist_ok=True)
    sheet = make_sheet(uuids, d / "sheet.jpg")
    v = {"id": vid, "status": "new", "src": src, "from": allp[0]["t"].strftime("%Y-%m-%d %H:%M"), "to": allp[-1]["t"].strftime("%H:%M"),
         "t0": allp[0]["t"].isoformat(), "t1": allp[-1]["t"].isoformat(),
         "windows": [(g[0]["t"].isoformat(), g[-1]["t"].isoformat()) for g in groups],
         "days": sorted({g[0]["t"].strftime("%Y-%m-%d") for g in groups}),
         "lat": round(sum(x["lat"] for x in allp) / len(allp), 6), "lon": round(sum(x["lon"] for x in allp) / len(allp), 6),
         "uuids": uuids, "fav_uuids": [u for u in uuids if u in favs], "n_fav": len([u for u in uuids if u in favs]),
         "place_hint": agg.get("1700", []), "place_kind": agg.get("1701", []),
         "addr_hint": " ".join((agg.get("5", [])[:1] + agg.get("6", [])[:1] + agg.get("2", [])[:1])),
         "scenes": agg.get("1500", [])[:8], "sheet": str(sheet) if sheet else None}
    return v


def cmd_favs(a) -> int:
    st = load_state()
    opened = sync_photos() if not a.no_sync else False
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        rows = con.execute("select ZUUID, ZDATECREATED, ZLATITUDE, ZLONGITUDE, ZFILENAME, ZKINDSUBTYPE, ZMODIFICATIONDATE from ZASSET "
                           "where ZFAVORITE=1 and ZTRASHEDSTATE=0 and ZHIDDEN=0 and ZKIND=0 order by ZDATECREATED").fetchall()
        if "fav_ignored" not in st:
            # 처음 한 번: 11/30 저녁 전부터 즐겨찾기였던 사진(집·여행 사진 등)은 맛집 표시가 아니다 → 영구 제외
            st["fav_ignored"] = [r[0] for r in rows if (r[6] or 0) < to_apple(FAV_SINCE)]
        rows = [r[:6] for r in rows]
        known = {u for v in st["visits"].values() for u in v["uuids"]} | set(st["fav_ignored"])
        cams = []
        for u, cr, la, lo, fn, sub in rows:
            if u in known or sub == 10 or str(fn).lower().endswith(".png") or la is None or la < -90:
                continue
            cams.append({"uuid": u, "t": apple(cr), "lat": la, "lon": lo})
        favs = {c["uuid"] for c in cams}
        days: list[list[dict]] = []                 # 날짜별 방문(보통 scan 과 같은 기준)
        for c in cams:
            g = days[-1] if days else None
            if g and (c["t"] - g[-1]["t"]).total_seconds() <= GAP_MIN * 60 and dist_m((c["lat"], c["lon"]), (g[0]["lat"], g[0]["lon"])) <= GAP_M:
                g.append(c)
            else:
                days.append([c])
        places: list[list[list[dict]]] = []          # 같은 곳은 날짜가 달라도 한 묶음
        for g in days:
            c = (sum(x["lat"] for x in g) / len(g), sum(x["lon"] for x in g) / len(g))
            for p in places:
                pc = (sum(x["lat"] for gg in p for x in gg) / sum(len(gg) for gg in p), sum(x["lon"] for gg in p for x in gg) / sum(len(gg) for gg in p))
                if dist_m(c, pc) <= FAV_SAME_M:
                    p.append(g)
                    break
            else:
                places.append([g])
        new = []
        for p in places:
            extra = []
            for g in p:
                if len(g) >= FAV_MIN_PHOTOS:
                    continue
                w0 = g[0]["t"].timestamp() - APPLE_EPOCH.timestamp() - GAP_MIN * 60
                w1 = g[-1]["t"].timestamp() - APPLE_EPOCH.timestamp() + GAP_MIN * 60
                for u, cr, la, lo, fn, sub in con.execute(
                        "select ZUUID, ZDATECREATED, ZLATITUDE, ZLONGITUDE, ZFILENAME, ZKINDSUBTYPE from ZASSET where ZTRASHEDSTATE=0 and ZHIDDEN=0 "
                        "and ZKIND=0 and ZDATECREATED >= ? and ZDATECREATED < ? order by ZDATECREATED", (w0, w1)):
                    if u in favs or u in known or sub == 10 or str(fn).lower().endswith(".png") or la is None or la < -90:
                        continue
                    if dist_m((la, lo), (g[0]["lat"], g[0]["lon"])) <= GAP_M and len([e for e in extra if e["day"] == g[0]["t"].date()]) < 6:
                        extra.append({"uuid": u, "t": apple(cr), "day": g[0]["t"].date()})
            pc = (sum(x["lat"] for g in p for x in g) / sum(len(g) for g in p), sum(x["lon"] for g in p for x in g) / sum(len(g) for g in p))
            host = next((o for o in st["visits"].values() if o.get("src") == "fav" and o["status"] in ("new", "asked", "answered")
                         and dist_m((o["lat"], o["lon"]), pc) <= FAV_SAME_M), None)
            if host:
                # 대표님이 나중에 더 즐겨찾기한 같은 곳 사진 → 그 방문 뒤에 붙인다(앞 번호·회전·질문은 그대로)
                add = [x for g in p for x in g] + [e for e in extra]
                host["uuids"] += [x["uuid"] for x in add if x["uuid"] not in host["uuids"]]
                host["fav_uuids"] = host.get("fav_uuids", []) + [x["uuid"] for g in p for x in g if x["uuid"] not in host.get("fav_uuids", [])]
                host["n_fav"] = len(host["fav_uuids"])
                host["windows"] = sorted([list(w) for w in windows(host)] + [[g[0]["t"].isoformat(), g[-1]["t"].isoformat()] for g in p])
                host["days"] = sorted(set(host.get("days") or []) | {g[0]["t"].strftime("%Y-%m-%d") for g in p})
                host["sheet"] = str(make_sheet(host["uuids"], vdir(host["id"]) / "sheet.jpg") or "")
                host["videos"] = find_videos(con, host)
                print(f"ADDED\t{host['id']}\t+{len(add)}장\t날짜={','.join(host['days'])}")
                continue
            vid = "fav-" + p[0][0]["t"].strftime("%Y%m%d")
            while vid in st["visits"]:
                vid += "b"
            v = build_visit(vid, sorted(p, key=lambda g: g[0]["t"]), favs, extra, "fav")
            v["videos"] = find_videos(con, v)
            st["visits"][vid] = v
            new.append(v)
    finally:
        if opened:
            quit_photos()
    save_state(st)
    pend = [v for v in st["visits"].values() if v.get("src") == "fav" and v["status"] in ("new", "asked", "answered")]
    print(f"FAV_NEW={len(new)} FAV_PENDING={len(pend)}")
    print_visits(st, new)
    return 0


def cmd_merge(a) -> int:
    st = load_state()
    v = st["visits"][a.id]
    for oid in a.others:
        o = st["visits"].pop(oid)
        if o["status"] == "posted":
            raise SystemExit(f"{oid} 는 이미 올린 글({o.get('url')}) — 합치지 말고 그 글을 고친다(edit_id)")
        for w in windows(o):
            v.setdefault("windows", [list(x) for x in windows(v)]).append(list(w))
        v["uuids"] += [u for u in o["uuids"] if u not in v["uuids"]]
        v["fav_uuids"] = v.get("fav_uuids", []) + [u for u in o.get("fav_uuids", []) if u not in v.get("fav_uuids", [])]
        v["days"] = sorted(set(v.get("days") or [v["from"][:10]]) | set(o.get("days") or [o["from"][:10]]))
        v["videos"] = v.get("videos", []) + o.get("videos", [])
        v["asks"] = v.get("asks", []) + o.get("asks", [])
        v["answers"] = v.get("answers", []) + o.get("answers", [])
        if o["status"] in ("asked", "answered") and v["status"] == "new":
            v["status"] = o["status"]
        shutil.rmtree(vdir(oid), ignore_errors=True)
    v["windows"] = sorted(v["windows"])
    v["t0"], v["t1"] = v["windows"][0][0], v["windows"][-1][1]
    v["from"] = dt.datetime.fromisoformat(v["t0"]).strftime("%Y-%m-%d %H:%M")
    v.pop("rot", None)                                # 번호가 바뀌니 회전은 확인판 보고 다시
    v["sheet"] = str(make_sheet(v["uuids"], vdir(a.id) / "sheet.jpg") or "")
    save_state(st)
    print(f"MERGED {a.id} ← {' '.join(a.others)} · {len(v['uuids'])}장 · 날짜 {','.join(v['days'])} · SHEET={v['sheet']}")
    return 0


def set_favorite(uuids: list[str], on: bool) -> int:
    """사진 앱 즐겨찾기 켜고 끄기(보관함 원본은 그대로 — 표시만 바뀌고 iCloud 로 폰에도 맞춰진다)."""
    if not uuids:
        return 0
    was = photos_running()
    ids = ", ".join(f'media item id "{u}/L0/001"' for u in uuids)
    r = subprocess.run(["osascript", "-e", f'tell application "Photos"\nrepeat with m in {{{ids}}}\nset favorite of m to {"true" if on else "false"}\nend repeat\nend tell'],
                       capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        print(f"⚠ 즐겨찾기 바꾸기 실패: {r.stderr.strip()[:200]}")
        return 0
    if not was:
        time.sleep(20)                                # iCloud 로 올라갈 틈
        quit_photos()
    return len(uuids)


def make_sheet(uuids: list[str], out: Path) -> Path | None:
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    ims = []
    for i, u in enumerate(uuids[:30]):
        f = derivative(u)
        if not f:
            continue
        im = Image.open(f).convert("RGB")
        im.thumbnail((260, 260))
        ims.append((i + 1, im))
    if not ims:
        return None
    cols = min(6, len(ims))
    rows = (len(ims) + cols - 1) // cols
    sh = Image.new("RGB", (cols * 264, rows * 264), "white")
    for k, (n, im) in enumerate(ims):
        x, y = (k % cols) * 264 + 2, (k // cols) * 264 + 2
        sh.paste(im, (x, y))
        ImageDraw.Draw(sh).rectangle([x, y, x + 30, y + 22], fill="black")
        ImageDraw.Draw(sh).text((x + 6, y + 5), str(n), fill="white")
    sh.save(out, quality=82)
    return out


# ── 텔레그램 ─────────────────────────────────────────────────────────────
def cmd_ask(a) -> int:
    st = load_state()
    v = st["visits"][a.id]
    q = Path(a.questions).read_text(encoding="utf-8").strip()
    picks = [int(x) for x in a.photos.split(",")] if a.photos else list(range(1, min(4, len(v["uuids"])) + 1))
    rot = v.get("rot", {})
    files = [(derivative(v["uuids"][n - 1]), int(rot.get(str(n), 0))) for n in picks if 0 < n <= len(v["uuids"])]
    files = [(f, r) for f, r in files if f]
    tg = tg_inbox.Tg()
    photo_ids = []
    if files:
        sent = tg.media_group([strip_to_jpeg_bytes(f, 1024, r) for f, r in files])
        photo_ids = [x.get("message_id") for x in (sent or []) if isinstance(x, dict) and x.get("message_id")]
    when = v["from"] if len(v.get("days") or []) < 2 else f"{v['days'][0]} 외 {len(v['days']) - 1}번(같은 곳)"
    head = f"{Q_MARK} 맛집 후기 질문 · {when}\n(이 메시지를 길게 눌러 「답장」으로 편하게 써 주세요. 여러 번 나눠 보내셔도 돼요)\n\n"
    m = tg.send(head + q)
    v.setdefault("asks", []).append({"msg_id": m["message_id"], "photo_ids": photo_ids, "at": now_kst().strftime("%Y-%m-%d %H:%M:%S"), "date": m["date"]})
    v["status"] = "asked"
    save_state(st)
    print(f"ASKED {a.id} msg_id={m['message_id']} 사진 {len(files)}장")
    return 0


def unmatched_answers(st: dict, msgs: list[dict]) -> list[dict]:
    """답장이 아니라서 어느 방문 답인지 못 정한 일반 메시지(질문 뒤 48시간 안, 아직 어느 방문에도 안 붙은 것).
    11/25: 질문 3개를 한꺼번에 보냈더니 대표님이 답장 없이 차례로 답했고, 쌀국수 답이 어디에도 안 붙어 버려졌다 →
    11/28 같은 걸 또 물어 대표님이 화나심(「저번에 대답 다 했었는데 왜 또 물어보냐 … 기억을 하게 해놔야지」).
    이제 버리지 않고 collect 가 UNMATCHED 로 보여 주고, 루틴이 내용을 읽어 `assign` 으로 붙인다."""
    asked = [v for v in st["visits"].values() if v["status"] in ("asked", "answered", "posted") and v.get("asks")]
    taken = {x["update_id"] for v in st["visits"].values() for x in v.get("answers", [])} | set(st.get("not_answers", []))
    out = []
    for m in msgs:
        if not m.get("text") or m.get("used_by") or m["update_id"] in taken or (m.get("reply_to") or {}).get("message_id"):
            continue
        if len(m["text"].strip()) <= 2:          # 캡챠 답(한두 글자)은 맛집 답이 아니다
            continue
        cands = [v["id"] for v in asked if v["status"] != "posted" and any(a["date"] <= m["date"] <= a["date"] + 48 * 3600 for a in v["asks"])]
        if cands:
            out.append({**m, "cands": cands})
    return out


def cmd_assign(a) -> int:
    st = load_state()
    msgs = {m["update_id"]: m for m in tg_inbox.read_journal()}
    if a.id == "none":                       # 맛집 답이 아닌 메시지 — 다시 UNMATCHED 로 안 띄운다
        st.setdefault("not_answers", []).extend(a.uids)
        save_state(st)
        print(f"NOT-ANSWER {a.uids}")
        return 0
    v = st["visits"][a.id]
    seen = {x["update_id"] for x in v.get("answers", [])}
    for uid in a.uids:
        m = msgs.get(uid)
        if not m:
            print(f"  ✗ 일지에 없는 메시지 {uid}")
            return 1
        if uid not in seen:
            v.setdefault("answers", []).append({"update_id": uid, "date": m["date"], "text": m["text"]})
    if v.get("answers") and v["status"] == "asked":
        v["status"] = "answered"
    save_state(st)
    print(f"ASSIGNED {a.id} {a.uids} → 답 {len(v.get('answers', []))}개, {v['status']}")
    return 0


def match_answers(st: dict, msgs: list[dict]) -> dict[str, list[dict]]:
    asked = [v for v in st["visits"].values() if v["status"] in ("asked", "answered") and v.get("asks")]
    by_msg = {a["msg_id"]: v["id"] for v in asked for a in v["asks"]}
    # 대표님은 질문 글이 아니라 같이 보낸 「사진」에 답장하기도 한다(11/25 쌀국수 — 사진 485 에 답장, 질문은 486 → 못 알아보고 3일 뒤 또 물음)
    by_msg.update({pid: v["id"] for v in asked for a in v["asks"] for pid in a.get("photo_ids", [])})
    # 이미 올린 방문까지 넣어야 그 방문 사진에 단 답장이 엉뚱한 다음 질문으로 넘어가지 않는다(11/28 아비꼬·사케 답이 쌀국수로 붙음)
    every = [v for v in st["visits"].values() if v.get("asks")]
    by_msg_all = {a["msg_id"]: v["id"] for v in every for a in v["asks"]}
    by_msg_all.update({pid: v["id"] for v in every for a in v["asks"] for pid in a.get("photo_ids", [])})
    ask_ids = sorted((a["msg_id"], v["id"]) for v in every for a in v["asks"])
    open_ids = {v["id"] for v in asked}
    got: dict[str, list[dict]] = {}
    for m in msgs:
        if not m.get("text") or m.get("used_by"):
            continue
        rid = (m.get("reply_to") or {}).get("message_id")
        vid = by_msg_all.get(rid)
        if not vid and rid is not None:
            # 사진 id 를 안 적어 둔 옛 질문: 사진 묶음은 질문 글 바로 앞 번호다 → 그 뒤 10번 안의 첫 질문
            nxt = [(mid, x) for mid, x in ask_ids if 0 < mid - rid <= 10]
            if nxt:
                vid = nxt[0][1]
        if vid and vid not in open_ids:          # 이미 올렸거나 건너뛴 방문의 답 — 다른 방문에 붙이지 않는다
            continue
        if not vid and rid is None:
            # 답장이 아닌 일반 메시지: 그 시각 직전에 질문을 받은 방문이 하나뿐일 때만 그 방문 답으로 본다
            # 11/25: 질문 22시간 뒤 로그인 알림에 보낸 「로그인했어」가 맛집 답으로 붙었다 → 질문 뒤 6시간 안의 일반 메시지만
            cands = [v for v in asked if any(a["date"] <= m["date"] <= a["date"] + 6 * 3600 for a in v["asks"])]
            cands.sort(key=lambda v: max(a["date"] for a in v["asks"]))
            if cands and len([v for v in cands if v["status"] == "asked"]) <= 1:
                vid = cands[-1]["id"]
        if vid:
            got.setdefault(vid, []).append(m)
    return got


def peek_retry(tg, tries: int = 3, pause: float = 3) -> Exception | None:
    """메시지 읽기(되풀이해도 안전)를 네트워크 오류에만 다시 해 본다. 끝내 안 되면 그 오류를 돌려준다.
    12/05~24: 텔레그램이 `Connection reset by peer` 를 자주 내서 `collect --wait` 가 도중에 죽었다."""
    err = None
    for i in range(tries):
        if i:
            time.sleep(pause)
        try:
            tg.peek()
            return None
        except (OSError, http.client.HTTPException, ValueError) as e:   # 끊김·시간 초과·SSL / 잘린 응답 / 깨진 JSON
            err = e
    return err


def cmd_collect(a) -> int:
    st = load_state()
    tg = tg_inbox.Tg()
    deadline = time.time() + a.wait * 60
    quiet_until = None
    read_once = False
    while True:
        err = peek_retry(tg)                        # 새 메시지를 일지에 적기만 한다(확인 처리 안 함 — CHACAP 몫)
        read_once = read_once or err is None
        st = load_state()                           # 기다리는 동안 scan·ask 가 state 를 바꿀 수 있다 — 매번 새로 읽는다(11/22 오래 든 state 로 덮어써 방문 하나가 사라짐)
        msgs = tg_inbox.read_journal()
        got = match_answers(st, msgs)
        changed = False
        for vid, ms in got.items():
            v = st["visits"][vid]
            seen = {x["update_id"] for x in v.get("answers", [])}
            for m in ms:
                if m["update_id"] not in seen:
                    v.setdefault("answers", []).append({"update_id": m["update_id"], "date": m["date"], "text": m["text"]})
                    changed = True
            if v.get("answers") and v["status"] == "asked":
                v["status"] = "answered"
                # 대표님 11/22 「열심히 답장보내놨는데 왜 인식안되지」 — 받았다는 걸 텔레그램으로 바로 알린다
                try:
                    tg.send(f"{Q_MARK} 답 받았어요 · {v['from']} — 이걸로 후기 쓸게요 ✍️")
                except Exception:
                    pass
        if changed:
            save_state(st)
            quiet_until = time.time() + 120
        if a.wait <= 0 or (quiet_until and time.time() > quiet_until) or time.time() > deadline:
            break
        time.sleep(10)
    for v in st["visits"].values():
        if v["status"] in ("asked", "answered"):
            print(f"VISIT\t{v['id']}\t{v['status']}\t답 {len(v.get('answers', []))}개")
            for x in v.get("answers", []):
                print("  ANSWER\t" + x["text"].replace("\n", " / "))
    for m in unmatched_answers(st, tg_inbox.read_journal()):
        when = dt.datetime.fromtimestamp(m["date"], KST).strftime("%m-%d %H:%M")
        print(f"UNMATCHED\t{m['update_id']}\t{when}\t후보={','.join(m['cands'])}\t" + m["text"].replace("\n", " / ")[:300])
    if err:                                         # 못 읽은 것을 「답 없음」으로 넘기지 않는다
        print(f"⚠ 텔레그램 {'마지막 읽기 실패' if read_once else '한 번도 못 읽음'}({type(err).__name__}: {err}) — 새 답이 빠졌을 수 있으니 collect 를 다시")
    return 0 if read_once else 1


def strip_to_jpeg_bytes(src: str, max_px: int, rot: int = 0) -> bytes:
    """rot = 시계 방향 각도(90·180·270). 위에서 내려 찍은 음식 사진은 폰이 방향을 잘못 잡아 누운 채 저장되기도 한다
    (11/25 쌀국수 — 보관함에서도 누워 보임, EXIF 로는 못 고침) → 루틴이 눈으로 보고 `rotate` 로 정한 값을 쓴다."""
    from io import BytesIO
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    if rot % 360:
        im = im.rotate(-(rot % 360), expand=True)
    im.thumbnail((max_px, max_px))
    b = BytesIO()
    im.save(b, "JPEG", quality=88)          # exif 를 넘기지 않으니 위치·기기 정보가 안 따라간다
    return b.getvalue()


def cmd_export(a) -> int:
    st = load_state()
    v = st["visits"][a.id]
    # 방향 관문(대표님 12/01 「돌아가 있는 사진은 알아서 회전해서 올린다며 … 내가 이런 거까지 신경 써야 되니?」 — /275 에 누운 사진 2장이 그대로 나갔다):
    # 사진마다 눈으로 본 결과를 rotate 로 적어야(바로 서 있으면 0) 내보낸다. 위에서 내려 찍은 세로 사진이 특히 잘 눕는다.
    unchecked = [n for n in a.nums if str(n) not in v.get("rot", {})]
    if unchecked:
        print(f"✗ 방향 확인 안 한 사진: {unchecked} — 한 장씩 보고 `matjip.sh rotate {a.id} <번호> <0|90|180|270>` 로 적은 뒤 다시 export"
              " (바로 서 있으면 0. 기준: 식탁 가장자리·그릇의 가까운 테두리가 아래, 글자·수저가 바로, 같은 방문의 다른 사진과 배치가 맞는가)")
        return 1
    out = vdir(a.id) / "img"
    raw = vdir(a.id) / "raw"
    shutil.rmtree(raw, ignore_errors=True)
    raw.mkdir(parents=True)
    out.mkdir(parents=True, exist_ok=True)
    opened = not photos_running()
    paths = []
    try:
        for n in a.nums:
            u = v["uuids"][n - 1]
            before = set(os.listdir(raw))
            # 원본(with using originals)이 아니라 **사진 앱에서 보이는 그대로**(편집본: 돌리기·자르기 반영, JPEG) 내보낸다.
            # 12/18 대표님 「아직도 회전된 채로 올라가는 사진들」 — 사진 앱에서 돌려 둔 사진이 원본 내보내기로는 촬영 때 방향(EXIF 6)으로
            # 나가 /292·/313 등에 90° 누워 올라갔다. 루틴이 보고 판단하는 확인판도 사진 앱 미리보기라 이래야 본 그림과 같다.
            # 12/18: 사진 앱은 `.sb-…` 임시 파일에 쓰다 이름을 바꾼다 → 다 쓴 파일만 집는다. 내보내기가 실패하면
            # 예전엔 미리보기(480x360)로 조용히 떨어져 저화질로 올라갈 뻔했다 → 한 번 더 시도하고, 그래도 없으면 멈춘다.
            new, r = [], None
            for _try in range(2):
                r = subprocess.run(["osascript", "-e", f'tell application "Photos" to export {{media item id "{u}/L0/001"}} to POSIX file "{raw}"'],
                                   capture_output=True, text=True, timeout=300)
                for _ in range(30):
                    cur = sorted(set(os.listdir(raw)) - before)
                    new = [f for f in cur if ".sb-" not in f]
                    if new or not cur:
                        break
                    time.sleep(1)
                if new:
                    break
            if not new:
                print(f"  ✗ {n}번 사진 앱 내보내기 실패 — 미리보기(저화질)로는 올리지 않음 ({(r.stderr if r else '').strip()[:120]})")
                return 1
            src = str(raw / new[0])
            if src.lower().endswith((".heic", ".heif")):
                conv = str(raw / f"conv_{n}.jpg")
                subprocess.run(["sips", "-s", "format", "jpeg", src, "--out", conv], capture_output=True)
                src = conv
            dst = out / f"{a.id}_{n:02d}.jpg"
            dst.write_bytes(strip_to_jpeg_bytes(src, 1400, int(v.get("rot", {}).get(str(n), 0))))
            prev = derivative(u)
            if prev:                    # 확인판(미리보기)과 가로·세로가 다르면 방향이 어긋난 것 — 루틴이 본 그림과 다르게 나가지 않게 멈춘다
                from PIL import Image as _I
                pw_, ph_ = _I.open(prev).size
                ow_, oh_ = _I.open(dst).size
                r_ = int(v.get("rot", {}).get(str(n), 0)) % 180
                if (pw_ > ph_) != ((ow_ > oh_) if r_ == 0 else (ow_ <= oh_)) and abs(pw_ - ph_) > 0.05 * max(pw_, ph_):
                    print(f"  ✗ {n}번: 사진 앱 미리보기({pw_}x{ph_})와 내보낸 사진({ow_}x{oh_}) 방향이 다름 — 원본 방향 정보 확인 필요")
                    return 1
            paths.append(str(dst))
    finally:
        shutil.rmtree(raw, ignore_errors=True)
        if opened:
            quit_photos()
    # 검사: 위치 정보가 정말 없는가
    from PIL import Image
    for p in paths:
        ex = Image.open(p).getexif()
        if ex.get(0x8825) or len(ex):
            print(f"  ✗ 메타데이터 남음: {p}")
            return 1
    v["images"] = paths
    save_state(st)
    for p in paths:
        print("IMG\t" + p)
    return 0


def export_original(u: str, dst_dir: Path) -> Path | None:
    before = set(os.listdir(dst_dir))
    subprocess.run(["osascript", "-e", f'tell application "Photos" to export {{media item id "{u}/L0/001"}} to POSIX file "{dst_dir}" with using originals'],
                   capture_output=True, text=True, timeout=600)
    new = sorted(set(os.listdir(dst_dir)) - before)
    return dst_dir / new[0] if new else None


def cmd_clip(a) -> int:
    st = load_state()
    v = st["visits"][a.id]
    vids = vdir(a.id) / "vids"
    vids.mkdir(parents=True, exist_ok=True)
    if a.n is None:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        v["videos"] = find_videos(con, v)
        save_state(st)
        if not v["videos"]:
            print("VIDEOS=0")
            return 0
        opened = not photos_running()
        try:
            for n, x in enumerate(v["videos"], 1):
                src = next(iter(sorted(vids.glob(f"v{n}.m*"))), None)
                if not src:
                    tmp = vids / f"tmp{n}"
                    shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir()
                    got = export_original(x["uuid"], tmp)
                    if not got:
                        print(f"  ✗ {n}번 영상 원본을 못 받음")
                        continue
                    src = vids / f"v{n}{got.suffix.lower()}"
                    got.rename(src); shutil.rmtree(tmp, ignore_errors=True)
                sheet = vids / f"v{n}_sheet.jpg"
                # 장면 6컷(얼굴·사람이 나오는지, 어디를 자를지 보려고)
                subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-vf",
                                f"fps=6/{max(x['dur'], 0.5)},scale=360:-2,tile=6x1", "-frames:v", "1", str(sheet)], capture_output=True)
                print(f"VIDEO\t{n}\t{x['t']}\t{x['dur']}초\tSHEET={sheet if sheet.exists() else '-'}")
        finally:
            if opened:
                quit_photos()
        return 0
    x = v["videos"][a.n - 1]
    src = next(iter(sorted(vids.glob(f"v{a.n}.m*"))), None)
    if not src:
        print(f"  ✗ 먼저 clip {a.id} 로 원본을 받으세요")
        return 1
    length = min(a.len or x["dur"], 6.0, max(x["dur"] - a.start, 0.5))
    out = vdir(a.id) / "img"; out.mkdir(parents=True, exist_ok=True)
    gif = out / f"{a.id}_v{a.n}.gif"
    # 소리 없는 반복 GIF — 팔레트를 영상에서 뽑아 번짐을 줄이고, 10fps·폭 480 으로 크기를 누른다(11/22 대하 4.5초: 540·12fps 7.8MB → 480·10fps 5.2MB). GIF 에는 위치 정보가 안 실린다.
    vf = f"fps=10,scale={a.width}:-2:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5"
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(a.start), "-t", f"{length:.2f}", "-i", str(src),
                        "-vf", vf, "-loop", "0", str(gif)], capture_output=True, text=True)
    if r.returncode or not gif.exists():
        print(f"  ✗ 움짤 변환 실패: {r.stderr[:200]}")
        return 1
    mb = gif.stat().st_size / 1e6
    if mb > 9:
        print(f"  ✗ 움짤이 너무 큼 {mb:.1f}MB — --len 을 줄이거나 --width 를 낮추세요")
        return 1
    v.setdefault("clips", [])
    if str(gif) not in v["clips"]:
        v["clips"].append(str(gif))
    save_state(st)
    print(f"CLIP\t{gif}\t{length:.1f}초\t{mb:.1f}MB")
    return 0


# ── 가게 찾기·위치 지도 ──────────────────────────────────────────────────
NEAR_JS = r"""
const A = __ARGS__;
// 우리 탭을 새로 열고 끝에 닫는다(대표님 11/20: 띄운 탭은 닫기) — 남의 카카오맵 탭은 건드리지 않는다
const P = await openTab('https://map.kakao.com/');
const conv = await P.evaluate(async ([lat, lng]) => { const r = await fetch(`/link/map/x,${lat},${lng}`); const m = r.url.match(/urlX=([\d.]+)&urlY=([\d.]+)/); return m ? [m[1], m[2]] : null; }, [A.lat, A.lng]);
if (!conv) return {error: 'coord'};
await P.goto(`https://map.kakao.com/?urlX=${conv[0]}&urlY=${conv[1]}&urlLevel=2`);
await sleep(2500);
const out = {};
for (const q of A.kws) {
  await P.fill('#search\\.keyword\\.query', q);
  await P.press('#search\\.keyword\\.query', 'Enter');
  await sleep(2200);
  out[q] = await P.evaluate(() => [...document.querySelectorAll('#info\\.search\\.place\\.list > li')].slice(0, 8).map(li => ({
    name: li.querySelector('.link_name')?.textContent.trim(),
    cate: li.querySelector('.subcategory')?.textContent.trim(),
    addr: li.querySelector('.addr p')?.textContent.trim(),
    hours: li.querySelector('.openhour')?.textContent.replace(/\s+/g, ' ').trim(),
    url: li.querySelector('a.moreview')?.href || null })));
}
try { await closeTab(P); } catch (e) {}
return out;
"""


def cmd_near(a) -> int:
    """사진 위치(방문 좌표)를 지도 가운데 두고 카카오맵 검색 — 가까운 가게가 먼저 나온다(11/20 실측: 「음식점」 검색이 반경 수십 m 가게부터)."""
    st = load_state()
    v = st["visits"][a.id]
    kws = a.kws or ["음식점"]
    code = ("const __o = await (async () => {" + NEAR_JS.replace("__ARGS__", json.dumps({"lat": v["lat"], "lng": v["lon"], "kws": kws}, ensure_ascii=False))
            + "})().catch(e => ({error: String(e).slice(0, 300)})); console.log('RESULT=' + JSON.stringify(__o));")
    p = subprocess.run([str(Path.home() / ".local/bin/aside"), "repl", code], cwd="/tmp", capture_output=True, text=True, timeout=150)
    line = next((l for l in p.stdout.splitlines() if l.startswith("RESULT=")), None)
    if not line:
        print("✗ aside repl 결과 없음: " + (p.stdout + p.stderr)[-300:])
        return 2
    res = json.loads(line[7:])
    if "error" in res:
        print("✗ " + res["error"])
        return 2
    for q, items in res.items():
        print(f"== {q}")
        for it in items:
            print(f"  {it['name']} | {it['cate']} | {it['addr']} | {it.get('hours') or '-'} | {it.get('url') or '-'}")
    return 0


def cmd_map(a) -> int:
    """방문 좌표를 가운데 둔 작은 위치 지도(OpenStreetMap 타일, 출처 표기 포함) → visits/<id>/img/<id>_map.jpg"""
    from io import BytesIO
    import urllib.request
    from PIL import Image, ImageDraw
    st = load_state()
    v = st["visits"][a.id]
    lat, lon, z = round(v["lat"], 4), round(v["lon"], 4), a.zoom
    n = 2 ** z
    fx = (lon + 180) / 360 * n
    fy = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    W, H = 900, 560
    cx, cy = fx * 256, fy * 256
    x0, y0 = int(cx - W / 2), int(cy - H / 2)
    img = Image.new("RGB", (W, H), "white")
    for tx in range(x0 // 256, (x0 + W) // 256 + 1):
        for ty in range(y0 // 256, (y0 + H) // 256 + 1):
            req = urllib.request.Request(f"https://tile.openstreetmap.org/{z}/{tx}/{ty}.png",
                                         headers={"User-Agent": "ODDO-blog-staticmap/1.0 (+https://oddoapps.com)"})
            with urllib.request.urlopen(req, timeout=20) as r:
                tile = Image.open(BytesIO(r.read())).convert("RGB")
            img.paste(tile, (tx * 256 - x0, ty * 256 - y0))
            time.sleep(0.3)
    d = ImageDraw.Draw(img)
    px, py = W // 2, H // 2
    d.ellipse([px - 15, py - 44, px + 15, py - 14], fill=(231, 76, 60), outline="white", width=3)
    d.polygon([(px - 11, py - 22), (px + 11, py - 22), (px, py)], fill=(231, 76, 60))
    d.ellipse([px - 5, py - 34, px + 5, py - 24], fill="white")
    if a.label:
        try:
            from PIL import ImageFont
            f = ImageFont.truetype("/System/Library/Fonts/AppleSDGothicNeo.ttc", 26)
        except Exception:
            f = None
        tw = d.textlength(a.label, font=f) if f else len(a.label) * 8
        d.rounded_rectangle([px - tw / 2 - 12, py - 92, px + tw / 2 + 12, py - 54], radius=10, fill="white", outline=(231, 76, 60), width=2)
        d.text((px - tw / 2, py - 88), a.label, fill=(40, 40, 40), font=f)
    att = "© OpenStreetMap contributors"
    try:
        from PIL import ImageFont
        fa = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 15)
    except Exception:
        fa = None
    aw = d.textlength(att, font=fa) if fa else len(att) * 7
    d.rectangle([W - aw - 16, H - 24, W, H], fill=(255, 255, 255))
    d.text((W - aw - 8, H - 21), att, fill=(60, 60, 60), font=fa)
    out = vdir(a.id) / "img"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{a.id}_map.jpg"
    img.save(path, "JPEG", quality=88)
    print("IMG\t" + str(path))
    return 0


def cmd_rotate(a) -> int:
    """사진 n 번을 시계 방향 deg 도 돌려 쓴다(ask 로 보내는 사진·export 사본 둘 다). 이미 export 한 사본도 다시 만든다."""
    st = load_state()
    v = st["visits"][a.id]
    v.setdefault("rot", {})[str(a.n)] = a.deg % 360
    save_state(st)
    dst = vdir(a.id) / "img" / f"{a.id}_{a.n:02d}.jpg"
    if dst.exists():
        print(f"  · 이미 내보낸 사본이 있음 → export {a.id} {a.n} 로 다시 만드세요")
    print(f"ROT {a.id} {a.n} {a.deg % 360}")
    return 0


def cmd_status(_a) -> int:
    st = load_state()
    print(f"CHECKPOINT={st['checkpoint']}")
    for v in sorted(st["visits"].values(), key=lambda x: x["id"]):
        print(f"{v['id']}\t{v['status']}\t{v['from']}\t{len(v['uuids'])}장\t{','.join(v.get('place_hint', [])[:2])}\t{v.get('url', '')}")
    return 0


def cmd_skip(a) -> int:
    st = load_state()
    v = st["visits"][a.id]
    v["status"], v["why"] = "skip", " ".join(a.why)
    shutil.rmtree(vdir(a.id), ignore_errors=True)
    save_state(st)
    print(f"SKIP {a.id}")
    return 0


def cmd_posted(a) -> int:
    st = load_state()
    v = st["visits"][a.id]
    v["status"], v["url"] = "posted", a.url
    if a.name:
        v["name"] = a.name
    v.pop("images", None)
    if v.get("fav_uuids") and not v.get("unfaved"):
        n = set_favorite(v["fav_uuids"], False)       # 대표님 11/30 「올리고나면 올린 글들은 즐겨찾기 해제」
        if n:
            v["unfaved"] = True
            print(f"즐겨찾기 해제 {n}장")
    shutil.rmtree(vdir(a.id), ignore_errors=True)       # 올렸으면 사본은 필요 없다(백업 없이)
    save_state(st)
    print(f"POSTED {a.id} {a.url}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan"); s.add_argument("--no-sync", action="store_true"); s.add_argument("--date", action="append", help="YYYY-MM-DD (찍은 날짜, 여러 번 가능)"); s.set_defaults(f=cmd_scan)
    s = sub.add_parser("status"); s.set_defaults(f=cmd_status)
    s = sub.add_parser("skip"); s.add_argument("id"); s.add_argument("why", nargs="*"); s.set_defaults(f=cmd_skip)
    s = sub.add_parser("ask"); s.add_argument("id"); s.add_argument("questions"); s.add_argument("--photos"); s.set_defaults(f=cmd_ask)
    s = sub.add_parser("assign"); s.add_argument("id", help="방문 id, 맛집 답이 아니면 none"); s.add_argument("uids", type=int, nargs="+"); s.set_defaults(f=cmd_assign)
    s = sub.add_parser("rotate"); s.add_argument("id"); s.add_argument("n", type=int); s.add_argument("deg", type=int, help="시계 방향 0(바로 서 있음 — 확인했다는 표시)·90·180·270"); s.set_defaults(f=cmd_rotate)
    s = sub.add_parser("collect"); s.add_argument("--wait", type=float, default=0); s.set_defaults(f=cmd_collect)
    s = sub.add_parser("export"); s.add_argument("id"); s.add_argument("nums", type=int, nargs="+"); s.set_defaults(f=cmd_export)
    s = sub.add_parser("posted"); s.add_argument("id"); s.add_argument("url"); s.add_argument("--name"); s.set_defaults(f=cmd_posted)
    s = sub.add_parser("favs"); s.add_argument("--no-sync", action="store_true"); s.set_defaults(f=cmd_favs)
    s = sub.add_parser("merge"); s.add_argument("id"); s.add_argument("others", nargs="+"); s.set_defaults(f=cmd_merge)
    s = sub.add_parser("near"); s.add_argument("id"); s.add_argument("kws", nargs="*"); s.set_defaults(f=cmd_near)
    s = sub.add_parser("clip"); s.add_argument("id"); s.add_argument("n", type=int, nargs="?"); s.add_argument("--start", type=float, default=0.0)
    s.add_argument("--len", type=float); s.add_argument("--width", type=int, default=480); s.set_defaults(f=cmd_clip)
    s = sub.add_parser("map"); s.add_argument("id"); s.add_argument("--label", default=""); s.add_argument("--zoom", type=int, default=17); s.set_defaults(f=cmd_map)
    a = ap.parse_args()
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
