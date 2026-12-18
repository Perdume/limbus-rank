"""V9 외부 평가 대조: 웹에서 모은 커뮤니티 티어표를 우리 인격 id 에 맞춰 tests/verify/_v9_external_tiers.json 으로 남긴다.

- 원문 줄(티어, 수감자, 이름)은 2026-12-18 에 WebFetch 로 읽은 그대로 아래 RAW_* 에 적었다(오타 포함).
- 맞추기: 수감자 이름을 한국어로 바꾼 뒤 같은 수감자 안에서 이름을 정규화해 정확히 맞추고,
  안 되면 ALIAS(사람이 확인한 별칭·오타), 그래도 안 되면 difflib 유사도 0.9 이상(결과를 사람이 확인, 'fuzzy' 표시).
  못 맞춘 줄은 unmapped 에 이유와 함께 남긴다.
- 짝 인격: 쐐기 사무소 해결사 싱클레어(11017)는 우리 표에서 돈키호테(10316) 한 행으로 합쳐져 있어 10316 으로 보낸다.
- 네트워크를 쓰지 않는다. 실행: python tools/verify/v9_build_snapshot.py
"""
import difflib
import json
import os
import re
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "tests", "verify", "_v9_external_tiers.json")
ACCESSED = "2026-12-18"

SINNER_EN = {
    "yi sang": "이상", "yi-sang": "이상", "faust": "파우스트", "don quixote": "돈키호테", "dox quixote": "돈키호테",
    "ryoshu": "료슈", "ryōshū": "료슈", "meursault": "뫼르소", "meusault": "뫼르소", "hong lu": "홍루", "hing lu": "홍루",
    "heathcliff": "히스클리프", "ishmael": "이스마엘", "ishamel": "이스마엘", "rodion": "로쟈", "rodio": "로쟈",
    "sinclair": "싱클레어", "outis": "오티스", "gregor": "그레고르",
}
PAIR = {11017: 10316}  # 쐐기 사무소 해결사: 우리 표에서 한 행

