// 캐릭터 그림 (SVG). 작은 크기에서도 표정이 보이도록 머리를 크게, 눈과 입을 굵게 그린다.
'use strict';
const INK = '#3b2a3f';
// 종류마다 피부, 머리, 옷 색과 말투가 다르다.
const PEOPLE = [
  {name: '학생', skin: '#ffe0c7', hair: '#4a3040', top: '#ffd24a', say: (f, d) => `${f}층이요! ${d} 갈래요!`},
  {name: '할머니', skin: '#ffdcc4', hair: '#d9d5e3', top: '#f28bb0', say: (f, d) => `${f}층인데~ ${d} 좀 가주게`},
  {name: '직장인', skin: '#ffd8b8', hair: '#2f3350', top: '#4d6bb3', say: (f, d) => `${f}층, ${d}요! 얼른 쉬고 싶어요!`},
  {name: '꼬마', skin: '#ffe3cf', hair: '#8a5a3c', top: '#58c98f', say: (f, d) => `${f}층! ${d} 슝~ 가주세요!`},
  {name: '배달원', skin: '#ffd5b0', hair: '#25b8a8', top: '#25b8a8', say: (f, d) => `배달이요! ${f}층에서 ${d}!`},
  {name: '이웃', skin: '#ffdfc9', hair: '#b5653a', top: '#a98bf0', say: (f, d) => `${f}층이에요, ${d} 부탁해요~`},
  {name: '할아버지', skin: '#ffd9bf', hair: '#f1eff5', top: '#8f9a6a', say: (f, d) => `허허, ${f}층에서 ${d} 가세나`},
  {name: '고양이', skin: '#ffb765', hair: '#f08c3a', top: '#ff7f7f', say: (f, d) => `${f}층이다냥! ${d} 가자냥!`},
];

function hairBack(i, h) {
  const s = `fill="${h}" stroke="${INK}" stroke-width="2.6" stroke-linejoin="round"`;
  return [
    `<path d="M6 34Q3 4 34 4T62 34V50Q58 55 52 51L16 51Q10 55 6 50Z" ${s}/>`,
    `<circle cx="34" cy="6" r="8" ${s}/><path d="M7 36Q4 8 34 8T61 36Q58 44 54 44H14Q9 43 7 36Z" ${s}/>`,
    '', '', '',
    `<path d="M52 18Q72 16 67 48Q64 58 57 50Q60 36 50 28Z" ${s}/>`,
    '',
    `<path d="M9 24L8 3Q18 4 26 12ZM59 24L60 3Q50 4 42 12Z" ${s}/><path d="M13 16L12 8Q17 9 21 13ZM55 16L56 8Q51 9 47 13Z" fill="#ffd9c9"/>`,
  ][i];
}

function hairFront(i, h) {
  const s = `fill="${h}" stroke="${INK}" stroke-width="2.6" stroke-linejoin="round"`;
  return [
    `<path d="M8 32Q8 7 34 7T60 32Q56 21 46 19Q44 24 38 19Q32 25 26 19Q14 20 8 32Z" ${s}/><path d="M50 10l7-4 1 8z" fill="#ff6b81" stroke="${INK}" stroke-width="2"/>`,
    `<path d="M8 31Q9 9 34 9T60 31Q52 17 34 18Q16 17 8 31Z" ${s}/>`,
    `<path d="M8 31Q6 7 34 6Q62 7 60 31Q57 20 48 17Q30 22 20 15Q11 20 8 31Z" ${s}/>`,
    `<path d="M9 26Q11 4 34 4T59 26Z" fill="#ff5f5f" stroke="${INK}" stroke-width="2.6"/><path d="M30 26Q52 18 67 27Q64 32 50 29Q40 27 30 26Z" fill="#e24848" stroke="${INK}" stroke-width="2.6"/><circle cx="34" cy="4" r="3" fill="#fff" stroke="${INK}" stroke-width="2"/>`,
    `<path d="M6 30Q6 3 34 3T62 30Q50 22 34 22T6 30Z" ${s}/><path d="M27 4h14v18H27z" fill="#fff" opacity=".85"/><path d="M6 30Q6 3 34 3T62 30" fill="none" stroke="${INK}" stroke-width="2.6"/>`,
    `<path d="M8 33Q7 7 34 7T60 32Q57 20 44 15Q30 26 14 22Q9 26 8 33Z" ${s}/>`,
    `<path d="M8 36Q3 30 8 22Q12 24 12 34ZM60 36Q65 30 60 22Q56 24 56 34Z" ${s}/>`,
    `<path d="M34 11v8M27 12l1 6M41 12l-1 6" stroke="#d9702a" stroke-width="3" stroke-linecap="round"/>`,
  ][i];
}

function extras(i) {
  return [
    '',
    `<g fill="none" stroke="#7b5a86" stroke-width="2.2"><circle cx="23" cy="34" r="8.5"/><circle cx="45" cy="34" r="8.5"/><path d="M31.5 33h5"/></g>`,
    '', '', '', '',
    `<path d="M24 45Q29 40 34 44Q39 40 44 45Q39 49 34 46Q29 49 24 45Z" fill="#f1eff5" stroke="${INK}" stroke-width="1.8"/>`,
    `<path d="M2 38l10 1M2 45l10-2M66 38l-10 1M66 45l-10-2" stroke="${INK}" stroke-width="1.8" stroke-linecap="round"/>`,
  ][i];
}

// 표정: 0 만족, 1 지루함, 2 화남
function face(m, i) {
  const b = i === 6 ? 4 : 0;      // 콧수염이 있으면 입을 아래로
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

// 사람 한 명. viewBox 70 x 84 (머리가 전체의 3/4)
function person(pid, m) {
  const i = pid % PEOPLE.length, p = PEOPLE[i];
  const skin = m === 2 ? (i === 7 ? '#ff8a5c' : '#ff9d8c') : p.skin;
  const tie = i === 2 ? `<path d="M34 62l-3 4 3 12 3-12z" fill="#ff5a5f" stroke="${INK}" stroke-width="1.5"/>` : '';
  return `<svg viewBox="0 0 70 84" class="person m${m}">
    <g class="bodyg"><path d="M19 82Q17 60 34 59T49 82Z" fill="${p.top}" stroke="${INK}" stroke-width="2.6" stroke-linejoin="round"/>
    <path d="M21 66q-8 2-9 9M47 66q8 2 9 9" fill="none" stroke="${INK}" stroke-width="7" stroke-linecap="round"/>
    <path d="M21 66q-8 2-9 9M47 66q8 2 9 9" fill="none" stroke="${p.top}" stroke-width="3" stroke-linecap="round"/>${tie}</g>
    <g class="headg">${hairBack(i, p.hair)}
    <ellipse cx="34" cy="35" rx="26.5" ry="25" fill="${skin}" stroke="${INK}" stroke-width="2.6"/>
    ${face(m, i)}${hairFront(i, p.hair)}${extras(i)}</g></svg>`;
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
