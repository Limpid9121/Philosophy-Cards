/**
 * Headless DOM verification for compiled index.html using shared Central Brain jsdom.
 */
const fs = require('fs');
const path = require('path');
const { JSDOM } = require('jsdom');

const htmlPath = path.resolve(__dirname, '..', 'index.html');
const html = fs.readFileSync(htmlPath, 'utf8');

const errors = [];
const dom = new JSDOM(html, {
  url: 'https://limpid9121.github.io/Philosophy-Cards/',
  runScripts: 'dangerously',
  pretendToBeVisual: true,
});

const { window } = dom;
window.addEventListener('error', e => errors.push(String(e.error || e.message)));
window.scrollTo = () => {};

function assert(cond, msg) {
  if (!cond) throw new Error(`Assertion failed: ${msg}`);
}

const cardsData = JSON.parse(window.document.getElementById('cards-data').textContent);
const philsData = JSON.parse(window.document.getElementById('philosophers-data').textContent);

console.log(`Loaded index.html: ${cardsData.length} cards, ${philsData.length} philosophers`);
assert(cardsData.length >= 200, `Expected >= 200 cards, got ${cardsData.length}`);
assert(philsData.length >= 44, `Expected >= 44 philosophers, got ${philsData.length}`);

// 1. Verify existing card-01 and card-10 (empty tradition regression)
const card01 = cardsData.find(c => c.id === 'card-01');
assert(card01 && card01.name_zh === '內在自然的宰制', 'card-01 ID binding preserved');

const card10 = cardsData.find(c => c.id === 'card-10');
assert(card10 && card10.name_zh === '本體論的三層區分', 'card-10 ID binding preserved');
assert(card10.traditions.length === 0, `card-10 traditions should be empty, got ${JSON.stringify(card10.traditions)}`);
assert(card10.date === '2026-08-23', `card-10 date should be 2026-08-23, got ${card10.date}`);

// 1b. Relations that only give a card's main title must link to that card
const mainOf = s => s.split(/[：:]/)[0].trim();
let mainTitleLinks = 0;
cardsData.forEach(card => card.relations.forEach(rel => {
  const others = cardsData.filter(c => c.id !== card.id);
  if (others.some(c => c.name_zh === rel.concept)) return;
  const hits = others.filter(c => mainOf(c.name_zh) === rel.concept);
  if (hits.length !== 1) return;
  const links = [...window.document.getElementById(card.id).querySelectorAll('[data-jump]')];
  assert(links.some(a => a.dataset.jump === hits[0].id), `${card.name_zh} → ${rel.concept} should link to ${hits[0].name_zh}`);
  mainTitleLinks++;
}));
assert(mainTitleLinks > 0, 'Expected at least one main-title link');
console.log(`Main-title links verified: ${mainTitleLinks}`);

// 2. Verify DOM initial render
const countText = window.document.getElementById('count').textContent;
assert(countText === `${cardsData.length} 項`, `Count text mismatch: ${countText}`);
const renderedCards = window.document.querySelectorAll('#list .card').length;
assert(renderedCards === cardsData.length, `Rendered card count mismatch: ${renderedCards}`);

// 3. Verify localStorage keys compatibility (cards + philosophers)
const firstCardEl = window.document.getElementById('card-01');
firstCardEl.querySelector('.card-head').click();
assert(firstCardEl.classList.contains('open'), 'Card toggle open failed');

const ta = firstCardEl.querySelector('textarea.reflection[data-id="card-01"]');
ta.value = '我的測試重述';
ta.dispatchEvent(new window.Event('input', { bubbles: true }));
assert(window.localStorage.getItem('philcard:card-01:reflection') === '我的測試重述', 'philcard reflection key mismatch');

firstCardEl.querySelector('[data-status="card-01"][data-value="已重述"]').click();
assert(window.localStorage.getItem('philcard:card-01:status') === '已重述', 'philcard status key mismatch');
assert(Boolean(window.localStorage.getItem('philcard:card-01:lastTouched')), 'philcard lastTouched key missing');

firstCardEl.querySelector('[data-archive="card-01"][data-kind="card"]').click();
const cardLog = JSON.parse(window.localStorage.getItem('philcard:card-01:reflectionLog') || '[]');
assert(cardLog.length === 1 && cardLog[0].text === '我的測試重述', 'philcard reflectionLog key mismatch');

// 4. Switch to philosophers tab & verify philosopher matching upgrades + localStorage
window.document.querySelector('.tab[data-tab="philosophers"]').click();
const renderedPhils = window.document.querySelectorAll('#list .card').length;
assert(renderedPhils === philsData.length, `Rendered phil count mismatch: ${renderedPhils}`);

const phil01 = window.document.getElementById('phil-01');
const pTa = phil01.querySelector('textarea.reflection[data-phil-id="phil-01"]');
pTa.value = '霍克海默筆記';
pTa.dispatchEvent(new window.Event('input', { bubbles: true }));
assert(window.localStorage.getItem('philosopher:phil-01:note') === '霍克海默筆記', 'philosopher note key mismatch');

// Verify Reckwitz (雷克維茲) matches cards written as 安德烈亞斯·雷克維茨（Andreas Reckwitz）
const reckwitz = philsData.find(p => p.name_zh === '雷克維茲');
if (reckwitz) {
  const rEl = window.document.getElementById(reckwitz.id);
  assert(rEl.textContent.includes('張相關卡片'), '雷克維茲 should match cards written with Andreas Reckwitz');
}

// Verify Lacan (雅克・拉岡) matches cards written as Jacques Lacan or 拉岡
const lacan = philsData.find(p => p.name_zh === '雅克・拉岡');
if (lacan) {
  const lEl = window.document.getElementById(lacan.id);
  assert(lEl.textContent.includes('張相關卡片'), '雅克・拉岡 should match Lacan cards');
}

// Verify Roland Barthes does NOT falsely include Judith Butler cards
const barthes = philsData.find(p => p.name_zh === '羅蘭巴特');
const butler = philsData.find(p => p.name_zh === '巴特勒');
if (barthes && butler) {
  const bCards = window.eval(`relatedCards("${barthes.id}")`);
  const falseButler = bCards.filter(c => c.philosopher.includes('巴特勒') && !c.philosopher.includes('羅蘭'));
  assert(falseButler.length === 0, `羅蘭巴特 falsely matched 巴特勒 cards: ${falseButler.map(c => c.name_zh).join(', ')}`);
}

// 5. Verify jump from card philosopher link to philosopher page works
window.document.querySelector('.tab[data-tab="cards"]').click();
const firstPhilLink = window.document.querySelector('#card-01 [data-jump-phil]');
assert(Boolean(firstPhilLink), 'card-01 should have philosopher jump link');
firstPhilLink.click();
assert(window.document.querySelector('.tab[data-tab="philosophers"]').classList.contains('active'), 'Jumping to philosopher did not switch tab');
assert(window.document.getElementById('backBtn').style.display !== 'none', 'Back button should appear after jump');

assert(errors.length === 0, `Runtime JS errors: ${errors.join('; ')}`);
dom.window.close();
console.log('ALL jsdom verification checks PASSED (0 runtime errors).');