# ---------------------------------------------------------------------------
# 원문 1: gamsgo 한국어 블로그 (2026-11-17 게시, 본문 표시 2026/11/19). S 10, A 17, B 35, C 66, D 67(읽힌 줄 65).
# 기준(페이지 문구): 일반적인 고난도 전투에서의 성능, 합 승리 안정성과 피해량, 상태이상 중심 덱 기여도.
# ---------------------------------------------------------------------------
RAW_GAMSGO = """
S|이상|거미집 검지 아비
S|오티스|쐐기 사무소 대표
S|료슈|거미집의 검
S|그레고르|새벽 사무소 대표
S|파우스트|흑수 - 묘 필두
S|파우스트|새벽 사무소 해결사
S|돈키호테|오트쿠튀르:: 르누아르 브랜드 매니저
S|홍루|홍원 군주
S|료슈|로보토미 E.G.O:: 잔향・외로움
S|싱클레어|오트쿠튀르:: 르루주 붉은 신
A|오티스|거미집 중지 아비
A|이상|로보토미 E.G.O:: 엄숙한 애도
A|료슈|오트쿠튀르:: 르누아르 신발관
A|오티스|LCA 우제트 선봉 3팀 팀장
A|이상|흑수 - 오 필두
A|홍루|거미집 약지 아비
A|로쟈|로보토미 E.G.O:: 눈물로 벼려낸 검
A|로쟈|오트쿠튀르:: 수선실
A|홍루|오트쿠튀르:: 르누아르 3F 방송실
A|로쟈|거미집 엄지 아비
A|싱클레어|새벽 사무소 해결사
A|돈키호테|쐐기 사무소 해결사
A|히스클리프|오트쿠튀르:: 르루주 바느질의 왕
A|로쟈|흑수 - 사
A|뫼르소|로보토미 E.G.O:: 호넷〖변조〗
A|이스마엘|정사무소 대표
A|싱클레어|쐐기 사무소 해결사
B|그레고르|밤의 송곳 카피타노
B|이스마엘|오트쿠튀르:: 르루주 부티크
B|히스클리프|중지 작은 형님
B|히스클리프|마침표 사무소 해결사
B|돈키호테|검지 대행자 - 개화 E.G.O:: 대행
B|파우스트|검지 수행자: 〖쪽지〗
B|돈키호테|흑수 - 미
B|히스클리프|거미집 엄지 제자
B|그레고르|로보토미 E.G.O:: 램프
B|파우스트|거미집 약지 제자
B|료슈|N사 E.G.O:: 경멸, 경외
B|뫼르소|동부 엄지 카포IIII
B|이스마엘|거미집 중지 제자
B|그레고르|LCE E.G.O:: AEDD
B|이상|남부 리우 협회 3과
B|돈키호테|로보토미 E.G.O:: 사랑과 증오의 이름으로
B|홍루|마침표 사무소 대표
B|홍루|S사 추노꾼
B|이스마엘|피쿼드호 선장
B|이스마엘|LCD 현장추리팀
B|료슈|홍원 방랑무사
B|오티스|T사 3등급 강력징수직 직원
B|료슈|흑수 - 묘
B|파우스트|LCE E.G.O:: 홍염살
B|오티스|워더링하이츠 치프 버틀러
B|홍루|콩콩이파 두목
B|히스클리프|R사 제 4무리 토끼팀
B|돈키호테|검계 살수
B|홍루|갈고리 사무소 해결사
B|이스마엘|LCCB 대리
B|히스클리프|멀티크랙 사무소 해결사
B|로쟈|T사 2등급 징수직 직원
B|뫼르소|중지 작은 아우
B|이상|피쿼드호 일등 항해사
B|이상|LCE E.G.O:: 초롱
C|이상|개화 E.G.O:: 동백
C|이상|LCE E.G.O:: 차원찢개
C|이상|약지 점묘파 스튜던트
C|이상|W사 3등급 정리 요원
C|이상|남부 디에치 협회 4과
D|이상|N사 E.G.O:: 흉탄
D|이상|검계 살수
D|이상|남부 세븐 협회 6과
D|이상|어금니 사무소 해결사
D|이상|LCB 수감자
C|파우스트|검계 살수
C|파우스트|로보토미 E.G.O:: 후회
C|파우스트|쥐는 자
C|파우스트|동부 시 협회 3과
C|파우스트|멀티크랙 사무소 대표
C|파우스트|남부 세븐 협회 4과
C|파우스트|남부 츠바이 협회 4과
C|파우스트|워더링하이츠 버틀러
D|파우스트|살아남은 로보토미 직원
D|파우스트|W사 2등급 정리 요원
D|파우스트|LCB 수감자
C|돈키호테|라만차랜드 실장
C|돈키호테|동부 섕크 협회 3과
C|돈키호테|T사 3등급 징수직 직원
C|돈키호테|중지 작은 아우
C|돈키호테|N사 중간 망치
C|돈키호테|W사 3등급 정리 요원
C|돈키호테|로보토미 E.G.O:: 초롱
D|돈키호테|남부 섕크 협회 5과 부장
D|돈키호테|남부 시 협회 5과 부장
D|돈키호테|LCB 수감자
C|료슈|로보토미 E.G.O:: 적안・참회
C|료슈|료. 고. 파. 주방장
C|료슈|W사 3등급 정리 요원
C|료슈|남부 세븐 협회 6과
C|료슈|20구 유로지비
D|료슈|에드가 가문 치프 버틀러
D|료슈|흑운회 와카슈
D|료슈|남부 리우 협회 4과
D|료슈|LCCB 대리
D|료슈|LCB 수감자
C|뫼르소|검계 우두머리
C|뫼르소|약지 야수파 스튜던트
C|뫼르소|라만차랜드 왕자
C|뫼르소|서부 섕크 협회 3과
D|뫼르소|남부 디에치 협회 4과 부장
D|뫼르소|R사 제 4무리 코뿔소팀
D|뫼르소|N사 큰 망치
D|뫼르소|W사 2등급 정리 요원
D|뫼르소|데드레빗츠 보스
D|뫼르소|장미스패너 공방 해결사
D|뫼르소|남부 리우 협회 6과
D|뫼르소|LCB 수감자
C|홍루|20구 유로지비
C|홍루|흑운회 와카슈
C|홍루|송곳니 사냥 사무소 해결사
D|홍루|동부 섕크 협회 3과
D|홍루|R사 제 4무리 순록팀
D|홍루|남부 디에치 협회 4과
D|홍루|K사 3등급 적출직 직원
D|홍루|W사 2등급 정리 요원
D|홍루|남부 리우 협회 5과
D|홍루|LCB 수감자
C|히스클리프|W사 4등급 정리 요원 - CCA
C|히스클리프|와일드헌트
C|히스클리프|흑수 - 유 필두
C|히스클리프|남부 외우피 협회 3과
C|히스클리프|피쿼드호 작살잡이
C|히스클리프|흑운회 와카슈
D|히스클리프|로보토미 E.G.O:: 여우비
D|히스클리프|N사 작은 망치
D|히스클리프|남부 세븐 협회 4과
D|히스클리프|남부 시 협회 5과
D|히스클리프|LCB 수감자
C|이스마엘|가주 후보
C|이스마엘|흑운회 부조장
C|이스마엘|에드가 가문 버틀러
C|이스마엘|R사 제 4무리 순록팀
C|이스마엘|남부 리우 협회 4과
D|이스마엘|서부 츠바이 협회 3과
D|이스마엘|어금니 보트 센터 해결사
D|이스마엘|로보토미 E.G.O:: 출렁임
D|이스마엘|남부 시 협회 5과
D|이스마엘|LCB 수감자
C|로쟈|남부 리우 협회 4과 부장
C|로쟈|약지 야수파 도슨트
C|로쟈|장미스패너 공방 대표
C|로쟈|흑운회 와카슈
C|로쟈|N사 중간 망치
C|로쟈|남부 디에치 협회 4과
C|로쟈|라만차랜드 공주
D|로쟈|R사 제 4무리 순록팀
D|로쟈|북부 제뱌찌 협회 3과
D|로쟈|남부 츠바이 협회 5과
D|로쟈|LCCB 대리
D|로쟈|LCB 수감자
C|싱클레어|거미집 소지 제자
C|싱클레어|동부 엄지 솔다토II
C|싱클레어|흑수 - 유
C|싱클레어|쥐어들 자
C|싱클레어|중지 작은 아우
C|싱클레어|북부 제뱌찌 협회 3과
C|싱클레어|남부 섕크 협회 4과 부장
C|싱클레어|검계 살수
D|싱클레어|로보토미 E.G.O:: 홍적
D|싱클레어|어금니 보트 센터 해결사
D|싱클레어|마리아치 보스
D|싱클레어|남부 츠바이 협회 6과
D|싱클레어|서부 츠바이 협회 3과
D|싱클레어|LCB 수감자
C|오티스|로보토미 E.G.O:: 마탄
C|오티스|라만차랜드 이발사
C|오티스|흑수 - 묘
C|오티스|어금니 사무소 해결사
C|오티스|G사 부장
D|오티스|W사 3등급 정리 요원 팀장
D|오티스|남부 세븐 협회 6과 부장
D|오티스|검계 살수
D|오티스|약지 점묘파 스튜던트
D|오티스|남부 섕크 협회 4과
D|오티스|LCB 수감자
C|그레고르|불주먹 사무소 생존자
C|그레고르|흑수 - 사
C|그레고르|에드가 가문 승계자
D|그레고르|라만차랜드 신부
D|그레고르|남부 츠바이 협회 4과
D|그레고르|쌍갈고리 해적단 부선장
D|그레고르|G사 일등대리
D|그레고르|료. 고. 파. 조수
D|그레고르|흑운회 부조장
D|그레고르|남부 리우 협회 6과
D|그레고르|장미스패너 공방 해결사
D|그레고르|LCB 수감자
"""

