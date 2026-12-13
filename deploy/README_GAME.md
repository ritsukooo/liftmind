# 엘베 대작전: Raspberry Pi 실행 방법

인터넷과 추가 설치가 필요 없다. Pi에 있는 Python 3, NumPy, Chromium만 쓴다.

## 1. 옮기기
`liftmind_pi_game.zip`을 USB로 Pi 홈 폴더에 복사한 뒤:
```
cd ~
python3 -m zipfile -e liftmind_pi_game.zip ~/
cd ~/liftmind_pi_game
```

## 2. 확인
```
python3 bench_on_pi.py
which chromium-browser chromium
```
- 첫 줄은 ETA, 학생 AI, 교사 AI의 결정 시간을 잰다 (`bench_report.json` 저장).
- 둘째 줄은 경로가 한 줄 이상 나오면 된다.

## 3. 실행
```
bash start.sh                                         # 발표용: 부품 포함, 노트북을 뽑아도 계속된다 (끄기: bash start.sh stop)
python3 -m demo.dispatch_game --kiosk                 # 키보드만. SSH 창을 닫으면 같이 꺼진다
python3 -m demo.dispatch_game --kiosk --gpio          # 부품까지
python3 -m demo.dispatch_game --kiosk --place school  # 처음 건물: apt, office, school, valley (게임 안에서도 고른다)
```
종료: 첫 화면에서 Esc. 게임 중 Esc는 멈춤이고, 한 번 더 누르면 첫 화면으로 간다.
건물이나 난이도 화면에서 설명을 다시 보려면 "게임 방법"이나 H(힌트 버튼)를 누른다.

## 4. 조작
| 동작 | 키보드 | 터치 | 버튼 (BCM / 보드 핀) |
|---|---|---|---|
| A 보내기, 왼쪽 | A, ← | A 버튼 | GPIO 5 / 29 |
| B 보내기, 오른쪽 | B, → | B 버튼 | GPIO 6 / 31 |
| 준비, 시작, **게임 중 멈춤** | 스페이스, Enter | 초록 버튼, 멈춤 버튼 | GPIO 13 / 33 |
| 첫 화면으로 | Esc | 왼쪽 위 버튼 | 준비를 1.5초 길게 |
| 힌트 | H | 힌트 버튼 | GPIO 19 / 35 |
| 소리 | M | - | - |

## 5. 배선과 AI 배차기
- 배선 순서와 핀: `WIRING.md`, 그림: `wiring.png`. 부품 확인: `python3 hw_test.py`.
- 첫 화면에서 B를 누르면 AI 배차기가 열린다. 초음파가 사람을 감지하면 엘리베이터를 부르고, 빛 센서나 버튼 A가 A에 한 명을 태운다.
- 인원이 바뀔 때마다 학생 AI가 다시 판단하고, 고른 차를 LCD와 OLED(있으면 LED)에 보여준다.
- 센서는 배차기에서만 동작한다. 게임 중에는 무시한다.

## 6. 문제가 생기면
- 버튼이 안 되면: 터미널이나 `game.log`에 나온 "없이 진행합니다" 뒤의 내용을 확인한다. 게임은 키보드로 계속된다.
- 화면이 끊기면: 다른 프로그램을 끈다.
- 브라우저가 안 열리면: `python3 -m demo.dispatch_game --no-browser`로 켜고, 출력된 주소를 브라우저에 직접 입력한다.
