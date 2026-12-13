'use strict';
const $ = id => document.getElementById(id);
const THEMES = [['day', '맑은 아파트'], ['hotel', '골드 호텔'], ['neon', '네온 시티']];
const FLOORS = 10, ROW = 39;
let theme = 'day';
let snap = null, shown = null, moving = false, muted = false;

// ---------------------------------------------------------------- 화면 크기: 1024 x 600을 비율 그대로 맞춘다
function fit() {
  const s = Math.min(innerWidth / 1024, innerHeight / 600);
  $('stage').style.transform = `translate(${(innerWidth - 1024 * s) / 2}px,${(innerHeight - 600 * s) / 2}px) scale(${s})`;
}
addEventListener('resize', fit);
fit();

function setTheme(t) {
  theme = THEMES.some(x => x[0] === t) ? t : 'day';
  document.body.dataset.theme = theme;
  $('themeTip').textContent = `화면: ${THEMES.find(x => x[0] === theme)[1]} (T 키로 변경)`;
}

// ---------------------------------------------------------------- 소리 (파일 없이 합성)
let audio = null;
function tone(freq, at, len, type, vol) {
  if (muted) return;
  try {
    audio = audio || new (window.AudioContext || window.webkitAudioContext)();
    const t = audio.currentTime + at, o = audio.createOscillator(), g = audio.createGain();
    o.type = type || 'sine'; o.frequency.value = freq;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(vol || 0.15, t + 0.015);
    g.gain.exponentialRampToValueAtTime(0.0001, t + len);
    o.connect(g); g.connect(audio.destination); o.start(t); o.stop(t + len + 0.05);
  } catch (e) { muted = true; }
}
const SOUND = {
  ding: () => { tone(1319, 0, 0.5); tone(1047, 0.16, 0.7); },
  call: () => { tone(784, 0, 0.12, 'triangle'); tone(988, 0.1, 0.18, 'triangle'); },
  press: () => tone(440, 0, 0.09, 'square', 0.05),
  tick: () => tone(660, 0, 0.12, 'triangle'),
  go: () => tone(1320, 0, 0.45, 'triangle'),
  combo: n => [0, 1, 2].forEach(i => tone(523 * Math.pow(1.122, Math.min(n, 8)) * [1, 1.26, 1.5][i], i * 0.06, 0.16, 'triangle')),
  angry: () => tone(150, 0, 0.3, 'sawtooth', 0.06),
  win: () => [523, 659, 784, 1047, 784, 1047].forEach((f, i) => tone(f, i * 0.13, 0.28, 'triangle')),
  lose: () => [392, 370, 349, 294].forEach((f, i) => tone(f, i * 0.2, 0.35, 'triangle')),
};

// ---------------------------------------------------------------- 입력. e.code를 쓰므로 한글 입력 상태에서도 동작한다
const KEYS = {KeyA: 'a', ArrowLeft: 'a', KeyB: 'b', ArrowRight: 'b', Space: 'start', Enter: 'start', KeyH: 'hint', Backspace: 'back', Escape: 'home'};
function press(name) {
  SOUND.press();
  fetch('/press/' + name, {method: 'POST', headers: {'Content-Type': 'application/json'}}).catch(() => {});
}
addEventListener('keydown', e => {
  if (e.repeat) return;
  if (KEYS[e.code]) { e.preventDefault(); press(KEYS[e.code]); }
  else if (e.code === 'KeyT') setTheme(THEMES[(THEMES.findIndex(x => x[0] === theme) + 1) % THEMES.length][0]);
  else if (e.code === 'KeyM') muted = !muted;
});
addEventListener('pointerdown', e => {
  const b = e.target.closest('[data-press]');
  if (b) { e.preventDefault(); press(b.dataset.press); }
});
addEventListener('contextmenu', e => e.preventDefault());