# ---------------------------------------------------------------------------
# 원문 2: Pocket Gamer 영문 티어표 (페이지 머리 "Updated on December 16th, 2026 - Version: 1.121.0").
# 티어 S+, S, A, B, C. 역할 구분 없음. 같은 인격이 두 번 나오는 줄이 있다(원문 그대로 둠).
# ---------------------------------------------------------------------------
RAW_POCKETGAMER = """
S+|Ishmael|Tears of the Tarnished Blood
S+|Outis|Wedge Office Rep
S+|Sinclair|Haute Couture::The Crimson God of Le Rouge
S+|Outis|The House of Spiders: The Middle Nursefather
S+|Yi Sang|The House of Spiders: The Index Nursefather
S+|Sinclair|The Pinky Apprentice
S+|Ryoshu|Drifting Blade
S+|Ryoshu|Lobotomy E.G.O::Red Eyes & Penitence
S+|Heathcliff|R Corp. 4th Pack Rabbit
S+|Ryoshu|Blade of the House of Spiders
S+|Outis|The House of Spiders: The Middle Nursefather
S+|Heathcliff|The House of Spiders: The Thumb Apprentice
S+|Heathcliff|Full-Stop Office Fixer
S+|Heathcliff|Wild Hunt
S+|Meursault|The Thumb East Capo IIII
S+|Ishmael|Jeong's Office Rep
S+|Heathcliff|Heishou Pack - You Branch Adept
S+|Ishmael|Zwei. Assoc. West Section 3
S+|Rodion|Dieci Assoc. South Section 4
S+|Don Quixote|T Corp. Class 3 Collection Staff
S+|Rodion|The Princess of La Manchaland
S+|Sinclair|The One Who Shall Grip
S+|Faust|Heishou Pack - Mao Branch Adept
S+|Don Quixote|The Manager of La Manchaland
S+|Yi Sang|Lobotomy E.G.O::Solemn Lament
S+|Meursault|Blade Lineage Mentor
S+|Ishmael|The Pequod Captain
S+|Gregor|Firefist Office Survivor
S+|Yi Sang|W Corp. L3 Cleanup Agent
S+|Ishmael|Kurokumo Clan Captain
S+|Ryoshu|N Corp. E.G.O::Contempt, Awe
S+|Yi Sang|Effloresced E.G.O::Spicebush
S+|Ryoshu|W Corp. L3 Cleanup Agent
S+|Yi Sang|The Ring Pointillist Student
S+|Rodion|Dieci South Section 4
S+|Outis|Lobotomy E.G.O::Magic Bullet
S+|-|E.G.O Target Extraction
S|Meursault|Heishou Pack - Si Branch Adept
S|Sinclair|Night Drifter of the Drunken Palm
S|Yi Sang|Haute Couture::Le Noir B3F Drying Room
S|Gregor|Haute Couture::Le Rouge B2F Skein Nest
S|Sinclair|Wedge Office Fixer
S|Don Quixote|Wedge Office Fixer
S|Gregor|Dawn Office Rep
S|Faust|Dawn Office Fixer
S|Heathcliff|The Middle Big Brother
S|Rodion|The House of Spiders: The Thumb Nursefather
S|Hong Lu|S Corp. Ch'unokkun
S|Ishmael|LCD OSIR Team
S|Ryoshu|Lobotomy E.G.O::Faint Aroma & Solitude
S|Sinclair|The House of Spiders: The Pinky Apprentice
S|Meursault|Lobotomy E.G.O::Hornet (Alteration)
S|Meursault|The Ring Fauvist Student
S|Yi Sang|Heishou Pack - Wu Branch Adept
S|Gregor|Night Awls Capitano
S|Sinclair|The Thumb East Soldato II
S|Don Quixote|Heishou Pack - Wei Branch
S|Ryoshu|Edgar Family Chief Butler
S|Ryoshu|Drifting Blade of Hongyuan
S|Ishmael|Family Hierarch Candidate
S|Ishmael|R Corp. 4th Pack Reindeer
S|Rodion|The Ring Fauvist Docent
S|Ishmael|The Middle Apprentice
S|Heathcliff|W Corp. L4 Cleanup Agent - CCA
S|Heathcliff|Öufi Assoc. South Section 3
S|Sinclair|Heishou Pack - You Branch
S|Outis|Heishou Pack - Mao Branch
S|Don Quixote|W Corp. L3 Cleanup Agent
S|Yi Sang|Liu Association South Section 3
S|Hong Lu|K Corp. Class 3 Excision Staff
S|Ishmael|Bygone Days
S|Rodion|The Princess of La Manchaland
S|Don Quixote|Blade Lineage Salsu
S|Heathcliff|Kurokumo Clan Wakashu
S|Rodion|Devyat' North Section 3
S|Ishmael|LCCB Assistant Manager
S|Ishmael|Liu South Section 4
S|Faust|LCE E.G.O::Ardor Blossom Star
S|Faust|Lobotomy Corp. Remnant
S|Sinclair|Devyat' North Section 3
S|Hong Lu|Tingtang Gang Gangleader
S|Yi Sang|Effloresced E.G.O::Spicebush
S|Hong Lu|District 20 Yurodivy
S|Ishmael|Molar Boatworks Fixer
S|Gregor|Zwei Association South Section 4
A|Hong Lu|Haute Couture:: Le Noir 3F Public Adress Room
A|Hong Lu|The Sword Sharpened with Tears
A|Don Quixote|Haute Couture::Le Noir Brand Manager
A|Gregor|Move-in Reg.
A|Hong Lu|Cinq Assoc. East Section 3
A|Gregor|Lobotomy E.G.O:: Lamp
A|Sinclair|Heishou Pack - You Branch
A|Outis|T Corp. Class 3 VDCU Staff
A|Heathcliff|Seven South Section 4
A|Faust|Shi Assoc. East Section 3
A|Sinclair|The Middle Little Brother
A|Hong Lu|R Corp. 4th Pack Reindeer
A|Faust|Seven South Section 4
A|Ryoshu|District 20 Yurodivy
A|Yi Sang|Blade Lineage Salsu
A|Ryoshu|R.B. Chef de Cuisine
A|Yi Sang|The Pequod First Mate
A|Outis|LCB Sinner
A|Ryoshu|Kurokumo Clan Wakashu
A|Rodion|Kurokumo Clan Wakashu
A|Faust|Blade Lineage Salsu
A|Hong Lu|Kurokumo Clan Wakashu
A|Outis|Wuthering Heights Chief Butler
A|Sinclair|Lobotomy E.G.O.:Red Sheet
A|Outis|Molar Office Fixer
A|Meursault|Dieci Assoc. South Section 4 Director
A|Yi Sang|Molar Office Fixer
A|Gregor|G Corp. Manager Corporal
A|Outis|G Corp. Head Manager
A|Meursault|R Corp. 4th Pack Rhino
A|Faust|W Corp. L2 Cleanup Agent
A|Don Quixote|Cinq Association South Section 5 Director
A|Don Quixote|Shi Association South Section 5 Director
A|Ishmael|Shi Association South Section 5
A|Rodion|Rosespanner Workshop Rep.
A|Gregor|Rosespanner Workshop Fixer
A|Faust|The One Who Grips
A|Yi Sang|Seven Association South Section 6
A|Ryoshu|Seven Association South Section 6
A|Outis|Seven Association South Section 6 Director
A|Gregor|Liu Association South Section 6
A|Hong Lu|Liu Association South Section 5
B|Rodion|Haute Couture::Alteration Shop
B|Faust|Zwei Association South Section 4
B|Meursault|Liu Association South Section 6
B|Meursault|W Corp. L2 Cleanup Agent
B|Hong Lu|W Corp. L2 Cleanup Agent
B|Hong Lu|Fanghunt Office Fixer
B|Yi Sang|Dieci Assoc. South Section 4
B|Heathcliff|Shi Association South Section 5
B|Yi Sang|LCE E.G.O::Lantern
B|Meursault|Rosespanner Workshop Fixer
B|Rodion|N Corp. Mittelhammer
B|Heathcliff|N Corp. Kleinhammer
B|Heathcliff|LCB Sinner
B|Heathcliff|Lobotomy E.G.O.:Sunshower
B|Meursault|Dead Rabbits Boss
B|Sinclair|Molar Boatworks Fixer
B|Sinclair|Blade Lineage Salsu
B|Meursault|N Corp. Groẞhammer
C|Ryoshu|Haute Couture::Le Noir Footwear Hall
C|Rodion|Zwei South Section 5
C|Sinclair|Zwei Association South Section 6
C|Gregor|R.B. Sous-chef
C|Sinclair|Los Mariachis Jefe
C|Ishmael|Lobotomy E.G.O.:Sloshing
C|Outis|Blade Lineage Cutthroat
C|Rodion|LCCB Assistant Manager
C|Yi Sang|LCB Sinner
C|Sinclair|LCB Sinner
C|Ryoshu|LCB Sinner
C|Rodion|LCB Sinner
C|Hong Lu|LCB Sinner
C|Gregor|LCB Sinner
C|Meursault|LCB Sinner
C|Faust|LCB Sinner
C|Ishmael|LCB Sinner
C|Don Quixote|LCB Sinner
C|Don Quixote|N Corp. Mittelhammer
"""

