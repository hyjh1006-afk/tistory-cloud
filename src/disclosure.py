# -*- coding: utf-8 -*-
"""쿠팡 파트너스 대가성 고지 — 글 맨 끝에 「그림」 한 장 (의존성 없음: 발행 스크립트들이 그대로 import 한다).

2026-11-28 대표님: 「글 맨 앞에 쿠팡 파트너스 문구 붙는게 좀 오바 … 글 검색하면 저게 맨 위에 뜨는건데 키워드가 들어가야할 자리에」
→ 「맨 아래 그림으로 붙이자」 → 「지금까지 올라간건 놔두고 앞으로 올리는 글만」.
(11/22~11/28 에 올린 글은 맨 위 글자 상자 그대로 둔다. 검색 요약(og:description)은 본문 글자만 가져가므로 그림이면 안 잡힌다.)
발행 스크립트가 원고 끝의 <p>[[DISC]]</p> 자리에 assets/coupang_disclosure.png 를 툴바 「첨부 → 사진」으로 올리고,
저장 직전 「마지막 블록이 그 그림인가」를 본다(파일 이름 data-filename=coupang_disclosure.png 로 알아본다).
"""
from __future__ import annotations

import re
from pathlib import Path

DISCLOSURE_TEXT = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
DISC_HOLDER = "[[DISC]]"
DISC_PNG = str(Path(__file__).resolve().parent.parent / "assets" / "coupang_disclosure.png")
DISC_FNAME = "coupang_disclosure.png"
# 저장 직전 확인(편집기 안 JS): 글자·그림이 있는 마지막 블록에 고지 그림이 있는가
DISC_LAST_JS = ("(() => { const b = tinymce.get('editor-tistory').getBody();"
                " const ks = [...b.children].filter(e => (e.textContent || '').trim() || e.querySelector('img'));"
                " const L = ks[ks.length - 1]; return !!L && !!L.querySelector('img[data-filename*=\"coupang_disclosure\"]'); })()")


def has_coupang(html: str) -> bool:
    return "link.coupang.com" in (html or "") or "coupang.com/vp/" in (html or "")


def ensure_disclosure(html: str) -> str:
    """쿠팡 링크가 있으면 글 맨 끝에 고지 그림 자리(<p>[[DISC]]</p>)를 둔다. 예전 글자 고지(맨 위 상자·맨 밑 회색 줄)는 지운다."""
    if not has_coupang(html):
        return html
    html = re.sub(r'\s*<blockquote[^>]*>\s*' + re.escape(DISCLOSURE_TEXT) + r'\s*</blockquote>\s*', "\n", html)
    html = re.sub(r'\s*<p[^>]*>\s*' + re.escape(DISCLOSURE_TEXT) + r'\s*</p>', "", html)
    if DISC_HOLDER in html:
        return html
    return html.rstrip() + f"\n<p>{DISC_HOLDER}</p>"
