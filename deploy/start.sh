#!/bin/bash
# 발표용 실행: 노트북(SSH)을 뽑아도 꺼지지 않는다. 다시 실행하면 켜져 있던 게임을 끄고 새로 켠다.
#   bash start.sh            끄기: bash start.sh stop
cd "$(dirname "$0")" || exit 1
pkill -TERM -f "python3 -m demo.dispatch_game"
for _ in $(seq 20); do pgrep -f "python3 -m demo.dispatch_game" > /dev/null || break; sleep 0.5; done
[ "$1" = stop ] && { echo "껐습니다"; exit 0; }
export DISPLAY="${DISPLAY:-:0}"
setsid nohup python3 -m demo.dispatch_game --kiosk --gpio --port 8123 "$@" > game.log 2>&1 < /dev/null &
sleep 4
cat game.log
pgrep -f "python3 -m demo.dispatch_game" > /dev/null && echo "켜졌습니다. 이 창을 닫아도 계속됩니다." || echo "켜지지 않았습니다. 위 내용을 확인하세요."