# ---------------------------------------------------------------------------
# 원문 3 (보조, 오래됨): Beebom 영문 티어표 (2026-06-23 게시·수정). SSS 5, SS 12, S 58, A 15, B 31, C 42, D 13.
# 2026-06-23 뒤에 나온 인격(새벽 사무소, 시즌 8 오트쿠튀르 등)은 없다. 최근 목록(2026-10 이후)이 아니라 보조로만 쓴다.
# ---------------------------------------------------------------------------
RAW_BEEBOM = """
SSS|Ryoshu|Blade of the House of Spiders
SSS|Faust|Heishou Pack – Mao Branch
SSS|Yi Sang|The House of Spiders: The Index Nursefather
SSS|Outis|The House of Spiders: The Middle Nursefather
SSS|Hong Lu|The Lord of Hongyuan
SS|Heathcliff|Heishou Pack – You Branch Adept
SS|Ishmael|Jeong's Office Rep
SS|Don Quixote|Lobotomy E.G.O::In the Name of Love and Hate
SS|Don Quixote|The Index Proxy – Effloresced E.G.O::Procuration
SS|Don Quixote|The Manager of La Manchaland
SS|Meursault|The Thumb East Capo IIII
SS|Yi Sang|LCE E.G.O::Lantern
SS|Ryoshu|Lobotomy E.G.O::Faint Aroma & Solitude
SS|Outis|Lobotomy E.G.O::Magic Bullet
SS|Rodion|Lobotomy E.G.O::The Sword Sharpened with Tears
SS|Hong Lu|The House of Spiders: The Ring Nursefather
SS|Heathcliff|The Middle Big Brother
S|Meursault|Blade Lineage Mentor
S|Sinclair|Dawn Office Fixer
S|Rodion|Devyat' Assoc. North Section 3
S|Sinclair|Devyat' Assoc. North Section 3
S|Gregor|Edgar Family Heir
S|Rodion|Liu Assoc. South Section 4 Director
S|Outis|Molar Office Fixer
S|Yi Sang|The Ring Pointillist Student
S|Yi Sang|Helshou Pack – Wu Branch Adept
S|Gregor|LCE E.G.O::AEDD
S|Yi Sang|Liu Association South Section 3
S|Gregor|Lobotomy E.G.O::Lamp
S|Ishmael|Family Hierarch Candidate
S|Gregor|Firefist Office Survivor
S|Don Quixote|Heishou Pack – Wei Branch
S|Sinclair|Heishou Pack – You Branch
S|Ishmael|Molar Boatworks Fixer
S|Yi Sang|W Corp. L3 Cleanup Agent
S|Heathcliff|R Corp. 4th Pack Rabbit
S|Meursault|The Middle Little Brother
S|Faust|The One Who Grips
S|Meursault|Lobotomy E.G.O::Hornet (Alteration)
S|Ryoshu|N Corp. E.G.O::Contempt, Awe
S|Yi Sang|N Corp. E.G.O::Fell Bullet
S|Gregor|Night Awls Capitano
S|Hong Lu|R Corp. 4th Pack Reindeer
S|Outis|The Barber of La ManchaLand
S|Meursault|The Ring Fauvist Student
S|Heathcliff|W Corp. L4 Cleanup Agent – CCA
S|Heathcliff|Full-Stop Office Fixer
S|Hong Lu|Full-Stop Office Rep
S|Gregor|Heishou Pack – Si Branch
S|Rodion|Heishou Pack – Si Branch
S|Yi Sang|Effloresced E.G.O::Spicebush
S|Outis|Heishou Pack – Mao Branch
S|Ryoshu|Heishou Pack – Mao Branch
S|Ishmael|Kurokumo Clan Captain
S|Ryoshu|Drifting Blade of Hongyuan
S|Outis|LCA Udjat Vanguard Team 3 Leader
S|Meursault|The Prince of La ManchaLand
S|Rodion|The Princess of La ManchaLand
S|Faust|LCE E.G.O::Ardor Blossom Star
S|Faust|MultiCrack Office Rep
S|Ishmael|The House of Spiders: The Middle Apprentice
S|Sinclair|The House of Spiders: The Pinky Apprentice
S|Heathcliff|Kurokumo Clan Wakashu
S|Ishmael|LCCB Assistant Manager
S|Yi Sang|Lobotomy E.G.O::Solemn Lament
S|Rodion|T Corp. Class 2 Collection Staff
S|Faust|The House of Spiders: The Ring Apprentice
S|Sinclair|The Middle Little Brother
S|Rodion|The Ring Fauvist Docent
S|Heathcliff|Wild Hunt
S|Don Quixote|T Corp. Class 3 Collection Staff
S|Outis|T Corp. Class 3 VDCU Staff
S|Sinclair|The Thumb East Soldato II
S|Faust|Wuthering Heights Butler
S|Outis|Wuthering Heights Chief Butler
A|Don Quixote|Cinq Assoc. East Section 3
A|Ryoshu|R.B. Chef de Cuisine
A|Rodion|R Corp. 4th Pack Reindeer
A|Sinclair|The One Who Shall Grip
A|Meursault|Cinq Assoc. West Section 3
A|Hong Lu|District 20 Yurodivy
A|Ishmael|Liu Assoc. South Section 4
A|Don Quixote|Lobotomy E.G.O::Lantern
A|Rodion|Dieci Assoc. South Section 4
A|Ryoshu|Lobotomy E.G.O::Red Eyes & Penitence
A|Ishmael|Zwei Assoc. West Section 3
A|Hong Lu|Tingtang Gang Gangleader
A|Don Quixote|W Corp. L3 Cleanup Agent
A|Ryoshu|W Corp. L3 Cleanup Agent
A|Faust|Lobotomy E.G.O::Regret
B|Sinclair|Blade Lineage Salsu
B|Yi Sang|Blade Lineage Salsu
B|Hong Lu|Cinq South Section 4 Director
B|Sinclair|Dieci Assoc. South Section 4
B|Meursault|Dieci Assoc. South Section 4 Director
B|Ryoshu|District 20 Yurodivy
B|Hong Lu|Fanghunt Office Fixer
B|Hong Lu|Kurokumo Clan Wakashu
B|Don Quixote|Blade Lineage Salsu
B|Faust|Blade Lineage Salsu
B|Heathcliff|MultiCrack Office Fixer
B|Ishmael|The Pequod Captain
B|Outis|Cinq South Section 4
B|Yi Sang|Dieci Assoc. South Section 4
B|Hong Lu|K Corp. Class 3 Excision Staff
B|Ryoshu|Edgar Family Chief Butler
B|Faust|Shi Assoc. East Section 2
B|Faust|The Index Proselyte: Paper Slip
B|Don Quixote|The Middle Little Sister
B|Ryoshu|Kurokumo Clan Wakashu
B|Heathcliff|Oufi Assoc. South Section 3
B|Rodion|Rosespanner Workshop Rep.
B|Faust|Seven Assoc. South Section 4
B|Gregor|The Priest of La ManchaLand
B|Meursault|W Corp. L2 Cleanup Agent
B|Outis|W Corp. L3 Cleanup Captain
B|Yi Sang|The Pequod First Mate
B|Heathcliff|The Pequod Harpooner
B|Gregor|Twinhook Pirates First Mate
B|Heathcliff|Seven Assoc. South Section 4
B|Outis|The Ring Pointillist Student
C|Outis|Blade Lineage Salsu
C|Don Quixote|Cinq Association South Section 5 Director
C|Meursault|Dead Rabbits Boss
C|Gregor|G Corp. Manager Corporal
C|Sinclair|Molar Boatworks Fixer
C|Ishmael|Edgar Family Butler
C|Ryoshu|Liu Assoc. South Section 4
C|Gregor|Liu Assoc. South Section 6
C|Outis|G Corp. Head Manager
C|Gregor|Kurokumo Clan Captain
C|Faust|LCB Sinner
C|Rodion|LCCB Assistant Manager
C|Gregor|LCB Sinner
C|Ishmael|LCB Sinner
C|Meursault|LCB Sinner
C|Meursault|N Corp. GroBhammer
C|Hong Lu|Hook Office Fixer
C|Rodion|Kurokumo Clan Wakashu
C|Heathcliff|LCB Sinner
C|Hong Lu|LCB Sinner
C|Yi Sang|Molar Office Fixer
C|Don Quixote|N Corp. Mittelhammer
C|Rodion|N Corp. Mittelhammer
C|Meursault|R Corp. 4th Pack Rhino
C|Ryoshu|LCCB Assistant Manager
C|Outis|Seven Assoc. South Section 6 Director
C|Ryoshu|Seven Association South Section 6
C|Sinclair|Zwei Assoc. West Section 3
C|Gregor|Zwei Association South Section 4
C|Outis|LCB Sinner
C|Ryoshu|LCB Sinner
C|Sinclair|LCB Sinner
C|Faust|Lobotomy Corp. Remnant
C|Gregor|Rosespanner Workshop Fixer
C|Meursault|Rosespanner Workshop Fixer
C|Yi Sang|Seven Association South Section 6
C|Faust|W Corp. L2 Cleanup Agent
C|Heathcliff|Lobotomy E.G.O::Sunshower
C|Ishmael|R Corp. 4th Pack Reindeer
C|Don Quixote|Shi Association South Section 5 Director
C|Heathcliff|Shi Association South Section 5
C|Ishmael|Shi Association South Section 5
D|Don Quixote|LCB Sinner
D|Rodion|LCB Sinner
D|Yi Sang|LCB Sinner
D|Hong Lu|Liu Association South Section 5
D|Meursault|Liu Association South Section 6
D|Sinclair|Lobotomy E.G.O::Red Sheet
D|Gregor|R.B. Sous-chef
D|Hong Lu|W Corp. L2 Cleanup Agent
D|Ishmael|Lobotomy E.G.O::Sloshing
D|Sinclair|Los Mariachis Jefe
D|Faust|Zwei Association South Section 4
D|Sinclair|Zwei Association South Section 6
D|Rodion|Zwei Assoc. South Section 5
"""

