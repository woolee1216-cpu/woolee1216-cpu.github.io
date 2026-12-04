---
version: 1
slug: "index-html"
primary_target: "index.html"
related_targets: ["build_site.py","posts/index.html"]
---

## Scope
Homepage (index.html, built by build_site.py `build_index`) plus the shared page shell (header, footer, CSS) that every generated page inherits, and the 작업사례 page (posts/index.html) which becomes the full search. Mode: Persuade.

## Audience, job, action
40~50대 픽업·SUV·밴 오너, 휴대폰. Job: 내 차종 작업사례를 찾아보고 믿음이 생기면 전화. Primary action in the first viewport: 작업사례 검색 (차종·작업). Phone call always one tap away. Proof: 190+ real reels and blog posts, refreshed twice a day. Constraints: phone-only contact, no faces, big type, auto-update untouched, `hr/`·orders pages untouched.

## Direction contract
THESIS: The site is a 90s cassette J-card for the shop: every 작업사례 is a track, the track list is searchable by car and job. Refuses the category default of a dark photo hero with a headline, a button, and a row of equal cards.
OWN-WORLD: Cream printed card stock (#f1e7d0) as ground, tape-shell black (#16181a) for spine bars, header and footer, one owned red-orange (#c8402b) for every action, a three-band stripe (teal #1f5a5c, mustard #e2a72e, red-orange) as the J-card's signature band. Black Han Sans for display, Pretendard for reading, big track numerals. Hard edges, ruled lines, printed-card flatness, no gradients, no glass.
STORY: Visitor sees what the shop is (오프로드·하체 전문, 남양주) and a search field set like the card's title block, types or taps PV5, the track list answers with real jobs; trust comes from the count and dates; one tap calls.
FIRST VIEWPORT: Desktop: an opened J-card spread under a black spine bar. Left panel: kicker "SIDE A 오프로드·하체 / SIDE B 타이어·정비", H1 "마지막에 찾는 오프로드·하체 전문", the search field with car and job chips beneath, the stripe band, the red phone action. Right panel: numbered track list of the newest 작업사례 with thumbnails and dates; it becomes the live result list while typing. Mobile: title, search, chips, first tracks; a fixed bottom phone bar.
FORM: Candidate 7 of 7 (cassette J-card), seed:825ab51da814c685. Signature interaction: search-as-tracklist, chips act as side/track filters, rows re-number on every query. Motion grammar: a single fast-forward wipe of the stripe band when results change; rows settle in a short stagger once; all disabled under reduced motion.
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Raises
- From the silkscreen poster: colour fields own whole regions without fear (stripe band and black spine are full-width structural bands, not accents).
- From the single-hue program: red-orange is the one owned action colour everywhere, never a second CTA colour.

## Unresolved
- Hero photo: newest work photo still rotates in automatically; placed inside the card as the cover photo, not a full-bleed backdrop.
