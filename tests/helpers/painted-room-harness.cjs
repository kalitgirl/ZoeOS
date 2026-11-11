/* Deterministic DOM/lifecycle doubles, not a browser or visual test.
 * Executes the DELIVERED controller/app and real navigation, motion and gait.
 * Canvas painting is stubbed here; geometry/render tests cover it separately.
 */
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const WEB = path.resolve(__dirname, '../../zoeos_ui/web');
const plain = value => JSON.parse(JSON.stringify(value));

function createHarness(options = {}) {
  let now = 0, serial = 0;
  const frames = new Map(), timers = new Map(), mutations = new Set(), observers = new Set();
  const requests = [], utterances = [], stats = {created: 0, drawn: 0, destroyed: 0, legacy: 0, warnings: []};
  let lastDraw;
  class Hub {
    constructor() { this.listeners = new Map(); }
    addEventListener(type, callback, options = {}) {
      const list = this.listeners.get(type) || new Map();
      list.set(callback, options); this.listeners.set(type, list);
    }
    removeEventListener(type, callback) { this.listeners.get(type)?.delete(callback); }
    emit(type, extra = {}) {
      const event = {type, target: this, preventDefault() {}, ...extra};
      for (const [callback, options] of [...(this.listeners.get(type) || [])]) {
        if (options.once) this.removeEventListener(type, callback);
        callback.call(this, event);
      }
    }
    dispatchEvent(event) { this.emit(event.type, event); return true; }
  }
  class Element extends Hub {
    constructor(id) {
      super(); this.id = id; this.dataset = {}; this.hidden = false; this.textContent = '';
      this.childNodes = [{nodeValue: ''}]; this.value = ''; this.properties = {}; this.children = [];
      this.style = {setProperty: (k, v) => { this.properties[k] = v; }, removeProperty: k => { delete this.properties[k]; }};
      const names = new Set();
      const update = () => { for (const o of observers) if (o.target === this) mutations.add(o); };
      this.classList = {
        contains: name => names.has(name),
        add: (...items) => { for (const name of items) names.add(name); update(); },
        remove: (...items) => { for (const name of items) names.delete(name); update(); },
        toggle: (name, force) => {
          const want = force === undefined ? !names.has(name) : !!force;
          const changed = want !== names.has(name);
          if (want) names.add(name); else names.delete(name);
          if (changed) update();
          return want;
        },
        [Symbol.iterator]: () => names[Symbol.iterator](),
      };
    }
    getBoundingClientRect() { return this.rect || {left: 0, top: 0, width: options.width || 1000, height: options.height || 640}; }
    appendChild(node) { return this.insertBefore(node, null); }
    insertBefore(node, next) {
      if (node.parentNode) node.parentNode.children = node.parentNode.children.filter(item => item !== node);
      node.parentNode = this;
      const index = this.children.indexOf(next);
      this.children.splice(index < 0 ? this.children.length : index, 0, node);
      return node;
    }
    click() { this.emit('click'); }
    querySelector(selector) {
      for (const child of this.children) {
        const matches = selector.startsWith('#') ? child.id === selector.slice(1)
          : selector.startsWith('.') && child.classList.contains(selector.slice(1));
        if (matches) return child;
        const nested = child.querySelector(selector);
        if (nested) return nested;
      }
      return null;
    }
    closest() { return null; }
    setAttribute(key, value) { this.properties[key] = value; }
    setPointerCapture(id) { this.captured = id; }
    focus() { document.activeElement = this; this.emit('focus'); }
    blur() { document.activeElement = null; this.emit('blur'); }
  }
  const elements = new Map();
  const element = id => { if (!elements.has(id)) elements.set(id, new Element(id)); return elements.get(id); };
  const document = new Hub();
  Object.assign(document, {
    body: element('body'), hidden: !!options.hidden, activeElement: null, getElementById: element,
    querySelector: q => q.startsWith('#') ? element(q.slice(1)) : null,
    querySelectorAll: () => [],
  });
  const atlas = element('zoeTurnaroundAtlas');
  element('chatForm').rect = options.chatRect || {left: 200, top: 810, width: 720, height: 58};
  element('zoeStage').rect = options.stageRect || {left: 0, top: 0, width: options.width || 1000, height: options.height || 640};
  element('zoePresence').hidden = true;
  element('zoeStage').appendChild(element('zoeWorldCanvas'));
  element('zoeStage').appendChild(element('zoeAvatar'));
  element('zoeAvatar').appendChild(element('speechBubble'));
  if (options.secondary) element('homeView').classList.add('secondary-mode');
  atlas.complete = options.loaded !== false;
  atlas.naturalWidth = options.broken ? 0 : 1536;
  element('zoeAvatar').classList.add(...(options.classes || []));
  element('zoeCanvas').getContext = () => { stats.legacy++; return null; };
  const media = new Hub(); media.matches = !!options.reduced;
  const window = new Hub();
  const visualViewport = new Hub();
  Object.assign(visualViewport, {offsetLeft: 0, offsetTop: 0,
    width: options.viewportWidth || 1200, height: options.viewportHeight || 900}, options.visualViewport);
  Object.assign(window, {
    document, console: {warn: (...args) => stats.warnings.push(args)},
    performance: {now: () => now}, devicePixelRatio: 1,
    innerWidth: options.viewportWidth || 1200, innerHeight: options.viewportHeight || 900, visualViewport,
    matchMedia: () => media,
    requestAnimationFrame: callback => { const id = ++serial; frames.set(id, callback); return id; },
    cancelAnimationFrame: id => frames.delete(id),
    setTimeout: (callback, delay = 0) => { const id = ++serial; timers.set(id, {callback, at: now + delay}); return id; },
    clearTimeout: id => timers.delete(id),
    setInterval: () => ++serial, clearInterval() {},
    MutationObserver: class {
      constructor(callback) { this.callback = callback; }
      observe(target) { this.target = target; observers.add(this); }
      disconnect() { observers.delete(this); mutations.delete(this); }
    },
    ResizeObserver: class { observe() {} disconnect() {} },
    fetch: (url, init) => new Promise((resolve, reject) => {
      requests.push({url, init, resolve: data => resolve({ok: true, json: async () => data}), reject});
    }),
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
    speechSynthesis: {
      getVoices: () => [], speak: utterance => utterances.push(utterance),
      cancel: () => window.emit('zoevoice:cancel'),
    },
    SpeechRecognition: class {
      constructor() { window.recognition = this; }
      start() { this.onstart?.(); }
    },
  });
  window.window = window;
  const context = vm.createContext(window);
  function load(file) { return vm.runInContext(fs.readFileSync(path.join(WEB, file), 'utf8'), context, {filename: file}); }
  for (const name of ['room-navigation.js', 'room-motion.js', 'gait-pose.js', 'character-renderer.js', 'presence-layout.js']) load(name);
  window.ZoeCharacter.createRenderer = () => {
    stats.created++;
    if (options.failCreate) throw new Error('simulated renderer init failure');
    return {
      resize() { if (options.failResize) throw new Error('simulated resize failure'); },
      draw(motion, pose, settings) {
        stats.drawn++;
        if (options.failDrawAt === stats.drawn) throw new Error('simulated draw failure');
        lastDraw = plain({motion, pose, settings});
      },
      destroy() { stats.destroyed++; },
    };
  };
  load('integrated-rig.js');
  load('rig.js');
  if (options.app) load('app.js');
  if (options.rigStatus) load('rig-status.js');

  function flushMutations() {
    let budget = 50;
    while (mutations.size && budget-- > 0) {
      const batch = [...mutations]; mutations.clear();
      for (const observer of batch) if (observers.has(observer)) observer.callback();
    }
    if (mutations.size) throw new Error('Mutation observer loop');
  }
  function step(seconds = 1 / 60) {
    now += seconds * 1000;
    flushMutations();
    for (const [id, timer] of [...timers]) if (timer.at <= now) { timers.delete(id); timer.callback(); }
    const batch = [...frames]; frames.clear();
    for (const [, callback] of batch) callback(now);
    flushMutations();
  }
  return {
    window, document, media, stats, requests, utterances, element, atlas,
    rig: window.ZoeMotionRig, frames, timers, observers, step, flushMutations,
    advance: (seconds, hz = 60) => { for (let i = 0; i < seconds * hz; i++) step(1 / hz); },
    snapshot: () => plain(window.ZoeMotionRig.snapshot()),
    getDraw: () => lastDraw,
    evaluate: code => vm.runInContext(code, context),
    visibility(hidden) { document.hidden = hidden; document.emit('visibilitychange'); },
    reduced(value) { media.matches = value; media.emit('change'); flushMutations(); },
    loadAtlas() { atlas.complete = true; atlas.naturalWidth = 1536; atlas.emit('load'); flushMutations(); },
  };
}
module.exports = {createHarness, plain};
