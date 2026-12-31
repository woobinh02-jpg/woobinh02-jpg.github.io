"""추적 대상. 줄을 추가·삭제하면 사이트에 그대로 반영됩니다.  티커|이름|분류|지역|단위"""
YAHOO = [l.split("|") for l in """^KS11|코스피|index|KR|pt
^KQ11|코스닥|index|KR|pt
^GSPC|S&P 500|index|US|pt
^IXIC|나스닥|index|US|pt
^NDX|나스닥 100|index|US|pt
^DJI|다우존스|index|US|pt
^SOX|필라델피아 반도체|index|US|pt
^RUT|러셀 2000|index|US|pt
^N225|닛케이 225|index|ASIA|pt
^HSI|항셍|index|ASIA|pt
000001.SS|상하이종합|index|ASIA|pt
^STOXX50E|유로스톡스 50|index|EU|pt
091160.KS|반도체|sector|KR|원
305720.KS|2차전지|sector|KR|원
244580.KS|바이오|sector|KR|원
091180.KS|자동차|sector|KR|원
091170.KS|은행|sector|KR|원
102970.KS|증권|sector|KR|원
140700.KS|보험|sector|KR|원
117700.KS|건설|sector|KR|원
117680.KS|철강|sector|KR|원
117460.KS|에너지화학|sector|KR|원
466920.KS|조선|sector|KR|원
449450.KS|방산|sector|KR|원
487240.KS|AI 전력설비|sector|KR|원
228790.KS|화장품|sector|KR|원
434730.KS|원자력|sector|KR|원
069500.KS|KODEX 200 (코스피200 ETF)|bench|KR|원
229200.KS|KODEX 코스닥150 (ETF)|bench|KR|원
329200.KS|한국 리츠 (TIGER 리츠부동산인프라 ETF)|bench|KR|원
SPY|S&P 500 ETF|bench|US|$
XLK|정보기술|sector|US|$
XLC|커뮤니케이션|sector|US|$
XLY|경기소비재|sector|US|$
XLP|필수소비재|sector|US|$
XLF|금융|sector|US|$
XLI|산업재|sector|US|$
XLV|헬스케어|sector|US|$
XLE|에너지|sector|US|$
XLB|소재|sector|US|$
XLU|유틸리티|sector|US|$
XLRE|부동산|sector|US|$
KRW=X|원/달러|fx|FX|원
JPY=X|엔/달러|fx|FX|엔
EURUSD=X|달러/유로|fx|FX|$
CNY=X|위안/달러|fx|FX|위안
DX-Y.NYB|달러인덱스|fx|FX|pt
CL=F|WTI 유가|commodity|FX|$
BZ=F|브렌트유|commodity|FX|$
NG=F|천연가스|commodity|FX|$
HG=F|구리|commodity|FX|$
GC=F|금|commodity|FX|$
BTC-USD|비트코인|commodity|FX|$
SI=F|은|commodity|FX|$
^VIX|VIX 변동성|risk|US|pt
005930.KS|삼성전자|stock|KR|원
000660.KS|SK하이닉스|stock|KR|원
068270.KS|셀트리온|stock|KR|원
161390.KS|한국타이어앤테크놀로지|stock|KR|원
018880.KS|한온시스템|stock|KR|원
103590.KS|일진전기|stock|KR|원
010060.KS|OCI홀딩스|stock|KR|원
006400.KS|삼성SDI|stock|KR|원
357780.KQ|솔브레인|stock|KR|원
064290.KQ|인텍플러스|stock|KR|원
108490.KQ|로보티즈|stock|KR|원
310210.KQ|보로노이|stock|KR|원
NVDA|엔비디아|stock|US|$
MU|마이크론|stock|US|$
FCX|프리포트 맥모란|stock|US|$
CRL|찰스리버|stock|US|$""".splitlines()]
# 미 재무부 공식 금리: 열 이름 → 표시 이름
TREASURY = [("UST2Y","nominal","2 Yr","미국채 2년"),("UST10Y","nominal","10 Yr","미국채 10년"),("UST30Y","nominal","30 Yr","미국채 30년"),("TIPS10Y","real","10 YR","미 실질금리 10년")]
# 언론사·기관이 직접 제공하는 공식 RSS만 사용
FEEDS = [("연합뉴스","https://www.yna.co.kr/rss/market.xml"),("연합뉴스","https://www.yna.co.kr/rss/economy.xml"),("연합인포맥스","https://news.einfomax.co.kr/rss/allArticle.xml"),
 ("한국경제","https://www.hankyung.com/feed/finance"),("한국경제","https://www.hankyung.com/feed/economy"),("이데일리","https://rss.edaily.co.kr/stock_news.xml"),
 ("서울경제","https://www.sedaily.com/rss/finance"),("미 연준","https://www.federalreserve.gov/feeds/press_all.xml"),("한국은행","https://www.bok.or.kr/portal/bbs/B0000552/news.rss?menuNo=200690"),("미 FDA","https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml"),("엔비디아","https://nvidianews.nvidia.com/releases.xml")]
# 뉴스 분류: 태그 → 제목 키워드
TAGS = {"금리·연준":["연준","FOMC","국채","금리","파월","기준금리","한국은행","금통위","Federal Reserve","FOMC statement"],"환율":["환율","달러-원","달러화","달러 강세","달러 약세","엔화","위안화","엔저"],"물가·경기":["CPI","물가","고용","GDP","PMI","소비자","수출","경기침체","성장률"],
 "지정학·유가":["유가","원유","WTI","공습","중동","이란","러시아","관세","쿠바","호르무즈"],"증시":["코스피","코스닥","뉴욕증시","나스닥","S&P","외국인","증시"],
 "반도체":["반도체","삼성전자","하이닉스","HBM","마이크론","엔비디아","TSMC","D램","낸드"],"2차전지":["2차전지","배터리","삼성SDI","LG에너지솔루션","에코프로","양극재","ESS"],"바이오":["바이오","셀트리온","제약","신약","임상","보로노이","알테오젠","FDA"],
 "자동차":["현대차","기아","자동차","타이어","전기차","한온시스템","테슬라"],"전력·원자력":["전력기기","변압기","전력망","원전","원자력","SMR","일진전기","효성중공업","두산에너빌리티"],"조선·방산":["조선","방산","한화에어로","한화오션","HD현대","LIG","현대로템"],
 "금융":["은행","증권사","보험","금융지주","밸류업"],"태양광·에너지":["태양광","OCI","폴리실리콘","재생에너지"],"로봇":["로봇","휴머노이드","로보티즈"],"구리·금속":["구리","금값","철강","포스코","프리포트"]}
