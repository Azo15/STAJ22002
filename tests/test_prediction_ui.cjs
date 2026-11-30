const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('app/static/js/main.js', 'utf8');
const start = source.indexOf('function renderPredictionResult');
const end = source.indexOf('function clearChat', start);
const rows = [];
const result = {innerHTML: ''};
const badge = {textContent: ''};
const tbody = {
  querySelector: () => null,
  querySelectorAll: () => rows,
  insertBefore: row => rows.unshift(row),
  firstChild: null,
};
let submit;
const button = {innerHTML: 'Tahmin et', disabled: false};
const form = {querySelector: () => button, addEventListener: (_, cb) => submit = cb};
const nodes = {'prediction-result-container': result, 'recent-appointments-body': tbody,
  'recent-appointments-count': badge, 'predict-form': form};
const advice = {risk_score: 33.6, risk_color: 'warning', recommendation: 'Teyit edin.',
  recommendation_source: 'AI önerisi', appointment: {id: 100, age: 20,
  patient_name: 'Test', date_created: '30.11.2026 07:20', risk_score: 33.6, previous_noshow: 2}};
const toasts = [];
const context = vm.createContext({
  document: {getElementById: id => nodes[id], createElement: () => ({style: {}, innerHTML: ''})},
  escapeHtml: text => String(text).replaceAll('<', '&lt;'),
  console, CSRF_TOKEN: 'test',
  FormData: class {forEach() {} has() {return false;}},
  fetch: async () => ({ok: true, json: async () => advice}),
  showToast: (message, type) => toasts.push({message, type}),
});
vm.runInContext(source.slice(start, end), context);
assert.equal(typeof context.addAppointmentToTable, 'function', 'table helper must be globally accessible');
const handlerStart = source.indexOf('  const predictForm =');
const handlerEnd = source.indexOf('  // Risk bar animasyonları', handlerStart);
vm.runInContext(source.slice(handlerStart, handlerEnd), context);
(async () => {
  await submit({preventDefault() {}});
  assert.match(result.innerHTML, /33.6/);
  assert.match(result.innerHTML, /Teyit edin/);
  assert.equal(rows.length, 1);
  assert.equal(badge.textContent, '1 Kayıt');
  assert.equal(toasts.at(-1).type, 'success');
  assert.equal(button.disabled, false);
  context.fetch = async () => ({ok: false, status: 500});
  await submit({preventDefault() {}});
  assert.match(toasts.at(-1).message, /Sunucu tahmini işleyemedi/);
  assert.equal(rows.length, 1);
  console.log('PASS: successful prediction renders advice, inserts history and shows success; HTTP errors handled separately.');
})().catch(error => {console.error(error); process.exitCode = 1;});