# 사람이 확인한 별칭·오타 (수감자, 정규화한 원문 이름) -> 우리 id. 이유를 같이 적는다.
ALIAS = {
    ("료슈", "drifting blade"): (10413, "원문 'Drifting Blade' = 홍원 방랑무사(Drifting Blade of Hongyuan). 같은 표에 S 로 한 번 더 나옴"),
    ("싱클레어", "the pinky apprentice"): (11015, "'The House of Spiders:' 머리말 빠짐. 같은 표에 S 로 한 번 더 나옴"),
    ("이스마엘", "the middle apprentice"): (10814, "'The House of Spiders:' 머리말 빠짐"),
    ("싱클레어", "night drifter of the drunken palm"): (11018, "취수야객: 우리 데이터에 영문 이름이 비어 있음(2026-12-10 신규). 한자 뜻(醉手夜客)과 출시일로 확인"),
    ("뫼르소", "heishou pack si branch adept"): (10516, "흑수 - 사 필두: 우리 데이터에 영문 이름이 비어 있음(2026-12-10 신규)"),
    ("파우스트", "heishou pack mao branch"): (10212, "파우스트의 흑수 인격은 '묘 필두' 하나뿐(원문이 'Adept' 를 뺌)"),
    ("파우스트", "shi assoc east section 2"): (10213, "원문 오타(2과): 파우스트의 시 협회 동부 인격은 3과 하나뿐"),
    ("료슈", "heishou pack mo branch"): (10411, "원문 오타 Mo = Mao"),
    ("이상", "helshou pack wu branch adept"): (10114, "원문 오타 Helshou"),
    ("히스클리프", "the pequod harpooner"): (10707, "철자 차이 Harpooner/Harpooneer"),
    ("오티스", "blade lineage cutthroat"): (11102, "오티스의 검계 인격은 검계 살수(11102) 하나뿐. 영문판 이름이 Cutthroat 로 따로 번역된 것으로 보임(우리 데이터 영문은 Salsu)"),
}
# 맞추지 않을 줄: (수감자, 정규화 이름) -> 이유
SKIP = {
    ("이스마엘", "tears of the tarnished blood"): "우리 데이터(2026-12-10 패치)에 없는 이름. 원문은 2026-12-16 갱신에서 추가했다고 적음(미출시·다음 패치 인격으로 보임)",
    ("이스마엘", "bygone days"): "우리 인격 목록에 없는 이름(E.G.O 이름일 가능성)",
    ("그레고르", "move in reg"): "우리 인격 목록에 없는 이름",
    ("-", "ego target extraction"): "인격이 아니라 E.G.O 줄",
    ("홍루", "the sword sharpened with tears"): "수감자 불일치: 눈물로 벼려낸 검은 로쟈 인격(10913). 원문 오류라 어느 쪽인지 알 수 없어 뺌",
    ("싱클레어", "dieci assoc south section 4"): "수감자 불일치: 싱클레어에게 디에치 협회 인격이 없음(이상·홍루·로쟈에게 있음). 원문 오류라 뺌",
    ("홍루", "cinq south section 4 director"): "수감자 불일치: 섕크 협회 남부 4과 부장은 싱클레어 인격(11008). 원문 오류라 뺌",
}


