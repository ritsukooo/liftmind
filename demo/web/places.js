// 건물 4개의 이름, 문구, 손님, 그림. 색과 문 재질은 themes.css에 있다.
// 판, 규칙, AI는 모든 건물에서 같다. 여기서는 이야기와 그림만 바꾼다.
'use strict';

// 되풀이되는 창문. x, y부터 cols x rows개
const windows = (x, y, cols, rows, w, h, gx, gy, fill) => Array.from({length: cols * rows}, (_, i) =>
  `<rect x="${x + i % cols * gx}" y="${y + Math.floor(i / cols) * gy}" width="${w}" height="${h}" rx="1.5" fill="${fill}"/>`).join('');
const EDGE = `stroke="${INK}" stroke-width="3" stroke-linejoin="round"`;
const ball = (x, y, r, c) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${c}" ${EDGE}/>`;
const tree = (x, c) => `<path d="M${x} 180v-34" stroke="#7a5136" stroke-width="7"/>${ball(x, 134, 19, c)}<circle cx="${x - 6}" cy="128" r="5" fill="#fff" opacity=".3"/>`;
const cherry = x => `<path d="M${x} 180v-40M${x} 158l-12-14M${x} 152l12-14" stroke="#6b4433" stroke-width="6" fill="none"/><g fill="#ffb3cf" ${EDGE}><circle cx="${x - 15}" cy="134" r="14"/><circle cx="${x + 15}" cy="133" r="14"/><circle cx="${x}" cy="118" r="18"/></g><g fill="#ffd9e7"><circle cx="${x - 6}" cy="114" r="5"/><circle cx="${x + 12}" cy="130" r="4"/><circle cx="${x - 16}" cy="132" r="4"/></g>`;
const palm = (x, h) => `<path d="M${x} 180Q${x + 8} ${180 - h / 2} ${x + 2} ${180 - h}" stroke="#8a5a3c" stroke-width="7" fill="none" stroke-linecap="round"/><g transform="translate(${x + 2} ${180 - h})" fill="#3fa878" stroke="${INK}" stroke-width="2.5" stroke-linejoin="round"><path d="M0 0Q-18-18-34 2Q-18-6 0 0ZM0 0Q18-18 34 2Q18-6 0 0ZM0 0Q-20-2-26 20Q-12 4 0 0ZM0 0Q20-2 26 20Q12 4 0 0ZM0 0Q-8-20-22-20Q-6-12 0 0ZM0 0Q8-20 22-20Q6-12 0 0Z"/></g>`;

// 층마다 놓이는 소품 (34 x 36). 앞의 4개는 층을 따라 되풀이하고, 마지막은 1층 로비
const prop = inner => `<svg viewBox="0 0 34 36">${inner}</svg>`;
const L2 = `stroke="${INK}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"`;