// ---------------------------------------------------------------- 엘리베이터 부품
const CABIN = '<div class="inside"><i class="lamp"></i><i class="rail"></i></div><div class="riders"></div><i class="door l"></i><i class="door r"></i>';
// 엘리베이터 옆 표시판: 이름과 방향, 탄 사람 / 정원
function plate(letter, dir, n, cap) {
  return `<p><b>${letter}</b>${dir ? arrow(dir) : ''}</p><em class="${n >= cap ? 'max' : n ? 'some' : ''}">${n >= cap ? '만원' : n ? `${n}/${cap}명` : '빈 차'}</em>`;
}
function bigLift(el, letter, pids) {
  el.innerHTML = `<div class="plate">${letter}</div><div class="digits"><span>1</span></div><div class="frame">${CABIN}</div>`;
  el.querySelector('.riders').innerHTML = pids.map(p => person(p, 0)).join('');
  el.classList.add('car' + letter);
}
bigLift($('liftA'), 'A', [0, 7]);
bigLift($('liftB'), 'B', [3, 1]);
setInterval(() => {      // 첫 화면: 두 엘리베이터가 번갈아 층을 옮기며 문을 연다
  if (shown !== 'title') return;
  const t = Date.now() / 1000;
  [['liftA', 0], ['liftB', 4]].forEach(([id, off]) => {
    const x = (t + off) % 8, open = x < 4.4;
    $(id).classList.toggle('open', open);
    const n = Math.floor((t + off) / 8) % 2, f = open ? 0 : Math.min(9, Math.floor((x - 5.2) * 3.6) + 1);
    $(id).querySelector('.digits span').textContent = n ? 10 - Math.max(0, f) : 1 + Math.max(0, f);
  });
}, 120);

$('city').innerHTML = [60, 130, 84, 170, 110, 150, 72, 190, 120, 96, 160, 78, 140, 104].map((h, i) =>
  `<i style="left:${i * 76 - 10}px;height:${h}px;width:${60 + i % 3 * 12}px"></i>`).join('');

