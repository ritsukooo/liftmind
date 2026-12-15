# LiftMind

> 이름: Lift(엘리베이터) + Mind(두뇌). 엘리베이터는 그대로 두고, 배차를 정하는 작은 두뇌만 단다는 뜻이다.

엘리베이터 2대의 호출 배정을 **미래를 내다보는 시뮬레이션(Rollout)**으로 개선하고, 그 판단을
**작은 신경망(MLP)**에 모방 학습시켜 Raspberry Pi 4B에서 실행하려는 온디바이스 AI 실험이다.

## 온디바이스 AI 배차기 (발표 시연 장치)
Raspberry Pi 4B 한 대가 센서로 손님을 감지하고, 학생 AI로 엘리베이터 A와 B 중 하나를 고르고, OLED와 LCD로 알려준다.
학습은 PC에서 한 번 하고 Pi에는 학습된 가중치만 옮긴다. 노트북과 인터넷을 끊어도 동작하는 것을 Pi에서 확인했다 (2026-12-15).

```mermaid
flowchart LR
  subgraph PC["PC에서 한 번: 학습"]
    SIM["가상 건물<br/>10층 · 2대 · 사무실형 교통"] --> T["선생님 AI (Rollout)<br/>호출마다 90초 미래를 16번 가상 운행"]
    T --> LOG["배차 기록 43,616건"] --> S["학생 AI 학습<br/>MLP 95-32-16-1"]
  end
  S -- "가중치 .npz 복사" --> AI
  subgraph PI["Raspberry Pi 4B: 계속 실행 (인터넷 없이)"]
    IN["초음파 · 버튼 A/B · 조이스틱"] --> OBS["상황을 숫자 95개로"] --> AI["학생 AI<br/>판단 1번 0.82ms"] --> OUT["OLED · 7인치 LCD"]
  end
```

| 부품 | 하는 일 | 실제 엘리베이터라면 | Pi 핀 (보드 번호) |
|---|---|---|---|
| Raspberry Pi 4B | 학생 AI 실행, 화면 서버 | 군관리 제어반의 배차 판단 | – |
| 7인치 LCD | 엘리베이터 상황과 AI 확률 | 관리실 모니터 | HDMI, 전원 USB |
| OLED 0.96″ (SSD1306) | 고른 차를 크게 표시 | 홀 표시등 | VDD 1 · SDA 3 · SCK 5 · GND 9 |
| 초음파 HC-SR04 | 35cm 안에 사람이 오면 호출 | 호출 버튼 / 사람 감지 | Vcc 17 (3.3V) · Trig 16 · Echo 18 · Gnd 20 |
| 조이스틱 (누르기) | 준비 · 부르기, 2초 = 처음으로 | – | SW 33 · GND 34 |
| 버튼 A (왼쪽) | A에 한 명 태우기 | 카 하중 센서 (탄 인원) | 29 · GND 30 |
| 버튼 B (오른쪽) | 한 명 내리기, 1.5초 = 다른 상황 | 카 하중 센서 (탄 인원) | 31 · GND 39 |

- 모든 부품은 3.3V에 연결한다. OLED는 GPIO 두 개로 I2C 신호를 직접 만들어 Pi 설정을 바꾸지 않는다.
- 부품 하나가 빠지거나 고장 나도 나머지와 키보드로 계속 동작한다. 자세한 배선은 [deploy/WIRING.md](deploy/WIRING.md).
- 배차기 상황은 7가지이고, 4~7번은 B에도 사람이 타 있다. 시연용으로 고른 장면이며 성능 근거가 아니다.
- 실제 엘리베이터 제어반에 연결하거나 안전 인증을 받은 것은 아니다.

## 문제의식
- 흔히 쓰는 ETA 배차는 "지금 알려진 호출"만 보고 도착 예상 시간이 짧은 차를 고른다.
  곧 생길 호출이나 다른 승객에게 주는 영향은 충분히 고려하지 못한다.
- 미래를 여러 번 가상으로 시뮬레이션하면(Rollout) 더 나은 배정을 찾을 수 있다.
  하지만 결정마다 가상 운행을 32번(미래 16개 × 차 2대) 돌려야 해서 계산이 무겁다 (PC에서 학생 MLP의 약 260배).