def norm_en(s):
    s = unicodedata.normalize("NFKD", s.replace("ẞ", "ss").replace("ß", "ss"))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace("grobhammer", "grosshammer")
    s = re.sub(r"lobotomy e\.?g\.?o\.?\s*:*", "lobotomy ", s)
    s = re.sub(r"\be\.?g\.?o\b", "ego", s)
    s = s.replace("association", "assoc").replace("adress", "address").replace("manchaland", "manchaland")
    s = re.sub(r"[\[\]【】〖〗()\.:,'’\-–]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def norm_kr(s):
    s = re.sub(r"\s*(000|00|Base|\(기본\))\s*$", "", s.strip())
    s = s.replace("〖", "【").replace("〗", "】")
    return re.sub(r"\s+", "", s)


def norm_en_title(t):
    """우리 영문 제목에서 'Assoc. South Section' 류를 원문 축약('Dieci South Section 4')과도 맞게 두 형태를 낸다."""
    a = norm_en(t)
    return {a, a.replace(" assoc ", " ")}


def build(ours, raw, lang, tiers):
    by_sinner = {}
    for r in ours:
        by_sinner.setdefault(r["sinner_kr"], []).append(r)
    entries, unmapped = [], []
    for line in raw.strip().splitlines():
        tier, sinner, name = [x.strip() for x in line.split("|", 2)]
        assert tier in tiers, line
        sk = sinner if lang == "ko" else SINNER_EN.get(sinner.lower(), sinner)
        e = {"tier": tier, "sinner": sinner, "name": name}
        key_n = norm_kr(name) if lang == "ko" else norm_en(name)
        if (sk, key_n) in SKIP:
            e["reason"] = SKIP[(sk, key_n)]
            unmapped.append(e)
            continue
        cand = by_sinner.get(sk, [])
        hit, how = None, None
        if (sk, key_n) in ALIAS:
            hit, how = ALIAS[(sk, key_n)][0], "alias: " + ALIAS[(sk, key_n)][1]
        else:
            for r in cand:
                if lang == "ko":
                    ok = norm_kr(r["title_kr"]) == key_n
                else:
                    ok = bool(r.get("title_en")) and (key_n in norm_en_title(r["title_en"]))
                if ok:
                    hit, how = r["id"], "exact"
                    break
            if hit is None and cand:
                if lang == "ko":
                    pool = {norm_kr(r["title_kr"]): r["id"] for r in cand}
                else:
                    pool = {}
                    for r in cand:
                        for v in norm_en_title(r.get("title_en") or ""):
                            if v:
                                pool[v] = r["id"]
                best = difflib.get_close_matches(key_n, list(pool), n=1, cutoff=0.9)
                if best:
                    hit, how = pool[best[0]], "fuzzy: '%s'" % best[0]
        if hit is None:
            e["reason"] = "같은 수감자 안에서 이름을 못 찾음"
            unmapped.append(e)
            continue
        e["id_raw"] = hit
        e["id"] = PAIR.get(hit, hit)
        e["match"] = how
        entries.append(e)
    return entries, unmapped


SOURCES = [
    dict(key="gamsgo_ko", lang="ko", raw=RAW_GAMSGO, tiers=["S", "A", "B", "C", "D"],
         url="https://www.gamsgo.com/ko/blog/limbus-company-tier-list",
         title="림버스 컴퍼니 티어표 2026|최강 인격 순위 가이드 (GAMSGO 블로그)",
         published="2026-11-17", accessed=ACCESSED, recent=True,
         criteria="일반적인 고난도 전투 성능, 합 승리 안정성과 피해량, 상태이상 중심 덱 기여도 (페이지 문구)",
         note="게임 계정·재화 판매 사이트 블로그. 페이지는 총 195종(S10 A17 B35 C66 D67)이고 읽힌 줄도 195(짝 인격 쐐기 사무소 해결사 2줄 포함). "
              "게시일(11-17) 뒤 인격 4명(건조장 이상, 타래둥지 그레고르, 흑수 - 사 필두 뫼르소, 취수야객 싱클레어)은 없음. "
              "C·D 는 WebFetch 요약기가 수감자 3명씩 나눠 읽음."),
    dict(key="pocketgamer_en", lang="en", raw=RAW_POCKETGAMER, tiers=["S+", "S", "A", "B", "C"],
         url="https://www.pocketgamer.com/limbus-company/tier-list",
         title="Limbus Company tier list - The best Identities for each character (Pocket Gamer)",
         published="2026-12-16", accessed=ACCESSED, recent=True,
         criteria="명시 없음(인격별 한 줄 평). 새 인격을 갱신 때마다 덧붙이는 방식",
         note="모바일 게임 매체. 같은 인격이 두 번 나오는 줄(동백 이상 S+/S, 라만차랜드 공주 로쟈 S+/S, 흑수 - 유 싱클레어 S/A, 소지 제자 싱클레어 S+/S, 홍원 방랑무사 료슈 S+/S, 중지 아비 오티스 S+/S+, 디에치 4과 로쟈 S+/S+)이 있어 티어 값의 평균을 씀. "
              "S+ 에 2023년 인격이 많고 오트쿠튀르 신발관 C, 수선실 B 처럼 새 인격 평가가 드물게 낮아, 갱신 때 새 인격만 끼워 넣은 흔적이 보임."),
    dict(key="beebom_en", lang="en", raw=RAW_BEEBOM, tiers=["SSS", "SS", "S", "A", "B", "C", "D"],
         url="https://beebom.com/limbus-company-tier-list/",
         title="Limbus Company Tier List (Beebom)",
         published="2026-06-23", accessed=ACCESSED, recent=False,
         criteria="명시 없음",
         note="보조(오래됨): 2026-06-23 기준이라 그 뒤 인격(새벽 사무소 대표·해결사 파우스트, 시즌 8 등)이 없음. 통계는 최근 목록과 따로 낸다."),
]

ATTEMPTED = [
    dict(url="https://www.prydwen.gg/limbus-company/tier-list", result="페이지는 2026-12-13 갱신이라 적혀 있지만 티어 내용이 자바스크립트로 그려져 가져온 본문에 없음. page-data JSON 은 사이트 오류, web.archive.org 는 막힘."),
    dict(url="https://gall.dcinside.com/mgallery/board/view/?id=limbuscompany&no=567863", result="2026-10-15 개인 티어표 개편 글. 표가 이미지라 본문에 인격 목록이 없음."),
    dict(url="https://tr.inven.co.kr/view/12203", result="인벤 티어표: 본문에 표 내용이 없음(오래된 목록)."),
    dict(url="https://www.destructoid.com/limbus-company-tier-list/", result="2025-07-17 갱신 - 너무 오래돼 쓰지 않음."),
    dict(url="https://playhub.com/blog/limbus-company/identities-tier-list-746732", result="2026-08-08, 30종뿐이라 쓰지 않음."),
    dict(url="https://www.bluestacks.com/blog/game-guides/limbus-company/lbc-tier-list-en.html", result="2026-03-26, 13종뿐이라 쓰지 않음."),
    dict(url="https://www.rosenberryrooms.com/limbus-company-tier-list/", result="제목은 2026년 12월이나 본문이 2024-01 내용(약 18종) - 쓰지 않음."),
]


def main():
    ours = json.load(open(os.path.join(ROOT, "data", "identities.json"), encoding="utf-8"))
    out = dict(
        meta=dict(
            built="2026-12-18",
            builder="tools/verify/v9_build_snapshot.py",
            our_data="data/identities.json (2026-12-10 패치), 짝 인격 11017 -> 10316",
            note="원문 줄은 WebFetch(요약 모델) 로 읽은 것이다. 표 원본 이미지·HTML 은 저장하지 않았다. "
                 "tier_order 는 앞이 높다. 테스트는 이 파일만 읽고 네트워크를 쓰지 않는다.",
        ),
        sources=[],
        attempted=ATTEMPTED,
    )
    for s in SOURCES:
        ents, un = build(ours, s["raw"], s["lang"], s["tiers"])
        meta = {k: v for k, v in s.items() if k not in ("raw", "lang", "tiers")}
        meta["tier_order"] = s["tiers"]
        meta["lang"] = s["lang"]
        meta["n_lines"] = len(ents) + len(un)
        meta["n_mapped_lines"] = len(ents)
        meta["n_mapped_ids"] = len({e["id"] for e in ents})
        meta["entries"] = ents
        meta["unmapped"] = un
        out["sources"].append(meta)
        fz = [e for e in ents if not e["match"].startswith("exact")]
        print("%-15s lines %d mapped %d ids %d unmapped %d nonexact %d" % (
            s["key"], meta["n_lines"], len(ents), meta["n_mapped_ids"], len(un), len(fz)))
        for e in fz:
            print("   ", e["tier"], e["sinner"], e["name"], "->", e["id"], e["match"])
        for e in un:
            print("   UNMAPPED", e["tier"], e["sinner"], e["name"], "|", e["reason"])
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
