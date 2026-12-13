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
python3 -m demo.dispatch_game --kiosk                 # 터치와 키보드
python3 -m demo.dispatch_game --kiosk --gpio          # 버튼과 LED까지
python3 -m demo.dispatch_game --kiosk --theme hotel   # 화면 버전: day, hotel, neon
```
종료: 첫 화면에서 Esc. 게임 중 Esc는 멈춤이고, 한 번 더 누르면 첫 화면으로 간다.
난이도 화면에서 설명을 다시 보려면 왼쪽 위 "게임 방법"이나 H(힌트 버튼)를 누른다.

## 4. 조작
| 동작 | 키보드 | 터치 | 버튼 (BCM / 보드 핀) |
|---|---|---|---|
| A 보내기, 왼쪽 | A, ← | A 버튼 | GPIO 5 / 29 |
| B 보내기, 오른쪽 | B, → | B 버튼 | GPIO 6 / 31 |
| 준비, 시작, **게임 중 멈춤** | 스페이스, Enter | 초록 버튼, 멈춤 버튼 | GPIO 13 / 33 |
| 힌트 | H | 힌트 버튼 | GPIO 19 / 35 |
| 화면 버전, 소리 | T, M | - | - |

## 5. 배선
- **전원을 끄고** 연결한다.
- 버튼: 위 핀과 GND 사이. 3.3V나 5V에 연결하지 않는다 (내부 풀업 사용).
- LED A: GPIO 20 (38번 핀) → 220~330Ω 저항 → LED 긴 다리, 짧은 다리 → GND.
- LED B: GPIO 21 (40번 핀)에 같은 방식.
- GND는 30, 34, 39번 핀을 쓴다.
- LED는 준비 화면에서 눌러본 버튼을, 게임 중에는 손님을 맡은 엘리베이터를 표시한다.

## 6. 문제가 생기면
- 버튼이 안 되면: 터미널에 나온 "버튼/LED를 쓸 수 없어" 뒤의 내용을 확인한다. 게임은 키보드와 터치로 계속된다.
- 화면이 끊기면: `--theme day`로 실행하고 다른 프로그램을 끈다.
- 브라우저가 안 열리면: `python3 -m demo.dispatch_game --no-browser`로 켜고, 출력된 주소를 브라우저에 직접 입력한다.
