# SOXL/SOXS 추천 프로그램

매일 저녁 8시 이후 `update.bat`을 더블클릭하면:
1. Yahoo Finance에서 최신 가격을 받고 (`fetch_data.py`)
2. 오늘 밤 추천과 백테스트를 다시 계산해서 (`build.py`, `engine.py`, `prem.py`)
3. `site/index.html` 달력 페이지를 열어요.

- 20:30 방식: 20:30 KST 매수 → 다음날 08:00 KST 매도
- 정규장 방식: 시가 매수 → 종가 매도 (23:30 이후 다시 실행하면 시초가 갭 반영)
- exp*.py: 로직 후보 비교 실험 기록

규칙 기반 모델의 참고 신호이며 투자 권유가 아닙니다.

## 핸드폰에서 보기
GitHub Actions가 평일 20:05, 23:45(KST)에 자동으로 데이터를 받고 계산해서 GitHub Pages에 올려요.
폰 Chrome에서 Pages 주소를 열고 메뉴 → "홈 화면에 추가"를 누르면 앱처럼 쓸 수 있어요.
