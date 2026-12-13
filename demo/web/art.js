// 캐릭터 그림 (SVG). 작은 크기에서도 표정이 보이도록 머리를 크게, 눈과 입을 굵게 그린다.
// 손님은 places.js의 설명(머리 모양, 색, 소품)을 여기 있는 부품으로 조합해 만든다.
'use strict';
const INK = '#3b2a3f';
const LINE = `stroke="${INK}" stroke-width="2.6" stroke-linejoin="round"`;
const THIN = `stroke="${INK}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"`;
const SHORT = 'M8 31Q6 7 34 6Q62 7 60 31Q57 20 48 17Q30 22 20 15Q11 20 8 31Z';

// 머리 모양: [얼굴 뒤, 얼굴 앞]. h = 머리(모자) 색, p = 손님 정보
const HAIR = {
  bob: [h => `<path d="M6 34Q3 4 34 4T62 34V50Q58 55 52 51L16 51Q10 55 6 50Z" fill="${h}" ${LINE}/>`,
    h => `<path d="M8 32Q8 7 34 7T60 32Q56 21 46 19Q44 24 38 19Q32 25 26 19Q14 20 8 32Z" fill="${h}" ${LINE}/>`],
  bun: [h => `<circle cx="34" cy="6" r="8" fill="${h}" ${LINE}/><path d="M7 36Q4 8 34 8T61 36Q58 44 54 44H14Q9 43 7 36Z" fill="${h}" ${LINE}/>`,
    h => `<path d="M8 31Q9 9 34 9T60 31Q52 17 34 18Q16 17 8 31Z" fill="${h}" ${LINE}/>`],
  short: [null, h => `<path d="${SHORT}" fill="${h}" ${LINE}/>`],
  cap: [null, h => `<path d="M9 26Q11 4 34 4T59 26Z" fill="${h}" ${LINE}/><path d="M30 26Q52 18 67 27Q64 32 50 29Q40 27 30 26Z" fill="${h}" ${LINE}/><circle cx="34" cy="4" r="3" fill="#fff" stroke="${INK}" stroke-width="2"/>`],
  helmet: [null, h => `<path d="M6 30Q6 3 34 3T62 30Q50 22 34 22T6 30Z" fill="${h}" ${LINE}/><path d="M27 4h14v18H27z" fill="#fff" opacity=".85"/><path d="M6 30Q6 3 34 3T62 30" fill="none" ${LINE}/>`],
  pony: [h => `<path d="M52 18Q72 16 67 48Q64 58 57 50Q60 36 50 28Z" fill="${h}" ${LINE}/>`,
    h => `<path d="M8 33Q7 7 34 7T60 32Q57 20 44 15Q30 26 14 22Q9 26 8 33Z" fill="${h}" ${LINE}/>`],
  sides: [null, h => `<path d="M8 36Q3 30 8 22Q12 24 12 34ZM60 36Q65 30 60 22Q56 24 56 34Z" fill="${h}" ${LINE}/>`],
  comb: [null, h => `<path d="M8 36Q2 28 9 18Q14 22 12 34ZM60 36Q66 28 59 18Q54 22 56 34Z" fill="${h}" ${LINE}/><path d="M24 13Q21 2 30-2M33 11Q32 0 42-3M42 13Q44 4 53 3" fill="none" stroke="${h}" stroke-width="3" stroke-linecap="round"/>`],
  messy: [null, h => `<path d="M7 34Q4 16 12 12L8 4L19 8L22-1L31 6L40-2L43 7L55 2L54 11L65 12L59 20Q62 26 61 34Q56 23 48 21L44 26L36 20L28 26L22 20Q12 23 7 34Z" fill="${h}" ${LINE}/>`],
  long: [h => `<path d="M7 26Q-2 50 5 68Q14 71 17 60L14 40ZM61 26Q70 50 63 68Q54 71 51 60L54 40Z" fill="${h}" ${LINE}/>`,
    h => `<path d="M7 36Q5 6 34 6T61 36Q57 20 35 14Q12 20 7 36Z" fill="${h}" ${LINE}/>`],
  curly: [null, h => `<g fill="${h}" ${LINE}>${[[9, 28], [12, 16], [22, 8], [34, 4], [46, 8], [56, 16], [59, 28]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="8"/>`).join('')}</g><path d="M9 28Q10 8 34 5T59 28Q50 18 34 19T9 28Z" fill="${h}"/><path d="M13 27Q22 17 34 19T55 27" fill="none" ${LINE}/>`],
  wild: [h => `<path d="M10 46Q-3 43 2 32Q-5 22 5 18Q4 6 17 8Q24-3 34 4Q45-3 51 8Q64 6 63 18Q73 22 66 32Q71 43 58 46Z" fill="${h}" ${LINE}/>`,
    h => `<path d="M9 38Q0 28 9 17Q16 23 12 37ZM59 38Q68 28 59 17Q52 23 56 37Z" fill="${h}" ${LINE}/>`],
  hood: [(h, p) => `<path d="M2 40Q-1-2 34-2T66 40Q66 62 52 63H16Q2 62 2 40Z" fill="${p.top}" ${LINE}/>`,
    (h, p) => `<path d="M11 29Q15 11 34 11T57 29Q47 19 39 22Q28 17 11 29Z" fill="${h}" ${LINE}/><ellipse cx="34" cy="34" rx="27.5" ry="27" fill="none" stroke="${INK}" stroke-width="9"/><ellipse cx="34" cy="34" rx="27.5" ry="27" fill="none" stroke="${p.top}" stroke-width="4.5"/>`],
  beanie: [null, h => `<circle cx="34" cy="-4" r="5.5" fill="#fff" ${LINE}/><path d="M8 24Q8-2 34-2T60 24Z" fill="${h}" ${LINE}/><path d="M5 20Q34 10 63 20V29Q34 19 5 29Z" fill="${h}" ${LINE}/><path d="M16 18v8M25 16v8M34 15v8M43 16v8M52 18v8" ${THIN} opacity=".45"/>`],
  cat: [h => `<path d="M9 24L8 3Q18 4 26 12ZM59 24L60 3Q50 4 42 12Z" fill="${h}" ${LINE}/><path d="M13 16L12 8Q17 9 21 13ZM55 16L56 8Q51 9 47 13Z" fill="#ffd9c9"/>`,
    () => '<path d="M34 11v8M27 12l1 6M41 12l-1 6" stroke="#d9702a" stroke-width="3" stroke-linecap="round"/>'],
  hamster: [h => `<circle cx="13" cy="12" r="9" fill="${h}" ${LINE}/><circle cx="55" cy="12" r="9" fill="${h}" ${LINE}/><circle cx="13" cy="12" r="4.5" fill="#ffb3b8"/><circle cx="55" cy="12" r="4.5" fill="#ffb3b8"/>`,
    h => `<path d="M17 18Q24 10 34 10T51 18Q44 27 34 22Q24 27 17 18Z" fill="${h}"/>`],
  shiba: [h => `<path d="M8 26L7 1Q19 3 28 12ZM60 26L61 1Q49 3 40 12Z" fill="${h}" ${LINE}/><path d="M12 17L11 7Q17 8 22 13ZM56 17L57 7Q51 8 46 13Z" fill="#fff1dc"/>`,
    () => '<g fill="#fff6e8"><ellipse cx="23" cy="23" rx="4.500" ry="3"/><ellipse cx="45" cy="23" rx="4.500" ry="3"/></g>'],
  duck: [null, h => `<path d="M33 11Q24 2 31-5Q34 1 40-5Q44 3 36 11Z" fill="${h}" ${LINE}/>`],
  bot: [h => `<path d="M55 10V-5" ${LINE}/><path d="M55-6h-13l4 4-4 4h13z" fill="${h}" ${THIN}/>`,
    h => `<path d="M7 23V21Q7 8 20 8H48Q61 8 61 21V23Z" fill="${h}" ${LINE}/><circle cx="18" cy="16" r="2.500" fill="#fff"/><circle cx="26" cy="16" r="2.500" fill="#fff"/>`],
};

// 얼굴색 위, 표정 아래에 깔리는 무늬
const UNDER = {
  cheeks: '<g fill="#fff6e8"><ellipse cx="17" cy="45" rx="10" ry="9"/><ellipse cx="51" cy="45" rx="10" ry="9"/><ellipse cx="34" cy="48" rx="10" ry="8"/></g>',
  muzzle: '<path d="M9 42Q18 32 29 40Q34 34 39 40Q50 32 59 42Q55 59 34 59T9 42Z" fill="#fff6e8"/>',
};

// 머리 쪽 소품
const ON_HEAD = {
  bow: () => `<path d="M50 10l7-4 1 8z" fill="#ff6b81" stroke="${INK}" stroke-width="2"/>`,
  round: () => '<g fill="none" stroke="#7b5a86" stroke-width="2.2"><circle cx="23" cy="34" r="8.500"/><circle cx="45" cy="34" r="8.500"/><path d="M31.500 33h5"/></g>',
  square: () => `<g fill="none" stroke="${INK}" stroke-width="2.6"><rect x="13" y="26" width="18.500" height="15" rx="4"/><rect x="36.500" y="26" width="18.500" height="15" rx="4"/><path d="M31.500 32h5"/></g>`,
  mustache: p => `<path d="M24 45Q29 40 34 44Q39 40 44 45Q39 49 34 46Q29 49 24 45Z" fill="${p.hair}" ${THIN}/>`,
  whiskers: () => `<path d="M2 38l10 1M2 45l10-2M66 38l-10 1M66 45l-10-2" ${THIN}/>`,
  phones: () => `<path d="M5 36Q3 0 34 0T63 36" fill="none" stroke="${INK}" stroke-width="7"/><path d="M5 36Q3 0 34 0T63 36" fill="none" stroke="#5fd0ff" stroke-width="2.500"/><rect x="-1" y="27" width="11" height="19" rx="5" fill="#5fd0ff" ${LINE}/><rect x="58" y="27" width="11" height="19" rx="5" fill="#5fd0ff" ${LINE}/>`,
  pods: () => `<g fill="#fff" ${THIN}><path d="M5 35q6-2 6 4l-2 9h-4z"/><path d="M63 35q-6-2-6 4l2 9h4z"/></g>`,
  mask: () => `<path d="M11 17Q34 5 57 17Q58 27 45 27Q37 27 34 22Q31 27 23 27Q10 27 11 17Z" fill="#8f7be8" ${LINE}/><path d="M18 18q4 4 9 1M41 19q5 3 9-1" fill="none" stroke="#fff" stroke-width="2.200" stroke-linecap="round"/>`,
  sprout: () => `<path d="M34 8V-2" fill="none" stroke="#3f8f4a" stroke-width="3.500" stroke-linecap="round"/><path d="M34-1Q22 1 20-9Q32-11 34-1ZM34-1Q46 1 48-9Q36-11 34-1Z" fill="#7bd36b" ${THIN}/>`,
  band: () => `<path d="M8 23Q34 11 60 23V30Q34 18 8 30Z" fill="#ff5a5f" ${LINE}/>`,
  visor: () => `<path d="M6 22Q34 12 62 22" fill="none" stroke="${INK}" stroke-width="7"/><rect x="11" y="9" width="46" height="17" rx="7" fill="#2b2350" ${LINE}/><path d="M18 15h20" stroke="#7df9ff" stroke-width="3" stroke-linecap="round"/>`,
  shades: () => `<path d="M12 13h20v5q-2 8-10 8t-10-8zM36 13h20v5q-2 8-10 8t-10-8zM31 15h6" fill="#2b2350" ${THIN}/><path d="M16 17l4-2M40 17l4-2" stroke="#fff" stroke-width="2" stroke-linecap="round"/>`,
  beak: () => `<path d="M21 46Q27 40 34 42Q41 40 47 46Q44 54 34 54T21 46Z" fill="#ff9d2e" ${LINE}/><path d="M22 46.500Q34 49 46 46.500" fill="none" ${THIN}/>`,
  nose: () => `<ellipse cx="34" cy="41" rx="4.200" ry="3" fill="${INK}"/>`,
};

// 몸 쪽 소품
const text = (t, size) => `<text x="34" y="80" text-anchor="middle" font-size="${size}" fill="#fff">${t}</text>`;
const ON_BODY = {
  tie: c => `<path d="M34 62l-3 4 3 12 3-12z" fill="${c}" stroke="${INK}" stroke-width="1.500"/>`,
  bowtie: c => `<path d="M34 66l-8-4v8zM34 66l8-4v8z" fill="${c}" ${THIN}/>`,
  badge: c => `<path d="M26 60L34 73L42 60" fill="none" stroke="${c}" stroke-width="2.800"/><rect x="28.500" y="71" width="11" height="9" rx="1.500" fill="#fff" ${THIN}/><circle cx="32" cy="75" r="1.600" fill="${c}"/>`,
  coffee: () => `<path d="M4 66h13l-2 15h-9z" fill="#fff" ${THIN}/><path d="M5.500 71h10l-.700 5h-8.600z" fill="#b9713f"/><rect x="3" y="62.500" width="15" height="4.500" rx="2" fill="#5b3a29" ${THIN}/>`,
  box: () => `<rect x="20" y="66" width="28" height="17" rx="2" fill="#dba566" ${LINE}/><path d="M31 66h6v8h-6z" fill="#fff3d6" opacity=".9"/>`,
  stripes: c => `<path d="M26 63v19M34 61v21M42 63v19" stroke="${c}" stroke-width="3.500"/>`,
  letter: () => `<path d="M34 60v4" ${THIN}/>${text('E', 17)}`,
  number: () => text('7', 18),
  straps: c => `<path d="M25 61v21M43 61v21" stroke="${INK}" stroke-width="7"/><path d="M25 61v21M43 61v21" stroke="${c}" stroke-width="3.500"/>`,
  lapels: () => `<path d="M27 60l7 11 7-11M34 71v11" fill="none" ${THIN}/>`,
  laptop: () => `<rect x="19" y="66" width="30" height="17" rx="3" fill="#cfd6e4" ${LINE}/><circle cx="34" cy="74.500" r="2.600" fill="#fff"/>`,
  flowers: () => '<g fill="#fff"><circle cx="26" cy="70" r="3"/><circle cx="41" cy="66" r="3"/><circle cx="36" cy="77" r="3"/></g><g fill="#ffd24a"><circle cx="26" cy="70" r="1.200"/><circle cx="41" cy="66" r="1.200"/><circle cx="36" cy="77" r="1.200"/></g>',
  wheels: () => `<circle cx="23" cy="80" r="6" fill="#4a4660" ${LINE}/><circle cx="45" cy="80" r="6" fill="#4a4660" ${LINE}/>`,
};

// 표정: 0 만족, 1 지루함, 2 화남. 콧수염이 있으면 입을 b만큼 아래로
function face(m, b) {
  if (m === 0) {
    return `<g fill="${INK}"><ellipse cx="23" cy="34" rx="4.6" ry="5.8"/><ellipse cx="45" cy="34" rx="4.6" ry="5.8"/></g>
      <g fill="#fff"><circle cx="24.6" cy="31.5" r="2"/><circle cx="46.6" cy="31.5" r="2"/><circle cx="21.5" cy="36.5" r="1"/><circle cx="43.5" cy="36.5" r="1"/></g>
      <g fill="#ff8f9f" opacity=".75"><ellipse cx="15" cy="42" rx="4.5" ry="2.8"/><ellipse cx="53" cy="42" rx="4.5" ry="2.8"/></g>
      <path d="M27 ${43 + b}Q34 ${45 + b} 41 ${43 + b}Q40 ${53 + b} 34 ${53 + b}T27 ${43 + b}Z" fill="#b8324f" stroke="${INK}" stroke-width="2" stroke-linejoin="round"/>`;
  }
  if (m === 1) {
    return `<g fill="${INK}"><path d="M17.5 33h11q0 6-5.500 6t-5.500-6zM39.5 33h11q0 6-5.500 6t-5.500-6z"/></g>
      <path d="M16.5 32.5h13M38.5 32.5h13" stroke="${INK}" stroke-width="3" stroke-linecap="round"/>
      <path d="M28 ${48 + b}q3-3 6 0t6 0" fill="none" stroke="${INK}" stroke-width="2.8" stroke-linecap="round"/>
      <path d="M57 15q6 8 0 11q-6-3 0-11z" fill="#6cc7ff" stroke="${INK}" stroke-width="1.8"/>`;
  }
  return `<path d="M14 25l13 6M54 25l-13 6" stroke="${INK}" stroke-width="4" stroke-linecap="round"/>
    <g fill="#fff" stroke="${INK}" stroke-width="2"><ellipse cx="23" cy="36" rx="5.5" ry="5"/><ellipse cx="45" cy="36" rx="5.5" ry="5"/></g>
    <g fill="${INK}"><circle cx="24.5" cy="36.5" r="2.3"/><circle cx="43.5" cy="36.5" r="2.3"/></g>
    <path d="M25 ${52 + b}Q34 ${43 + b} 43 ${52 + b}Z" fill="#8e1f38" stroke="${INK}" stroke-width="2.4" stroke-linejoin="round"/>
    <path d="M53 5q4 4 2 9M63 8q-5 2-9 0M57 18q0-5 5-7" fill="none" stroke="#ff2d4d" stroke-width="3" stroke-linecap="round"/>`;
}

// 사람 한 명. viewBox 70 x 84 (머리가 전체의 3/4). cast = 그 건물의 손님 목록
function drawPerson(p, m) {
  const [back, front] = HAIR[p.style], skin = m === 2 ? p.mad || '#ff9d8c' : p.skin, sleeve = p.sleeve || p.top;
  const head = p.style === 'bot' ? `<rect x="7" y="9" width="54" height="51" rx="15" fill="${skin}" ${LINE}/>`
    : `<ellipse cx="34" cy="35" rx="26.5" ry="25" fill="${skin}" ${LINE}/>`;
  return `<svg viewBox="0 0 70 84" class="person m${m}">
    <g class="bodyg"><path d="M19 82Q17 60 34 59T49 82Z" fill="${p.top}" ${LINE}/>
    <path d="M21 66q-8 2-9 9M47 66q8 2 9 9" fill="none" stroke="${INK}" stroke-width="7" stroke-linecap="round"/>
    <path d="M21 66q-8 2-9 9M47 66q8 2 9 9" fill="none" stroke="${sleeve}" stroke-width="3" stroke-linecap="round"/>${(p.body || []).map(([k, c]) => ON_BODY[k](c)).join('')}</g>
    <g class="headg">${back ? back(p.hair, p) : ''}${head}${p.under ? UNDER[p.under] : ''}
    ${face(m, p.mouth || 0)}${front(p.hair, p)}${(p.head || []).map(k => ON_HEAD[k](p)).join('')}</g></svg>`;
}

// AI 로봇. mood: calm, think, happy, sad
function robot(mood) {
  const eye = {
    calm: '<rect x="24" y="33" width="8" height="13" rx="4"/><rect x="48" y="33" width="8" height="13" rx="4"/>',
    think: '<rect x="24" y="30" width="8" height="9" rx="4"/><rect x="48" y="30" width="8" height="9" rx="4"/>',
    happy: '<path d="M22 43q6-11 12 0M46 43q6-11 12 0" fill="none" stroke="#7df9ff" stroke-width="4.5" stroke-linecap="round"/>',
    sad: '<path d="M23 33l10 5-10 5M57 33l-10 5 10 5" fill="none" stroke="#7df9ff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>',
  }[mood];
  const mouth = {calm: 'M35 51q5 3 10 0', think: 'M36 52h8', happy: 'M33 49q7 8 14 0', sad: 'M34 54q6-6 12 0'}[mood];
  return `<svg viewBox="0 0 80 92" class="robot ${mood}">
    <path d="M40 4v10" stroke="${INK}" stroke-width="4"/><circle class="antenna" cx="40" cy="6" r="5" fill="#ffd24a" stroke="${INK}" stroke-width="2.6"/>
    <path d="M24 90Q22 68 40 68T56 90Z" fill="#8e7bff" stroke="${INK}" stroke-width="2.8"/>
    <circle cx="40" cy="79" r="4" fill="#7df9ff" stroke="${INK}" stroke-width="2"/>
    <rect x="3" y="31" width="9" height="19" rx="4" fill="#8e7bff" stroke="${INK}" stroke-width="2.6"/><rect x="68" y="31" width="9" height="19" rx="4" fill="#8e7bff" stroke="${INK}" stroke-width="2.6"/>
    <rect x="9" y="13" width="62" height="54" rx="20" fill="#f4f2ff" stroke="${INK}" stroke-width="2.8"/>
    <rect x="15" y="22" width="50" height="38" rx="14" fill="#2b2350"/><path d="M20 28q6-5 16-4" stroke="#fff" stroke-width="2.5" opacity=".5" fill="none" stroke-linecap="round"/>
    <g fill="#7df9ff">${eye}</g><path d="${mouth}" fill="none" stroke="#7df9ff" stroke-width="3" stroke-linecap="round"/></svg>`;
}

const arrow = dir => `<svg viewBox="0 0 20 20" class="arrow"><path d="${dir > 0 ? 'M10 2L18 15H2Z' : 'M10 18L2 5H18Z'}"/></svg>`;
