# LiftMind 학생 MLP v2: Raspberry Pi 4B 호환성 검사 묶음

이 묶음은 **설치·업데이트 없이** Pi의 기존 Python 3과 NumPy로 MLP v2 추론이 PC와 같은 결과를 내는지 확인한다.
OS, Python, NumPy를 업데이트하거나 재설치하지 않는다. `sudo`도 필요 없다.

## 들어 있는 것
- `model_v2.npz`: 가중치·편향·정규화(mu, sd)·특징 이름·임계값 0.5. 숫자와 문자열 배열만 있고 pickle은 없다.
- `liftmind_infer.py`: 최소 추론 코드 (`np.load(..., allow_pickle=False)`).
- `check_on_pi.py`: 호환성 검사 실행 파일.
- `golden_inputs.npz`, `golden_episodes.json`: PC에서 만든 기대 결과.
- `lmsim/`: 특징 계산과 시뮬레이터에 필요한 모듈만.
- `manifest.json`: 파일별 SHA-256.

## 1단계: 읽기 전용 환경 확인 (Pi 터미널)
```
python3 --version
python3 -c "import numpy; print(numpy.__version__)"
uname -m
cat /etc/os-release
df -h ~
```
기대값: Python 3.7.3, NumPy 1.16.2. `uname -m`은 armv7l(32bit) 또는 aarch64(64bit).
NumPy를 불러오지 못하면 여기서 멈추고 결과만 알려준다 (설치하지 않는다).

## 2단계: 파일 전송 (방법 하나를 골라 승인 후 진행)
- **USB 메모리 (권장, 네트워크 설정 변경 없음)**
  PC 저장소 루트 기준 `dist\liftmind_pi_bundle.zip`(약 수백 KB)을 USB에 복사한다. Pi에서 홈 폴더로 복사한 뒤 압축을 푼다:
  ```
  cd ~
  cp /media/$USER/<USB이름>/liftmind_pi_bundle.zip ~/
  python3 -m zipfile -e liftmind_pi_bundle.zip ~/
  ```
  `unzip`이 없어도 Python 내장 모듈로 풀 수 있다.
- **scp (Pi에 SSH가 이미 켜져 있을 때만)**
  PC PowerShell에서 저장소 루트로 이동한 뒤 실행한다:
  `scp dist\liftmind_pi_bundle.zip <사용자>@<Pi IP>:~/`
  비밀번호는 사용자가 직접 입력한다. SSH를 새로 켜거나 설정을 바꾸는 일은 별도 승인 대상이다.

## 3단계: 검사 실행 (설치 없음)
```
cd ~/liftmind_pi_bundle
python3 check_on_pi.py
```
- 기대 출력: `[0]~[3]` 항목과 마지막 줄 `RESULT: PASS`.
- 결과는 같은 폴더의 `pi_report.json`에 저장된다. 이 파일 또는 화면 출력을 PC로 가져와 공유한다.

## 판정 기준
- [0] 모든 파일의 SHA-256이 일치해야 한다.
- [1] 고정 입력 305개: 확률 최대 절대 오차 1e-9 이하, A/B 선택 완전 일치.
- [2] 짧은 에피소드 2개 (각 10분):
  - 시나리오 해시가 같아야 한다 (난수·수학 함수 동작이 PC와 같음을 확인).
  - 결정 시퀀스가 완전히 같아야 한다.
- [3] 추론 시간은 참고용이다 (판정에 쓰지 않음).

## 실패 시
- [1]만 실패: 부동소수점 연산 차이일 수 있다. 오차 크기와 임계값 근처 샘플 수를 확인한다.
- [2] 해시 실패: 난수 생성이나 `math.log`가 PC와 다르게 동작한다. 시뮬레이터 비교용 검사이며, 추론 자체와는 별개 문제다.
- 실패해도 Pi 환경은 바꾸지 말고 `pi_report.json`만 공유한다.