const PLACES = {
  apt: {
    name: '아파트', mine: '내 아파트', rival: 'AI 아파트', sign: '엘베아파트 101동',
    tag: ['퇴근하고 집에 가요', '온 동네가 모이는 곳'],
    chime: [[1319, 0, 0.5], [1047, 0.16, 0.7]],
    levels: {easy: ['쉬움', '한가한 오후', '천천히 배워보기'], normal: ['보통', '북적이는 주말', '슬슬 바빠져요'], rush: ['퇴근 러시', '저녁 7시 1층 로비', '모두 집에 가고 싶어요!']},
    yell: ['언제 와요!', '다리 아파요!', '너무해요!'],
    cast: [
      {name: '학생', style: 'bob', skin: '#ffe0c7', hair: '#4a3040', top: '#ffd24a', head: ['bow'], say: (f, d) => `${f}층이요! ${d} 갈래요!`},
      {name: '할머니', style: 'bun', skin: '#ffdcc4', hair: '#d9d5e3', top: '#f28bb0', head: ['round'], say: (f, d) => `${f}층인데~ ${d} 좀 가주게`},
      {name: '직장인', style: 'short', skin: '#ffd8b8', hair: '#2f3350', top: '#4d6bb3', body: [['tie', '#ff5a5f']], say: (f, d) => `${f}층, ${d}요! 얼른 쉬고 싶어요!`},
      {name: '꼬마', style: 'cap', skin: '#ffe3cf', hair: '#ff5f5f', top: '#58c98f', say: (f, d) => `${f}층! ${d} 슝~ 가주세요!`},
      {name: '배달원', style: 'helmet', skin: '#ffd5b0', hair: '#25b8a8', top: '#25b8a8', say: (f, d) => `배달이요! ${f}층에서 ${d}!`},
      {name: '이웃', style: 'pony', skin: '#ffdfc9', hair: '#b5653a', top: '#a98bf0', say: (f, d) => `${f}층이에요, ${d} 부탁해요~`},
      {name: '할아버지', style: 'sides', skin: '#ffd9bf', hair: '#f1eff5', top: '#8f9a6a', head: ['mustache'], mouth: 4, say: (f, d) => `허허, ${f}층에서 ${d} 가세나`},
      {name: '고양이', style: 'cat', skin: '#ffb765', mad: '#ff8a5c', hair: '#f08c3a', top: '#ff7f7f', head: ['whiskers'], say: (f, d) => `${f}층이다냥! ${d} 가자냥!`},
    ],
    building: `${tree(22, '#6fc37a')}<rect x="38" y="46" width="62" height="134" fill="#ffe9c4" ${EDGE}/><rect x="34" y="36" width="70" height="13" rx="4" fill="#e7835c" ${EDGE}/>${windows(47, 60, 2, 5, 17, 13, 27, 22, '#8fd6f5')}
      <rect x="98" y="18" width="72" height="162" fill="#fff6e6" ${EDGE}/><path d="M92 20L134-2L176 20Z" fill="#c9573a" ${EDGE}/>${windows(108, 34, 2, 5, 20, 14, 32, 23, '#8fd6f5')}
      <g fill="#e7835c">${[0, 1, 2, 3, 4].map(i => `<rect x="105" y="${49 + i * 23}" width="26" height="5"/><rect x="137" y="${49 + i * 23}" width="26" height="5"/>`).join('')}</g>
      <rect x="120" y="150" width="28" height="30" rx="3" fill="#8d97a6" ${EDGE}/><path d="M134 150v30" ${EDGE}/>${tree(184, '#5fb56d')}`,
    props: [
      '<rect x="7" y="4" width="20" height="32" rx="2" fill="#c98f62"/><circle cx="23" cy="21" r="1.800" fill="#ffd24a"/><rect x="11" y="9" width="12" height="7" rx="1" fill="#f7dfbf"/>',
      `<rect x="4" y="6" width="26" height="18" rx="2" fill="#bfe6f5" ${L2}/><path d="M17 6v18M4 15h26" ${L2}/>`,
      `<circle cx="17" cy="14" r="10" fill="#6fbf73" ${L2}/><path d="M9 24h16l-3 11H12z" fill="#e7835c" ${L2}/>`,
      `<circle cx="9" cy="28" r="6" fill="none" ${L2}/><circle cx="26" cy="28" r="6" fill="none" ${L2}/><path d="M9 28l6-12h8l3 12M15 16l4 12M13 14h5M23 16l2-4" fill="none" stroke="#ef5a5a" stroke-width="2.500"/>`,
      `<g fill="#f7f1e4" ${L2}><rect x="3" y="6" width="28" height="22" rx="2"/><path d="M12.300 6v22M21.600 6v22M3 17h28"/></g><path d="M6 10h3M15 10h3M24 10h3M6 21h3M15 21h3" stroke="#ef5a5a" stroke-width="2"/>`,
    ],
  },

  office: {
    name: '회사', mine: '내 회사', rival: 'AI 회사', sign: '(주)엘베상사 본사',
    tag: ['월요일 아침 9시', '모두가 바쁜 사옥'],
    chime: [[988, 0, 0.35], [1319, 0.14, 0.6]],
    levels: {easy: ['쉬움', '나른한 오후', '천천히 배워보기'], normal: ['보통', '회의 많은 날', '위로 아래로 바빠요'], rush: ['출근 러시', '아침 9시 1층 로비', '지각하면 큰일나요!']},
    yell: ['지각이에요!', '회의 늦어요!', '부장님보다 늦겠어!'],
    cast: [
      {name: '신입사원', style: 'short', skin: '#ffe0c7', hair: '#6b4330', top: '#f4f7ff', body: [['badge', '#2f8dff']], say: (f, d) => `신입입니다! ${f}층, ${d}요!`},
      {name: '대리', style: 'pony', skin: '#ffdcc4', hair: '#3b2c3c', top: '#7a8fd0', body: [['lapels'], ['coffee']], say: (f, d) => `커피 쏟겠어요! ${f}층, ${d}요`},
      {name: '부장님', style: 'comb', skin: '#ffcfa8', hair: '#3a3540', top: '#4a4f63', body: [['tie', '#e2574c']], say: (f, d) => `어허, ${f}층이네. ${d} 가지`},
      {name: '택배 기사', style: 'cap', skin: '#f5c39a', hair: '#3f7fe0', top: '#3f7fe0', body: [['box']], say: (f, d) => `택배요! ${f}층에서 ${d}!`},
      {name: '전산팀', style: 'messy', skin: '#ffe0c7', hair: '#4b3a5a', top: '#5cb88f', head: ['square', 'phones'], say: (f, d) => `서버 보러 ${f}층에서 ${d} 가요`},
      {name: '디자이너', style: 'long', skin: '#ffe3d2', hair: '#c4573f', top: '#ff8fa8', body: [['badge', '#8f5fe0']], say: (f, d) => `시안 최종이요! ${f}층, ${d}~`},
      {name: '회장님', style: 'sides', skin: '#ffd2b0', hair: '#eef0f6', top: '#5a3550', body: [['bowtie', '#ffd24a']], head: ['mustache'], mouth: 4, say: (f, d) => `나 회장일세. ${f}층, ${d}!`},
      {name: '햄스터 주임', style: 'hamster', skin: '#ffd08a', mad: '#ff9a66', hair: '#e09a48', top: '#8b96b5', under: 'cheeks', head: ['nose', 'whiskers'], mouth: 3, body: [['tie', '#ffd24a']], say: (f, d) => `찍! ${f}층에서 ${d} 찍찍!`},
    ],
    building: `<rect x="8" y="78" width="50" height="102" fill="#8fb2d6" ${EDGE}/>${windows(16, 88, 3, 6, 9, 9, 13, 14, '#dff1ff')}
      <rect x="56" y="12" width="84" height="168" fill="#4f7fb8" ${EDGE}/><path d="M56 12L96-6V12Z" fill="#3a639a" ${EDGE}/><path d="M112 12V-12" ${EDGE}/><circle cx="112" cy="-13" r="3.500" fill="#ff5a5f"/>
      ${windows(64, 22, 5, 8, 10, 10, 14.5, 15, '#cfe9ff')}${windows(78.5, 37, 1, 3, 10, 10, 14, 30, '#ffe27a')}${windows(107.5, 52, 1, 2, 10, 10, 14, 45, '#ffe27a')}
      <rect x="138" y="58" width="50" height="122" fill="#6f93bd" ${EDGE}/>${windows(146, 68, 3, 7, 9, 9, 13, 15, '#dff1ff')}
      <rect x="70" y="146" width="56" height="34" fill="#dff1ff" ${EDGE}/><path d="M98 146v34M84 146v34M112 146v34" ${EDGE}/><rect x="64" y="139" width="68" height="9" rx="3" fill="#24405f" ${EDGE}/>`,
    props: [
      `<rect x="3" y="20" width="28" height="3" fill="#a77b52" ${L2}/><path d="M6 23v12M28 23v12" ${L2}/><rect x="9" y="7" width="16" height="11" rx="1.500" fill="#2b3a55" ${L2}/><path d="M12 11h7M12 14h4" stroke="#7df9ff" stroke-width="1.500"/>`,
      `<rect x="9" y="12" width="16" height="23" rx="2" fill="#eef3f8" ${L2}/><path d="M11 12V5Q11 2 17 2T23 5v7z" fill="#8fd6f5" ${L2}/><path d="M14 20h2M18 20h2" stroke="#ef5a5a" stroke-width="3"/>`,
      `<rect x="4" y="4" width="26" height="17" rx="1.500" fill="#fff" ${L2}/><path d="M8 17l5-5 4 3 8-8" fill="none" stroke="#ef5a5a" stroke-width="2.200"/><path d="M10 21l-3 14M24 21l3 14" ${L2}/>`,
      `<rect x="5" y="13" width="24" height="21" rx="2" fill="#cfd8e4" ${L2}/><rect x="9" y="6" width="16" height="8" fill="#fff" ${L2}/><rect x="9" y="22" width="16" height="4" fill="#6f7f99"/><circle cx="25" cy="17" r="1.500" fill="#45c486"/>`,
      `<rect x="3" y="17" width="10" height="18" rx="2" fill="#4a5a78" ${L2}/><rect x="22" y="17" width="10" height="18" rx="2" fill="#4a5a78" ${L2}/><path d="M13 23h9" stroke="#ff5a5f" stroke-width="3"/><circle cx="8" cy="21" r="1.800" fill="#45e08a"/><circle cx="27" cy="21" r="1.800" fill="#45e08a"/>`,
    ],
  },

  school: {
    name: '학교', mine: '내 학교', rival: 'AI 학교', sign: '엘베대학교 공학관',
    tag: ['강의실은 왜 늘 꼭대기', '벚꽃 핀 높은 강의동'],
    chime: [[1047, 0, 0.35], [831, 0.16, 0.35], [932, 0.32, 0.35], [622, 0.48, 0.6]],
    levels: {easy: ['쉬움', '여유로운 공강', '천천히 배워보기'], normal: ['보통', '수업 바뀌는 시간', '위로 아래로 바빠요'], rush: ['1교시 러시', '수업 5분 전 1층', '교수님보다 빨리!']},
    yell: ['지각이에요!', '출석 불러요!', '시험이란 말이에요!'],
    cast: [
      {name: '잠옷 학생', style: 'messy', skin: '#ffe0c7', hair: '#5a3d30', top: '#a9d4ff', body: [['stripes', '#fff']], head: ['mask'], say: (f, d) => `방금 깼어요… ${f}층, ${d}요`},
      {name: '과잠 학생', style: 'bob', skin: '#ffdfc9', hair: '#33304a', top: '#2f5fb3', sleeve: '#fff', body: [['letter']], say: (f, d) => `${f}층이요! 팀플 하러 ${d}!`},
      {name: '조교', style: 'pony', skin: '#ffe6d6', hair: '#7a4a35', top: '#e9edf5', body: [['lapels'], ['coffee']], head: ['square'], say: (f, d) => `채점하러 ${f}층에서 ${d}…`},
      {name: '교수님', style: 'wild', skin: '#ffd2b0', hair: '#f1eff5', top: '#8a6242', body: [['bowtie', '#e2574c']], head: ['round', 'mustache'], mouth: 4, say: (f, d) => `${f}층일세. ${d}! 출석 부르네`},
      {name: '새내기', style: 'short', skin: '#ffe3cf', hair: '#9a6238', top: '#ffd24a', body: [['straps', '#ff7f7f']], head: ['sprout'], say: (f, d) => `새내기예요! ${f}층, ${d}요!`},
      {name: '체대생', style: 'messy', skin: '#eab489', mad: '#ff9078', hair: '#2f2a35', top: '#ef5a5a', sleeve: '#eab489', body: [['number']], head: ['band'], say: (f, d) => `계단은 무리! ${f}층, ${d}요!`},
      {name: '밴드부', style: 'curly', skin: '#c98d63', mad: '#ea7a5c', hair: '#3d2b2b', top: '#8f5fe0', head: ['phones'], say: (f, d) => `합주 늦었어요! ${f}층, ${d}~`},
      {name: '캠퍼스 오리', style: 'duck', skin: '#fff3b8', mad: '#ffb07a', hair: '#ffd24a', top: '#3fa878', head: ['beak'], body: [['straps', '#5b8def']], say: (f, d) => `꽥! ${f}층에서 ${d} 꽥꽥!`},
    ],
    building: `<rect x="14" y="72" width="60" height="108" fill="#d9825f" ${EDGE}/>${windows(24, 84, 2, 5, 15, 11, 25, 19, '#fff0c9')}<rect x="126" y="72" width="60" height="108" fill="#d9825f" ${EDGE}/>${windows(136, 84, 2, 5, 15, 11, 25, 19, '#fff0c9')}
      <rect x="68" y="30" width="64" height="150" fill="#c46a4a" ${EDGE}/><path d="M62 32L100-6L138 32Z" fill="#3f7d5c" ${EDGE}/><path d="M100-6V-22" ${EDGE}/><path d="M100-22h18l-5 5 5 5h-18z" fill="#ffd24a" stroke="${INK}" stroke-width="2"/>
      <circle cx="100" cy="54" r="16" fill="#fff" ${EDGE}/><path d="M100 44v10l7 4" fill="none" ${EDGE}/>${windows(79, 80, 2, 3, 15, 13, 27, 20, '#fff0c9')}
      <path d="M86 180v-24q0-12 14-12t14 12v24z" fill="#5b3a29" ${EDGE}/><rect x="8" y="66" width="70" height="8" rx="2" fill="#fff0dc" ${EDGE}/><rect x="122" y="66" width="70" height="8" rx="2" fill="#fff0dc" ${EDGE}/>${cherry(14)}${cherry(188)}`,
    props: [
      `<rect x="3" y="4" width="28" height="20" rx="1.500" fill="#3f7d5c" stroke="#b98a52" stroke-width="2.500"/><path d="M8 10h9M8 14h14M8 18h6" stroke="#fff" stroke-width="1.500"/>`,
      `<rect x="5" y="3" width="24" height="33" fill="#b98a52" ${L2}/><path d="M5 14h24M5 25h24" ${L2}/><path d="M9 13V6M13 13V5M17 13V7M22 13V6M10 24v-7M15 24v-8M20 24v-6M24 24v-8M9 35v-8M18 35v-7M23 35v-8" stroke="#ef5a5a" stroke-width="3"/><path d="M13 13V5M15 24v-8M23 35v-8" stroke="#5b8def" stroke-width="3"/>`,
      `<rect x="3" y="20" width="28" height="3.500" fill="#e0ae74" ${L2}/><path d="M7 23v12M27 23v12" ${L2}/><path d="M9 19h9v-3H9zM11 16h9v-3h-9z" fill="#5b8def" ${L2}/><path d="M25 19q-3-5 0-8 3 3 0 8z" fill="#7bd36b" ${L2}/>`,
      `<g ${L2}><rect x="5" y="4" width="8" height="32" fill="#7fb7d9"/><rect x="13" y="4" width="8" height="32" fill="#ffd24a"/><rect x="21" y="4" width="8" height="32" fill="#7fb7d9"/></g><path d="M7.500 9h3M15.500 9h3M23.500 9h3M11 20v3M19 20v3M27 20v3" stroke="${INK}" stroke-width="1.800"/>`,
      `<rect x="2" y="4" width="30" height="24" rx="1.500" fill="#e3bd8a" stroke="#8a5a3c" stroke-width="2.500"/><rect x="6" y="8" width="8" height="10" fill="#fff"/><rect x="16" y="7" width="7" height="9" fill="#ffb3cf"/><rect x="25" y="9" width="5" height="8" fill="#a9d4ff"/><rect x="15" y="18" width="11" height="7" fill="#fff3a8"/>`,
    ],
  },

  valley: {
    name: '실리콘밸리', mine: '내 사옥', rival: 'AI 사옥', sign: 'ELEVATE Inc.',
    tag: ['혁신보다 급한 엘베', '야자수 옆 통유리 사옥'],
    chime: [[1175, 0, 0.22], [1568, 0.1, 0.22], [2093, 0.2, 0.5]],
    levels: {easy: ['쉬움', '조용한 재택근무 날', '천천히 배워보기'], normal: ['보통', '밤샘 해커톤', '위로 아래로 바빠요'], rush: ['발표날 러시', '신제품 공개 10분 전', '투자자가 기다려요!']},
    yell: ['발표가 1분 뒤예요!', '투자자 가버려요!', '서버 터졌어요!'],
    cast: [
      {name: '개발자', style: 'hood', skin: '#ffe0c7', hair: '#4a3040', top: '#6b7390', head: ['square'], body: [['laptop']], say: (f, d) => `배포하러 ${f}층에서 ${d} 가요`},
      {name: '창업자', style: 'short', skin: '#f5c9a3', hair: '#3a3540', top: '#2c2a38', head: ['round'], say: (f, d) => `세상을 바꾸러 ${f}층, ${d}!`},
      {name: '투자자', style: 'short', skin: '#ffd2b0', hair: '#cfd2dc', top: '#3f6f8f', body: [['lapels'], ['tie', '#ffd24a']], head: ['shades'], say: (f, d) => `얼마면 되죠? ${f}층, ${d}`},
      {name: '배달 로봇', style: 'bot', skin: '#eaf4f7', mad: '#ffb8a8', hair: '#ff8a3d', top: '#ff8a3d', body: [['wheels']], say: (f, d) => `삐빅. ${f}층. ${d}. 배달 중.`},
      {name: '디자이너', style: 'beanie', skin: '#ffe3d2', hair: '#e2574c', top: '#f2c14e', head: ['pods'], say: (f, d) => `1픽셀 고치러 ${f}층, ${d}요`},
      {name: 'AI 연구원', style: 'long', skin: '#c98d63', mad: '#ea7a5c', hair: '#33263d', top: '#f4f7ff', body: [['badge', '#8f5fe0']], head: ['visor'], say: (f, d) => `학습 끝났대요! ${f}층, ${d}!`},
      {name: '서퍼', style: 'curly', skin: '#f0b98c', mad: '#ff9078', hair: '#f2cf6a', top: '#22b5b0', body: [['flowers']], say: (f, d) => `파도 좋던데~ ${f}층, ${d}~`},
      {name: '사내견', style: 'shiba', skin: '#eda75a', mad: '#ff8a5c', hair: '#d98a3d', top: '#5b8def', under: 'muzzle', head: ['nose'], mouth: 3, body: [['badge', '#ef5a5a']], say: (f, d) => `멍! ${f}층에서 ${d} 멍멍!`},
    ],
    building: `${palm(16, 92)}<path d="M30 180V104Q30 86 48 86H152Q172 86 172 104V180Z" fill="#f4f2fb" ${EDGE}/>${windows(40, 104, 9, 3, 11, 15, 14.2, 24, '#9fdcf2')}
      <path d="M66 180V28Q66-4 100-4T134 28V180Z" fill="#8fdcf0" ${EDGE}/><path d="M66 46H134M66 66H134M66 86H134M66 106H134M66 126H134M66 146H134M100-4V180" stroke="#fff" stroke-width="2.500" opacity=".8"/><path d="M74 170V30Q76 10 90 6" fill="none" stroke="#fff" stroke-width="5" opacity=".7" stroke-linecap="round"/>
      <circle cx="100" cy="28" r="13" fill="#fff" ${EDGE}/><path d="M100 20l7 9h-14zM100 38l-5-6h10z" fill="#ff6b9a"/><rect x="84" y="154" width="32" height="26" rx="4" fill="#2b2350" ${EDGE}/><path d="M100 154v26" stroke="#7df9ff" stroke-width="2.500"/>${palm(182, 116)}`,
    props: [
      `<path d="M3 34Q2 18 14 15Q22 12 28 20Q33 28 31 34Z" fill="#ff8a5c" ${L2}/><path d="M11 18q6 5 13 1" fill="none" ${L2}/>`,
      `<path d="M3 20h28M6 20v15M28 20v15" ${L2}/><rect x="4" y="5" width="13" height="11" rx="1.500" fill="#2b2350" ${L2}/><rect x="18" y="5" width="13" height="11" rx="1.500" fill="#2b2350" ${L2}/><path d="M7 9h6M7 12h4" stroke="#7bf0b0" stroke-width="1.500"/><path d="M21 13l3-4 2 2 2-3" fill="none" stroke="#ff8fc0" stroke-width="1.500"/>`,
      `<path d="M2 18h30v3H2z" fill="#2f9e8f" ${L2}/><path d="M17 18v-5M6 21l-2 14M28 21l2 14" ${L2}/><circle cx="9" cy="9" r="2.500" fill="#fff" ${L2}/><circle cx="25" cy="10" r="4" fill="#ef5a5a" ${L2}/>`,
      `<path d="M17 24Q4 22 5 8Q14 10 17 20Q20 4 30 5Q31 20 17 24Z" fill="#4fb98a" ${L2}/><path d="M10 24h14l-2 11H12z" fill="#fff" ${L2}/>`,
      `<rect x="3" y="4" width="28" height="18" rx="2" fill="#2b2350" ${L2}/><path d="M17 7l5 6H12zM17 20l-4-5h8z" fill="#ff6b9a"/><path d="M5 35v-8h24v8z" fill="#c9a06a" ${L2}/>`,
    ],
  },
};
const PLACE_IDS = Object.keys(PLACES);