// ---------------------------------------------------------------- 게임 건물
class Building {
  constructor(el, w, shaft, floors) {
    this.el = el; this.floors = floors; this.room = w - shaft * 2 - 8;
    this.people = {}; this.tags = {};
    let html = '<div class="roof"></div>';
    for (let f = floors; f >= 1; f--) {
      html += `<div class="floor f${f}" style="top:${(floors - f) * ROW}px"><b class="no">${f}</b><i class="deco d${f % 4}" style="left:${this.room - 34}px"></i></div>`;
    }
    html += [0, 1].map(i => `<div class="shaft s${'ab'[i]}" style="left:${this.room + 4 + i * (shaft + 4)}px;width:${shaft}px">
      <div class="cable"></div>${Array.from({length: floors}, (_, j) => `<i class="exit" style="top:${(floors - 1 - j) * ROW + 5}px"></i>`).join('')}
      <div class="lift car${'AB'[i]}"><div class="plate"></div><div class="cab">${CABIN}</div></div></div>`).join('');
    el.innerHTML = html;
    this.cars = Array.from(el.querySelectorAll('.lift')).map(e => ({
      el: e, cable: e.parentNode.querySelector('.cable'), exits: e.parentNode.querySelectorAll('.exit'),
      l: e.querySelector('.door.l'), r: e.querySelector('.door.r'), riders: e.querySelector('.riders'),
      plate: e.querySelector('.plate'), pos: null, door: 0, key: ''}));
  }
  clear() {
    Object.values(this.people).concat(Object.values(this.tags)).forEach(x => x.el.remove());
    this.people = {}; this.tags = {};
    this.cars.forEach(c => { c.pos = null; c.key = ''; c.lastDoor = undefined; c.riders.innerHTML = ''; });
  }
  render(side, call, mine, cap) {
    const seen = {}, seenTags = {}, rows = {};
    side.waiting.forEach(p => {
      const row = rows[p.floor] = rows[p.floor] || {};
      (row[p.dir] = row[p.dir] || []).push(p);
    });
    for (const f in rows) {
      const groups = [1, -1].filter(d => rows[f][d]), n = groups.reduce((s, d) => s + rows[f][d].length, 0);
      const step = Math.min(39, (this.room - 52 - groups.length * 28) / n);
      let x = 40;
      groups.forEach(d => {
        const list = rows[f][d], car = list[0].car, key = f + '/' + d;
        seenTags[key] = true;
        let t = this.tags[key];
        if (!t) {
          t = this.tags[key] = {el: document.createElement('div'), car: undefined};
          this.el.appendChild(t.el);
        }
        if (t.car !== car) {
          t.car = car;
          t.el.className = 'tag ' + (car === null ? 'ask' : 'ab'[car]);
          t.el.innerHTML = arrow(d) + `<b>${car === null ? '?' : 'AB'[car]}</b>`;
        }
        t.el.style.transform = `translate(${x}px,${(this.floors - f) * ROW + 4}px)`;
        x += 28;
        list.forEach(p => {
          seen[p.pid] = true;
          let o = this.people[p.pid];
          if (!o) {
            o = this.people[p.pid] = {el: document.createElement('div'), mood: -1};
            o.el.className = 'who-wait';
            this.el.appendChild(o.el);
          }
          if (o.mood !== p.mood) {
            if (o.mood >= 0 && p.mood === 2 && mine) SOUND.angry();
            o.mood = p.mood; o.el.innerHTML = person(p.pid, p.mood);
          }
          o.el.classList.toggle('calling', !!call && call.pid === p.pid);
          o.el.style.transform = `translate(${x}px,${(this.floors - f) * ROW - 11}px)`;
          x += step;
        });
      });
    }
    for (const pid in this.people) if (!seen[pid]) {        // 탑승: 짧게 기다렸으면 하트
      const o = this.people[pid];
      delete this.people[pid];
      if (o.mood === 0) o.el.insertAdjacentHTML('beforeend', '<i class="heart"></i>');
      o.el.classList.add('gone');
      setTimeout(() => o.el.remove(), 700);
    }
    for (const k in this.tags) if (!seenTags[k]) { this.tags[k].el.remove(); delete this.tags[k]; }
    this.el.querySelectorAll('.floor.hot').forEach(e => e.classList.remove('hot'));
    if (call) this.el.querySelector('.f' + call.floor).classList.add('hot');
    side.cars.forEach((c, i) => {
      const car = this.cars[i];
      if (car.pos === null) { car.pos = c.pos; car.door = c.door; }
      if (car.lastDoor === 0 && c.door > 0 && mine) SOUND.ding();
      car.lastDoor = c.door; car.target = c.pos; car.doorTarget = c.door;
      const key = c.riders.map(r => r.pid + ':' + r.mood).join();
      if (key !== car.key) {
        car.key = key;
        car.riders.innerHTML = c.riders.slice(-3).map(r => person(r.pid, r.mood)).join('');
        car.el.classList.toggle('full', c.riders.length > 0);      // 손님이 있으면 유리문
      }
      html(car.plate, plate('AB'[i], c.dir, c.riders.length, cap));
      const exits = {};
      c.exits.forEach(([f, n]) => { exits[f] = n; });
      car.exits.forEach((e, j) => {
        const n = exits[j + 1];
        e.classList.toggle('on', !!n);
        html(e, n ? `${n}명 내려요` : '');
      });
    });
  }
  frame(k) {
    this.cars.forEach(c => {
      if (c.pos === null) return;
      c.pos += (c.target - c.pos) * k; c.door += (c.doorTarget - c.door) * k;
      const y = (this.floors - c.pos) * ROW;
      c.el.style.transform = `translateY(${y.toFixed(2)}px)`;
      c.cable.style.transform = `scaleY(${((y + 2) / (this.floors * ROW)).toFixed(4)})`;
      c.l.style.transform = `translateX(${(-92 * c.door).toFixed(1)}%)`;
      c.r.style.transform = `translateX(${(92 * c.door).toFixed(1)}%)`;
    });
  }
}
const me = new Building($('bme'), 596, 124, FLOORS), ai = new Building($('bai'), 440, 102, FLOORS);
const demo = new Building($('gdemo'), 366, 124, 6);
let lastFrame = performance.now();
function loop(now) {
  const dt = Math.min(0.1, Math.max(0, now - lastFrame) / 1000);
  lastFrame = now;
  if (shown === 'play') { const k = 1 - Math.exp(-dt * 16); me.frame(k); ai.frame(k); }
  if (shown === 'guide') drawDemo(1 - Math.exp(-dt * 16));
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);

