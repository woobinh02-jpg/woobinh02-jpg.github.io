# Market Screener

사이트: https://woobinh02-jpg.github.io

한국·미국 시장 데이터를 모으고, 가설을 세워 자동으로 검증하는 개인 웹사이트입니다. API 키는 선택입니다.

## 인터넷에 올리기 (GitHub Pages, 무료)

1. GitHub에서 새 저장소를 **Public**으로 만들고 이 폴더의 파일을 모두 올립니다. `.github` 폴더도 함께 올려야 합니다.
2. 저장소의 **Settings > Pages > Source**를 **GitHub Actions**로 바꿉니다.
3. **Actions > 데이터 갱신과 배포 > Run workflow**를 누릅니다.
4. 실행이 끝나면 `https://아이디.github.io/저장소이름/`에서 열립니다. 이후 평일에 약 30분마다 갱신됩니다.

## 내 컴퓨터에서 보기

```
python pipeline/collect.py
python pipeline/news.py
python pipeline/econ.py
python pipeline/dart.py
python pipeline/calendar_kst.py
cd pipeline && python -m thesis.run
python -m http.server 8000 -d web
```

브라우저에서 `http://localhost:8000`을 엽니다.

## 인증키 (선택)

저장소의 **Settings > Secrets and variables > Actions**에서 등록합니다. 코드나 채팅에는 적지 마세요.

| 이름 | 발급처 | 채워지는 것 |
|---|---|---|
| `DART_API_KEY` | opendart.fss.or.kr | 관심종목 공시, 분기 실적 |
| `ECOS_API_KEY` | ecos.bok.or.kr/api | 국고채·기준금리, 한국 물가·수출·실업률, 외국인 수급 |
| `FRED_API_KEY` | fredaccount.stlouisfed.org/apikeys | 미국 물가·고용·소비 |

없으면 해당 칸만 비고 나머지는 정상 작동합니다. 경제 일정은 2027년분이 들어 있어 해마다 `pipeline/calendar_kst.py`를 고쳐야 합니다.

## 고치는 곳

| 바꾸고 싶은 것 | 파일 |
|---|---|
| 관심종목, 섹터, 지표, 뉴스 출처와 분류 단어 | `pipeline/universe.py` |
| 자동 가설 규칙 | `pipeline/thesis/rules.py` (바꾸면 `ver`도 올림) |
| 뉴스로 세운 가설 | `pipeline/analyst.json` |
| 섹터 대표 종목, 종목별 설명과 신호 | `web/data/config.json` |
| 화면 | `web/js/`, `web/style.css` |

## 가설 판정 규칙

- **사전 검증**: 최근 2년에서 같은 조건이 나온 겹치지 않는 사례를 모읍니다. 8회 이상, 적중률 55% 이상, 평소 확률보다 5%p 이상 높고 평균 성과가 플러스면 통과합니다.
- **보류**: 사례가 부족하거나, 우위가 약하거나, 지금 조건이 충족되지 않은 가설입니다.
- **기각**: 과거 적중률이 45% 미만인 가설입니다.
- **검증 중**: 통과한 가설과 뉴스 가설을 시작일 종가부터 5 또는 10거래일 추적합니다. 기준과 기한은 바꾸지 않습니다.
- **확인·불일치**: 기한의 확정 종가로 판정합니다. 장중 값은 쓰지 않습니다.

`web/data/thesis/state.json`이 가설과 판정 기록입니다. `web/data/hypotheses.json`은 개편 전 기록이며 읽기만 합니다.

## 알아둘 점

- 시세는 Yahoo Finance의 비공식 경로를 쓰므로 지연되거나 막힐 수 있습니다. 실패한 지표는 이전 값을 유지합니다.
- 외국인 수급은 한국은행 ECOS의 시장 전체 합계입니다. 증권사 API의 종목별 수급은 재배포가 제한되어 공개 사이트에 넣지 않습니다.
- 가설 여러 개를 같은 2년 자료로 시험하므로 우연히 통과하는 것이 섞일 수 있습니다.

## 주도주 탐색기와 개인 기록
- 화면: `web/index.html` + `web/js/`(`main` 주소·이벤트, `core` 공통 도우미와 기존 화면, `calc` 산식, `data` 자료, `store` 개인 기록, `chart` 차트, `home`·`scan`·`compare`·`watch`·`sector`·`stock`·`notes`·`settings` 화면)
- 수집·계산: `pipeline/scan/`(`source` 종목군·시세, `score` 점수, `stage` 단계, `build` 섹터·성과, `run` 저장), `pipeline/dart_all.py` 국내 공시·실적
- 종목 추가: `pipeline/scan/universe_kr.txt`의 섹터 줄에 `코드.KS 이름` 추가 후 커밋
- 관심목록·가설·매매 기록은 브라우저에만 저장. 설정 화면에서 JSON으로 백업

### 내 컴퓨터에서 실행
```
pip install "numpy>=2,<3"
python pipeline/collect.py && python pipeline/news.py
cd pipeline && python -m scan.run && cd ..
python -m http.server 8123 -d web      # http://localhost:8123
```
### 시험
```
python -m unittest discover -s tests   # 수집·점수·단계
node --test                            # 화면 계산·저장소
python tests/ui.py                     # 브라우저 동작(playwright 필요, 위 서버를 켠 상태)
```
### 되돌리기
문제가 생긴 커밋을 `git revert <커밋>`으로 되돌려 push하면 이전 화면이 다시 배포된다. `web/data/scan/hist/`는 그날의 기록이므로 지우지 않는다.

문서: [진행 상황](docs/PROGRESS.md), [요구사항 체크리스트](docs/CHECKLIST.md), [산식](docs/METHOD.md), [데이터·API](docs/DATA_API.md)

## 개인용(내 PC 전용)
`desk/`와 `setup/`은 같은 화면을 내 노트북에서 혼자 쓰기 위한 로컬 서버·수급 수집·백업이다. 설치와 사용법은 [docs/DESK.md](docs/DESK.md). 개인 자료·수급·백업·인증키는 이 저장소와 배포 결과에 들어가지 않는다.