- 그래서 PC에서 Rollout을 "교사"로 쓰고, 그 판단을 가벼운 "학생" MLP에 학습시켜 기기에서 실행하는 구조를 검증한다.
- 모든 실험은 실제 건물 데이터가 아닌 **합성 교통 시뮬레이션**이다.

## 프로젝트 구조
```
lmsim/        시뮬레이터와 정책
  sim.py, motion.py, observation.py, validate.py   이벤트 시뮬레이터, 운행 규칙, 관측 인터페이스, 불변조건 검증
  scenario.py, config.py                           승객 시나리오 생성, 상수·시드 범위
  policies.py                                      기준 정책 (교대 배정, 최근접, ETA)
  stability.py, cells.py                           수송능력 보정 규칙, 보정표·ETA 설정 읽기
  rollout.py                                       Rollout 교사 (관측 정보만 사용)
  student_features.py, mlp.py                      학생 MLP 입력 특징, NumPy MLP
scripts/      실험 실행 스크립트 (보정, 선택, 최종 시험, MLP, Pi 내보내기, 진단)
tests/        단위·회귀 테스트
demo/         사람 vs AI 배차 대결 게임과 AI 배차기 (실행 방법은 아래 6번, 화면 설계는 docs/game_ui.md)
deploy/       Raspberry Pi 추론 코드, 기기 검사, 전송·실행 절차 (README_PI.md), 부품 배선 (WIRING.md)
results/      사전 등록 절차로 얻은 실험 결과와 모델 가중치 (수정하지 않는 기록)
docs/experiment_log.md   사전 등록 내용, 결정, 결과 전체 기록
```

## 실행 방법
명령은 모두 저장소 루트에서 실행한다 (Windows PowerShell 기준).

```powershell
# 1) 테스트 (표준 라이브러리만으로 실행, NumPy가 필요한 테스트는 자동으로 건너뜀)
python -m unittest discover -s tests -t .

# 2) 학생 MLP용 가상환경 (NumPy만 설치)
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-mlp.txt
.venv\Scripts\python.exe -m unittest discover -s tests -t .

# 3) 개발용 동작 확인 (개발 시드만 사용)
python scripts\dev_run.py
python scripts\dev_rollout.py

# 4) 학생 MLP 학습 데이터 재생성 (저장소에 포함하지 않음, 교사가 결정적이라 같은 값이 나옴)
python scripts\mlp_data.py train
python scripts\mlp_data.py train_5_19
python scripts\mlp_data.py val2

# 5) Raspberry Pi 배포 묶음 생성 -> dist\liftmind_pi_bundle\ 및 .zip
.venv\Scripts\python.exe scripts\export_pi_model.py
python scripts\check_py37_compat.py

# 6) 배차 대결 게임 (건물: apt, office, school, valley)과 Pi용 게임 묶음
.venv\Scripts\python.exe -m demo.dispatch_game --place apt
.venv\Scripts\python.exe scripts\export_pi_game.py
.venv\Scripts\python.exe scripts\check_demo.py            # 테스트, 문서 표현, Pi 묶음 실행까지 한 번에 검사
```

- 보정, 선택, 최종 시험, MLP 비교 스크립트는 **사전 등록 결과를 고정**하기 위해, `results/`에 결과가 있으면 실행을 거부한다.
  대상: `calibrate_v2.py`, `select_eta_w.py`, `select_kh.py`, `final_test.py`, `mlp_eval.py`, `mlp_eval2.py`.
  봉인 최종 시험은 다시 실행하지 않는다.
- Pi에서의 실행 절차는 [deploy/README_PI.md](deploy/README_PI.md)에 있다 (설치·업데이트 없이 기존 Python 3과 NumPy 사용).

## 실험 결과

### 공식 판정: 봉인 최종 시험 — **미통과**
- 비교: Rollout 교사(K = 16, H = 90) vs ETA(w = 1.0).
- 시나리오: 사전 등록 시드의 학습 교통량 600개. 같은 승객 시나리오로 짝지어 비교했다. 1회만 실행했다.