// ---------------------------------------------------------------- 화면별 내용
function html(el, value) { if (el.lastHtml !== value) { el.lastHtml = value; el.innerHTML = value; } }
function replay(el, cls) { el.classList.remove(cls); void el.offsetWidth; el.classList.add(cls); }
const pick = list => list[Math.floor(Math.random() * list.length)];
const secs = x => x.toFixed(1) + '초';
const percent = p => Math.min(99, Math.round(p * 100));      // 반올림으로 100%라고 단정하지 않는다
const INFO = {easy: ['한가한 오후', '천천히 배워보기', 0], normal: ['북적이는 주말', '슬슬 바빠져요', 5], rush: ['저녁 7시 1층 로비', '모두 집에 가고 싶어요!', 2]};

function drawLevel(s) {
  if (!$('cards').children.length || $('cards').best !== JSON.stringify(s.levels)) {
    $('cards').best = JSON.stringify(s.levels);
    $('cards').innerHTML = s.levels.map((l, i) => {
      const [place, tip, who] = INFO[l.id];
      const best = l.best === null ? '첫 도전을 기다려요' : l.best > 0 ? `최고: AI보다 ${l.best.toFixed(1)}초 빠름` : l.best < 0 ? `최고: AI보다 ${(-l.best).toFixed(1)}초 느림` : '최고: 무승부';
      return `<div class="card l${i}"><div class="scene"><i class="hill"></i>${Array.from({length: i + 1}, (_, j) => person(who + j * 2, i)).join('')}</div>
        <h3>${l.name}</h3><p>${place}<br>${tip}</p><div class="stars">${'★'.repeat(i + 1)}<s>${'★'.repeat(2 - i)}</s></div><small>${best}</small></div>`;
    }).join('');
  }
  Array.from($('cards').children).forEach((e, i) => e.classList.toggle('on', i === s.level));
}