// 화면 아래쪽 배경 (1024 x 220)
const skyline = list => list.map((h, i) => `<rect x="${i * 76 - 10}" y="${220 - h}" width="${60 + i % 3 * 12}" height="${h + 4}" rx="7" fill="var(--city)"/>${windows(i * 76 + 2, 220 - h + 14, 3, Math.floor((h - 16) / 22), 8, 9, 15, 22, 'var(--citywin)')}`).join('');
const at = (x, s, inner) => `<g transform="translate(${x} ${220 - 180 * s}) scale(${s})">${inner}</g>`;
const SCENERY = {
  apt: () => skyline([60, 130, 84, 170, 110, 150, 72, 190, 120, 96, 160, 78, 140, 104]) + at(0, 0.8, tree(30, '#7ecb86')) + at(560, 0.7, tree(30, '#7ecb86')) + at(950, 0.9, tree(40, '#7ecb86')),
  office: () => skyline([150, 205, 120, 180, 215, 140, 190, 110, 205, 160, 212, 130, 195, 150]) + '<path d="M0 214H1024" stroke="#fff" stroke-width="5" stroke-dasharray="34 22" opacity=".5"/>',
  school: () => `<path d="M0 220V150Q160 80 330 140T660 120T1024 150V220Z" fill="#a9dba6"/>` + at(206, 0.85, PLACES.school.building) + at(690, 0.7, PLACES.school.building) + [4, 120, 420, 560, 880, 985].map((x, i) => at(x, i % 2 ? 0.85 : 1.05, cherry(20))).join(''),
  valley: () => `<path d="M0 220V130Q140 60 300 130T640 110T1024 120V220Z" fill="#5a3572"/><g stroke="#ff6b5c" fill="none"><path d="M300 30V220M640 30V220" stroke-width="15"/><path d="M60 160Q200 150 300 34Q470 250 640 34Q740 150 900 160" stroke-width="5"/><path d="M0 168H1024" stroke-width="11"/><path d="${Array.from({length: 13}, (_, i) => { const x = 326 + i * 24, u = (x - 470) / 170; return `M${x} ${(142 - 108 * u * u).toFixed(0)}V168`; }).join('')}" stroke-width="2.500"/></g><path d="M0 220V196Q250 180 512 196T1024 192V220Z" fill="#3a2450"/>` + at(-8, 1.1, palm(30, 120)) + at(225, 0.9, palm(20, 96)) + at(770, 1, palm(20, 104)) + at(945, 1.2, palm(30, 128)),
};
