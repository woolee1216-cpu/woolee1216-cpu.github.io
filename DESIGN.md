---
name: 검정 프리미엄 (Dark premium workshop)
direction: 해외 오프로드·자동차 브랜드(AEV·파이어스톤·타이어랙)식 정석을 제대로 — 첫 화면은 최근 실제 작업 사진 여러 장을 가로로 깐 띠 위에 큰 제목과 '내 차로 찾기' 검색, 결과는 사진 카드
history: 2026-12-04 카세트 속지(seed:825ab51da814c685) 시안 → 사장님 "너무 올드" → 검정 프리미엄으로 교체
colors:
  bg: "#0c0e0f"          # 바탕
  surface1: "#15181a"    # 교대 구역·상자
  surface2: "#1d2124"    # 버튼·사진 자리·작은 꼬리표
  surface2-hover: "#262b2f"
  line: "#2c3236"        # 테두리·구분선
  ink: "#f4f2ee"         # 본문·제목
  ink2: "#bdb7ad"        # 보조 글씨 (바탕 대비 9:1)
  lede: "#e2ddd4"        # 첫 화면 소개 글
  accent: "#ff6a2a"      # 주황: 전화·주요 행동·강조 단어 (검정 글씨 #111111 와 짝)
  accent-hover: "#ff8752"
  on-accent: "#111111"
  ember-1: "#2a1a12"     # 오프로드 상자 따뜻한 바탕
  ember-2: "#4a2c1c"     # 오프로드 상자 테두리
  search-field: "#f4f2ee" # 검색칸 바탕 (안쪽 글씨 #111111, 안내 글씨 #5f5a52)
  search-button: "#111111"
  search-button-hover: "#2a2a2a"
  photo-black: "#000000" # 사진 띠 뒤
  overlay: "rgba(5,6,7,.94)" # 영상 재생 창 뒤
  embed-white: "#ffffff" # 인스타 재생 칸 바탕
type:
  family: "Pretendard Variable (jsdelivr v1.3.9) 한 가족"
  weights: "본문 400·보조 600·버튼 700~800·큰 제목 900"
  scale: "h1 clamp(44px,7vw,96px) -0.045em · h2 clamp(32px,3.8vw,52px) · 카드 제목 17px · 본문 18px · 보조 14~16px"
radius: "999px (버튼·칩·검색칸·꼬리표), 14px (사진 카드), 18~20px (상자)"
motion: "카드 12px 내려앉기 40ms 간격 0.6s cubic-bezier(.16,1,.3,1) / 사진 확대 1.045 / reduced-motion이면 끔"
---

# 검정 프리미엄

## 원칙
- 첫 화면은 진짜 작업 사진이 주인공: 최신 릴스 표지 5장(휴대폰 3장)을 가로 띠로, 왼쪽은 진하게 덮어 제목을 읽히게.
- 주황(accent)은 한 가지 뜻: 전화 상담·주요 행동·제목 강조 한 단어. 두 번째 강조색 없음.
- 전화 버튼은 PC·휴대폰 모두 화면 맨 위 머리줄 오른쪽 (사장님 지정).
- 작업사례는 사진 카드(4:5) + 두 줄 제목 + 날짜, 영상이면 재생 꼬리표. 누르면 그 자리에서 재생.
- 얼굴 앞세우기·댓글/DM 유도·010-2113-8734·이모지 아이콘 금지 (아이콘은 직접 그린 SVG).

## 검색
build_site.py 가 search.json·search.js 를 만듦. 홈은 첫 화면 검색칸+칩이 바로 아래 '최근 작업' 8칸을 바꿈(data-search-root), 작업사례 페이지는 30칸씩+더 보기, 주소에 ?q=&c=&j=.

## 방문자 수
site_config.json 의 ga4_id 에 구글 애널리틱스 측정 ID를 넣으면 모든 페이지에 붙고, 전화 버튼 클릭을 phone_call 로 셈.