// 게임 방법: 2, 3쪽은 실제 게임과 같은 그림으로 짧은 장면을 되풀이해 보여준다
const GUIDE = ['내 아파트 vs AI 아파트', '손님이 부르면 A나 B를 보내요', '엘리베이터 읽는 법'];
const tagOf = (cls, text) => `<div class="tag ${cls}">${arrow(-1)}<b>${text}</b></div>`;
const LEGEND = [null, [
  [tagOf('ask', '?'), '<b>아래로 가고 싶은 손님</b>누가 갈지 아직 몰라요'],
  ['<b class="k a">A</b>', '<b>A나 B를 골라요</b>5초가 지나면 가까운 차가 가요'],
  [tagOf('a', 'A'), '<b>A가 태우러 가는 중</b>색과 글자로 담당을 알려줘요'],
  ['<i class="clock"></i>', '<b>고르는 동안은 시간 정지</b>AI도 함께 멈춰요'],
], [
  [`<div class="plate carA">${plate('A', -1, 2, 8)}</div>`, '<b>내려가는 중, 2명 탔어요</b>정원은 8명이에요'],
  ['<i class="exit on">1명 내려요</i>', '<b>손님이 내릴 층</b>지나가는 길에 멈춰요'],
  [`<div class="plate carB">${plate('B', 0, 0, 8)}</div>`, '<b>비어서 쉬는 중</b>바로 출발할 수 있어요'],
  ['<b class="k s">팁</b>', '<b>가까워도 늦을 수 있어요</b>반대로 가는 차는 돌아와야 해요'],
]];
html($('g0me'), person(0, 0)); html($('g0ai'), robot('happy'));
let guidePage = -1, demoStart = 0;
function drawGuide(s) {
  if (guidePage === s.page) return;
  guidePage = s.page; demoStart = performance.now();
  demo.clear();
  html($('guideTitle'), GUIDE[s.page]);
  html($('guideNext'), s.page === GUIDE.length - 1 ? '알겠어요!' : '다음');
  $('guide').dataset.page = s.page;
  if (LEGEND[s.page]) html($('legend'), LEGEND[s.page].map(([icon, text]) => `<li><span>${icon}</span><p>${text}</p></li>`).join(''));
}
const ramp = (t, from, to) => Math.max(0, Math.min(1, (t - from) / (to - from)));
function drawDemo(k) {
  if (!guidePage) return;
  const t = (performance.now() - demoStart) / 1000 % 10, rider = [{pid: 0, mood: 0}];
  const b = {pos: 6, door: 0, dir: 0, riders: [], exits: []};
  let a, waiting = [], call = null;
  if (guidePage === 1) {        // 4층 손님을 A가 태워 1층으로
    const sent = t > 2.8, on = t > 6;
    a = {pos: 2 + 2 * ramp(t, 2.8, 5) - 3 * ramp(t, 7, 9.2), door: ramp(t, 5, 5.5) - ramp(t, 6.4, 6.9) + ramp(t, 9.2, 9.6),
      dir: on ? -1 : sent ? 1 : 0, riders: on ? rider : [], exits: on ? [[1, 1]] : []};
    if (!on) waiting = [{pid: 0, floor: 4, dir: -1, car: sent ? 0 : null, mood: 0}];
    if (!sent) call = {floor: 4, pid: 0};
  } else {                      // 2명이 타고 내려가며 3층과 1층에서 한 명씩 내린다
    const one = t > 4.4;
    a = {pos: 6 - 3 * ramp(t, 1, 3.4) - 2 * ramp(t, 6, 7.4), door: ramp(t, 3.4, 3.9) - ramp(t, 5.2, 5.7) + ramp(t, 7.4, 7.9),
      dir: -1, riders: (one ? [] : [{pid: 7, mood: 0}]).concat(t > 8.6 ? [] : rider), exits: (one ? [] : [[3, 1]]).concat(t > 8.6 ? [] : [[1, 1]])};
    b.pos = 4;
  }
  if (t < demo.last) demo.clear();       // 처음으로 돌아갈 때 이어서 움직이지 않게 한다
  demo.last = t;
  demo.render({waiting, cars: [a, b]}, call, false, 8);
  demo.frame(k);
}

function drawReady(s) {
  ['a', 'b'].forEach(k => {
    const e = document.querySelector('.switch.' + k);
    e.classList.toggle('on', s.tested[k]);
    html(e.querySelector('small'), s.tested[k] ? '확인 완료!' : '눌러보세요');
  });
  const ok = s.tested.a && s.tested.b, e = document.querySelector('.switch.s');
  e.classList.toggle('on', ok);
  html(e.querySelector('small'), ok ? '준비 끝! 출발!' : 'A와 B를 먼저 눌러요');
}