| 지표 | ETA | Rollout | 변화 |
|---|---|---|---|
| 평균 대기시간 | 14.96초 | 13.91초 | **7.00% 감소** (95% CI 6.41–7.59%) |
| P95 대기시간 | 38.2초 | 34.1초 | 10.6% 감소 |
| 평균 탑승시간 | 17.7초 | 18.0초 | 1.65% 증가 |

| 사전 진행 기준 | 결과 | 충족 |
|---|---|---|
| 평균 대기 8% 이상 개선 | 7.00% | ✗ |
| 95% CI 하한 3% 초과 | 6.41% | ✓ |
| 4개 패턴 중 3개 이상 3% 이상 개선 | 4개 (출근 3.98, 퇴근 5.65, 점심 7.56, 일반 9.48%) | ✓ |
| P95·탑승시간 악화 5% 이하 | −10.6% / +1.65% | ✓ |

- 개선은 통계적으로 뚜렷하지만, 사전에 정한 목표 8%에 못 미쳐 공식 판정은 **미통과**다.
- 결과 확인 후 기준이나 설정은 바꾸지 않았다.
- 미학습 교통량(판정 제외, 보고 전용): 저부하 rho = 0.3에서 3.76%, 고부하 rho = 0.95에서 14.57% 감소.

### 학생 MLP v2: 별도 소규모 비교 (공식 판정과 무관)
- 모델: MLP 95 → 32 → 16 → 1. 학습 시드 0–19로 교사 판단을 모방했다.
- 비교: 공식 시험과 다른 **별도 120개 시나리오**(시드 30010–30019)에서 1회 실행했다.

| 정책 | ETA 대비 평균 대기 | 95% CI | 결정당 계산 (PC) |
|---|---|---|---|
| Rollout 교사 | 7.18% 감소 | 5.77–8.64% | 59ms |
| **학생 MLP v2** | **6.72% 감소** | 5.35–8.06% | 0.23ms |

- 같은 시나리오에서 교사 개선폭의 약 94%를 유지했다.
- 교사가 ETA와 다르게 고른 결정 중 학생이 같은 선택을 한 비율은 55%이다.
- 규모가 작은 실험이라 확정된 성능이 아니며, 위 공식 판정을 바꾸지 않는다.

## 현재 진행 상태
- [x] 이벤트 시뮬레이터, 기준 정책, 불변조건 검증, 테스트
- [x] 수송능력 보정(안정 경계 기준), ETA 가중치 선택, Rollout K·H 선택
- [x] 봉인 최종 시험 (공식 미통과, 7.00% / 목표 8%)
- [x] 학생 MLP v2 학습·소규모 비교
- [x] Pi 배포 묶음 준비 (pickle 없는 .npz 모델, Python 3.7 / NumPy 1.16 호환 추론 코드, PC 사전 검사 통과)
- [x] 배차 대결 게임 (건물 4종, PC에서 확인)
- [x] Raspberry Pi에서 학생 MLP 추론(결정 1회 중앙값 0.82ms, 60회)과 게임 진행 확인. 화면은 PC 브라우저로 봄
- [ ] Raspberry Pi 추론 정확도 검사(`check_on_pi.py`)와 교사 속도 측정 (미완료)
- [x] Pi에 연결한 7인치 LCD에서 게임과 AI 배차기 화면 확인 (2026-12-14, 조작은 노트북으로)
- [x] Pi에서 실제 부품 확인: OLED, 초음파, 조이스틱, 버튼 A·B, 노트북과 인터넷을 끊은 뒤의 동작 (2026-12-15)
- [ ] 빛 센서, LED (코드 준비, 가짜 부품으로만 시험)

## 알려진 한계
- 교통은 합성 데이터이고, 교사는 패턴별 출발·목적 분포를 알고 있다고 가정한다 (낙관적일 수 있음).
- 수송능력 C는 30분 실험과 사전 정의한 안정 기준에 따른 추정치이며, 물리적 최대치가 아니다.
- 교사의 대기 인원 추정은 고부하에서 만차로 남은 승객을 과소 추정한다 (기록된 한계).
- 게임의 판은 재미를 위해 이길 만한 것으로 골랐다. 게임 승패는 AI 성능의 근거가 아니다.
- 상세 절차와 모든 결정은 [docs/experiment_log.md](docs/experiment_log.md)에 있다.