let memo = {};
function drawPlay(s) {
  const m = s.match;
  if (!m) return;
  if (memo.round !== m.round) {
    memo = {round: m.round, combo: 0, aiN: 0, call: '', count: 0};
    me.clear(); ai.clear();
    html($('aiBubble'), 'AI도 같은 손님을 기다려요'); $('combo').classList.remove('show');
    html($('aiFace'), robot('calm'));
  }
  me.render(m.me, m.call, true, m.capacity); ai.render(m.ai, null, false, m.capacity);
  $('paused').classList.toggle('show', s.paused);
  html($('meScore'), secs(m.me.score)); html($('aiScore'), secs(m.ai.score));
  html($('meAngry'), m.me.angry ? `화남 ${m.me.angry}` : ''); html($('aiAngry'), m.ai.angry ? `화남 ${m.ai.angry}` : '');
  const gap = m.ai.score - m.me.score, lead = Math.abs(gap) < 0.05 ? 'even' : gap > 0 ? 'me' : 'ai';
  const at = 50 + 42 * Math.max(-1, Math.min(1, gap / 8));
  $('tug').querySelector('.fill').style.transform = `scaleX(${at / 100})`;
  $('tug').querySelector('.knob').style.left = at + '%';
  html($('lead'), {even: '막상막하!', me: `내가 ${secs(gap)} 앞서요`, ai: `AI가 ${secs(-gap)} 앞서요`}[lead]);
  html($('meFace'), person(0, lead === 'ai' ? (gap < -4 ? 2 : 1) : 0));

  if (m.aiPick && m.aiPick.n !== memo.aiN) {       // AI 로봇의 말풍선: 실제 선택과 모델의 확신
    memo.aiN = m.aiPick.n;
    const p = m.aiPick, c = 'AB'[p.car], sure = percent(p.sure);
    const line = p.sure > 0.9 ? pick([`${p.floor}층은 당연히 ${c}!`, `${p.floor}층? ${c} 출동!`])
      : p.sure > 0.7 ? pick([`${p.floor}층엔 ${c}가 좋겠어`, `흠, ${p.floor}층은 ${c}로!`]) : pick([`${p.floor}층은… ${c}?`, `고민되지만 ${c}!`]);
    html($('aiBubble'), `<b>${line}</b><small>확신 ${sure}%</small>`);
    html($('aiFace'), robot(p.sure < 0.7 ? 'think' : lead === 'me' ? 'sad' : lead === 'ai' ? 'happy' : 'calm'));
    replay($('aiBubble'), 'show');
  }
  if (m.combo > memo.combo && m.combo >= 2) {
    html($('combo'), `<b>${m.combo}</b>콤보!`);
    replay($('combo'), 'show');
    SOUND.combo(m.combo);
  }
  memo.combo = m.combo;

  const foot = document.querySelector('#play footer');
  foot.classList.toggle('asking', !!m.call);
  html($('hints'), m.hints ? '●'.repeat(m.hints) + '○'.repeat(m.maxHints - m.hints) : '다 썼어요');
  ['a', 'b'].forEach((k, i) => document.querySelector('.send.' + k).classList.toggle('tip', !!m.hint && m.hint.car === i));
  if (m.call) {
    const c = m.call, id = m.nPicks + '/' + c.floor, way = c.dir > 0 ? '위로' : '아래로';
    if (memo.call !== id) { memo.call = id; SOUND.call(); }
    html($('caller'), m.hint ? robot('happy') : person(c.pid, 0));
    html($('line'), m.hint ? `<b class="where">AI의 귓속말</b>나라면 ${'AB'[m.hint.car]}를 보낼 거야! (확신 ${percent(m.hint.sure)}%)`
      : `<b class="where">${c.floor}층 ${arrow(c.dir)}</b>${PEOPLE[c.pid % PEOPLE.length].say(c.floor, way)}`);
    const bar = $('timer').querySelector('i');
    bar.style.transform = `scaleX(${c.left})`; bar.classList.toggle('hurry', c.left < 0.4);
  } else if (m.pick) {
    const c = 'AB'[m.pick.car];
    html($('line'), m.pick.auto ? `<b class="where">시간 초과!</b>가까운 ${c}가 ${m.pick.floor}층으로 대신 출발했어요` : `<b class="where">${c} 출발!</b>${m.pick.floor}층 손님을 맡았어요`);
  } else {
    html($('caller'), person(0, 0));
    html($('line'), '<b class="where">곧 시작해요</b>첫 손님을 기다리는 중…');
  }

  const counting = s.state === 'count', n = Math.min(3, Math.ceil(s.countdown));
  $('count').classList.toggle('show', counting);
  if (counting && n !== memo.count && !moving) {
    memo.count = n; SOUND.tick();
    const b = $('count').querySelector('b');
    b.textContent = n; replay(b, 'pop');
  }
  if (!counting && memo.count) { memo.count = 0; SOUND.go(); }
}

let resultRound = 0;
function drawResult(s) {
  const r = s.result, m = s.match;
  if (!r || resultRound === m.round) return;
  resultRound = m.round;
  const won = r.winner === 'human';
  html($('champ'), won ? person(0, 0) : r.winner === 'ai' ? robot('happy') : person(0, 0) + robot('calm'));
  html($('verdict'), {human: '내가 이겼다!', ai: 'AI의 승리!', draw: '무승부!'}[r.winner]);
  html($('grade'), r.grade);
  const top = Math.max(m.me.score, m.ai.score, 0.1);
  $('barMe').style.width = 60 + m.me.score / top * 220 + 'px'; $('barAi').style.width = 60 + m.ai.score / top * 220 + 'px';
  html($('resMe'), m.me.score.toFixed(2) + '초'); html($('resAi'), m.ai.score.toFixed(2) + '초');
  html($('stats'), `<span>최고 콤보 <b>${r.combo}</b></span><span>화난 손님 나 <b>${m.me.angry}</b> · AI <b>${m.ai.angry}</b></span>${r.record ? '<span class="new">최고 기록!</span>' : ''}`);
  const t = r.turn;
  html($('turn'), t ? `<small>${t.delta < 0 ? '신의 한 수' : '승부를 가른 순간'}</small>
    <p>${t.n}번째 호출 · ${t.floor}층 ${arrow(t.dir)}</p><p>나는 <b class="${'ab'[t.mine]}">${'AB'[t.mine]}</b>  AI라면 <b class="${'ab'[t.ai]}">${'AB'[t.ai]}</b></p>
    <p class="why">평균 대기 약 ${Math.abs(t.delta).toFixed(1)}초 ${t.delta < 0 ? '이득' : '손해'}인 선택이었어요</p>`
    : `<small>한마디</small><p>${won ? '작은 선택들이 모여 이겼어요!' : '아주 비슷했어요. 한 번 더?'}</p>`);
  html($('confetti'), won ? Array.from({length: 46}, (_, i) =>
    `<i style="left:${(Math.random() * 100).toFixed(1)}%;background:${['#ff8a3d', '#3d9bff', '#ffd23f', '#45c486', '#ff6b9a'][i % 5]};animation-delay:${(Math.random() * 2.5).toFixed(2)}s;animation-duration:${(2.6 + Math.random() * 2).toFixed(2)}s"></i>`).join('') : '');
  setTimeout(won ? SOUND.win : SOUND.lose, 700);
}

const DRAW = {title: () => {}, guide: drawGuide, level: drawLevel, ready: drawReady, play: drawPlay, result: drawResult};
const screenOf = state => state === 'count' ? 'play' : state;

// ---------------------------------------------------------------- 화면 전환: 엘리베이터 문이 닫혔다가 열린다
function show(name) {
  shown = name;
  document.querySelectorAll('.screen').forEach(e => e.classList.toggle('on', e.id === name));
  document.body.dataset.screen = name;
}
const PLATE = {title: '1', guide: '2', level: '3', ready: '4', play: '5', result: '10'};
function travel() {
  moving = true;
  $('doors').querySelector('.lintel b').textContent = PLATE[screenOf(snap.state)];
  $('doors').className = 'shut';
  setTimeout(() => {
    const name = screenOf(snap.state);
    show(name); DRAW[name](snap); SOUND.ding();
    $('doors').className = '';
    setTimeout(() => { moving = false; }, 420);
  }, 480);
}
function update(s) {
  snap = s;
  document.body.dataset.level = s.level;
  const name = screenOf(s.state);
  if (shown === null) { show(name); DRAW[name](s); }
  else if (name !== shown) { if (!moving) travel(); }
  else DRAW[name](s);
}

setTheme(new URLSearchParams(location.search).get('theme'));
const events = new EventSource('/events');
events.onmessage = e => { $('lost').className = ''; update(JSON.parse(e.data)); };
events.onerror = () => { $('lost').className = 'show'; };
