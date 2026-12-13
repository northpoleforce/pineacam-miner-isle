/* ==================== PINEACAM SHOW COMPANION & MOBILE-FIRST AUDIO ENGINE ====================
 * Zero-dependency, ES6-compatible (no optional chaining / nullish coalescing for old WeChat/Safari).
 * Dual-mode architecture:
 *   1) Hardware Connected (PineaCAM via localhost:8787 / LAN / WSS ?room=xxx):
 *      - Game events drive PineaCAM 1W speaker (48kHz WAV), 2.4" screen, B25 LED, VNPU emotion & onboard ASR.
 *   2) Standalone Web / Judge Mobile (no hardware attached):
 *      - Gesture-unlocked AudioContext plays pure meme MP3s (3KB Kaimen / 7KB Nailong / 30KB Mie-Jianguo).
 *      - Behavioral frustration detector auto-triggers Mie-Jianguo encouragement (60s cooldown).
 *      - Mobile Bottom Sheet Nailong QA calls same-origin /miner-isle/api/qa (MiniCPM5 + VoxCPM2) with offline KB fallback.
 */
(function (global) {
  'use strict';

  var STORAGE_KEY = 'miner_isle_pineacam_v1';
  var SFX_BASE = 'assets/sfx/';
  var MIE_CLIPS = [
    { file: 'mie_01_general.mp3', text: '别皱眉了，我是灭建国！当年我儿子打响指都试了好几回，你错一次算啥？换个思路再来，叔看好你！' },
    { file: 'mie_02_stage1.mp3', text: '别急眼，听叔一句劝！限时交付不是越慢越准就行，盯着截单时间选矿机，稳住你能行！' },
    { file: 'mie_03_stage2.mp3', text: '坏了，看你脸色不太对！识破背题很简单，换个样例外的数字一测，谁在装懂立马现原形，再来一把！' },
    { file: 'mie_04_stage3.mp3', text: '稳住稳住，我是灭建国！Yuma裁剪看着唬人，其实就是过半权益才算数，深吸一口气肯定过！' },
    { file: 'mie_05_stage4.mp3', text: '哎呀别叹气！四本账谁刚来不迷糊？Alpha不是TAO，客户款不是矿工净利，理顺了你马上就能通！' },
    { file: 'mie_06_stage5.mp3', text: '别灰心！节点运维排错切忌盲换显卡，先看保护期和日志再动手，灭建国相信你的判断！' },
    { file: 'mie_07_stage6.mp3', text: '宇宙这么大，陌生子网踩个坑太正常了！看清题目是高分还是低误差，离点亮全岛就差临门一脚！' },
    { file: 'mie_08_call_nailong.mp3', text: '眉头都锁成疙瘩啦！歇两秒喝口水，实在卡壳喊一声奶龙奶龙，让那小黄龙给你讲明白！' }
  ];

  var QUICK_PROMPTS = {
    0: ['为什么这关深思芯超时了？', '500ms和800ms怎么选最优矿机？', '通俗讲讲子网截单线'],
    1: ['怎么一眼识破背题矿工？', '为什么2*x和x+x都算对？', '留出测试样本是干嘛的？'],
    2: ['为什么C占35%薄荷反而掉分？', 'Yuma裁剪通俗讲一下', 'C占55%时为什么又能反超？'],
    3: ['Alpha和TAO到底啥区别？', '为什么不能用份额直接乘客户账单？', '四本账是哪四本？'],
    4: ['保护期10800和10801块差在哪？', '全过却0%是不是要换显卡？', '满员256席按什么顺序淘汰？'],
    5: ['误差越低越好怎么选矿机？', '陌生子网通用决策口诀是啥？', '先看红线还是先看分数？'],
    default: ['Bittensor矿工和验证者干嘛的？', '先从哪一关玩最有意思？', '奶龙你能帮我做什么？']
  };

  var OFFLINE_ANSWERS = {
    0: '嘿嘿，子网都有硬截单线，超时直接0分！500ms时均衡芯420ms稳赢，放宽到800ms深思芯才反超，收紧到300ms就选闪电芯，看准红线再挑芯哦！',
    1: '背题矿工只会死记公开样例2、4、6！验证者只要输入一个没见过的整数比如7，薄荷立马露馅归零，而2*x和x+x数学等价，都算真本事！',
    2: '简化Yuma就像少数服从多数！必须超过一半权益才撑得住高分，C只占35%不够一半，薄荷虚高分就被裁剪压低，小橘反超；C占55%过半就能撑住啦！',
    3: '记住四账分离呀！子网发的是各自的Alpha不是TAO，不同子网Alpha不等值；客户付给平台的钱也不等于矿工净利，还得算算力和返工成本呢！',
    4: '满员淘汰先划掉驻港区块小于保护期的保护节点，再淘汰剩下的最低分！至于30/30全过仍0%，那是权重或Tempo周期滞后，千万别急着盲换显卡！',
    5: '陌生子网两步走：第一步先淘汰超时和超预算的红线选手；第二步看清箭头方向，高分题选最大，像Synth这种误差题要选误差最小的哦！',
    default: '来啦！在矿工岛里，矿工按规则交作品，验证者用新样本抽检打分，Yuma共识汇总防少数作弊。点上面群岛一步步动手试，比背术语快十倍！'
  };

  function safeParse(raw, fallback) {
    try { return JSON.parse(raw); } catch (e) { return fallback; }
  }

  function loadCfg() {
    var base = {
      sfxEnabled: true,
      wsUrl: '',
      apiBase: '',
      room: ''
    };
    try {
      var saved = safeParse(localStorage.getItem(STORAGE_KEY) || '{}', {});
      if (typeof saved.sfxEnabled === 'boolean') base.sfxEnabled = saved.sfxEnabled;
      if (typeof saved.wsUrl === 'string') base.wsUrl = saved.wsUrl;
      if (typeof saved.apiBase === 'string') base.apiBase = saved.apiBase;
      if (typeof saved.room === 'string') base.room = saved.room;
    } catch (e) {}
    // Parse URL overrides (?room=pinea01 & ?pinea=ws://...)
    try {
      var sp = new URLSearchParams(location.search || '');
      if (sp.get('room')) base.room = sp.get('room').trim();
      if (sp.get('pinea')) base.wsUrl = sp.get('pinea').trim();
      if (sp.get('api')) base.apiBase = sp.get('api').trim();
    } catch (e) {}
    return base;
  }

  function saveCfg(cfg) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({
        sfxEnabled: cfg.sfxEnabled,
        wsUrl: cfg.wsUrl,
        apiBase: cfg.apiBase,
        room: cfg.room
      }));
    } catch (e) {}
  }

  /* ==================== iOS / WECHAT GESTURE-UNLOCKED AUDIO ENGINE ==================== */
  var SoundEngine = {
    ctx: null,
    unlocked: false,
    cache: {},
    curSource: null,
    curHtmlAudio: null,
    lastSfxTs: 0,

    ensureCtx: function () {
      var AC = global.AudioContext || global.webkitAudioContext;
      if (!AC) return null;
      if (!this.ctx) this.ctx = new AC();
      return this.ctx;
    },

    unlock: function () {
      var ctx = this.ensureCtx();
      if (!ctx) return;
      try {
        if (ctx.state === 'suspended') ctx.resume();
        if (!this.unlocked) {
          var buf = ctx.createBuffer(1, 1, 22050);
          var src = ctx.createBufferSource();
          src.buffer = buf;
          src.connect(ctx.destination);
          if (src.start) src.start(0);
          this.unlocked = true;
        }
      } catch (e) {}
    },

    stopCurrent: function () {
      if (this.curSource) {
        try { this.curSource.stop(0); } catch (e) {}
        this.curSource = null;
      }
      if (this.curHtmlAudio) {
        try { this.curHtmlAudio.pause(); this.curHtmlAudio.currentTime = 0; } catch (e) {}
        this.curHtmlAudio = null;
      }
      if (global.speechSynthesis && global.speechSynthesis.cancel) {
        try { global.speechSynthesis.cancel(); } catch (e) {}
      }
    },

    playViaAudioEl: function (url, onDone) {
      var self = this;
      try {
        this.stopCurrent();
        var a = new global.Audio(url);
        this.curHtmlAudio = a;
        a.onended = function () {
          if (self.curHtmlAudio === a) self.curHtmlAudio = null;
          if (onDone) onDone(true);
        };
        a.onerror = function () {
          if (self.curHtmlAudio === a) self.curHtmlAudio = null;
          if (onDone) onDone(false);
        };
        var p = a.play();
        if (p && typeof p.catch === 'function') {
          p.catch(function () { if (onDone) onDone(false); });
        }
      } catch (e) {
        if (onDone) onDone(false);
      }
    },

    decodeAndPlayArrayBuffer: function (ab, onDone) {
      var self = this;
      var ctx = this.ensureCtx();
      if (!ctx) {
        if (onDone) onDone(false);
        return;
      }
      try { if (ctx.state === 'suspended') ctx.resume(); } catch (e) {}
      var copy = ab.slice ? ab.slice(0) : ab;
      var settled = false;
      var playBuf = function (decoded) {
        if (settled) return;
        settled = true;
        self.stopCurrent();
        try {
          var src = ctx.createBufferSource();
          src.buffer = decoded;
          src.connect(ctx.destination);
          src.onended = function () {
            if (self.curSource === src) self.curSource = null;
            if (onDone) onDone(true);
          };
          self.curSource = src;
          src.start(0);
        } catch (e) {
          if (onDone) onDone(false);
        }
      };
      var failBuf = function () {
        if (settled) return;
        settled = true;
        if (onDone) onDone(false);
      };
      try {
        var p = ctx.decodeAudioData(copy, playBuf, failBuf);
        if (p && typeof p.then === 'function') {
          p.then(playBuf, failBuf);
        }
      } catch (e) {
        failBuf();
      }
    },

    playUrl: function (url, debounceMs, onDone) {
      var self = this;
      var now = Date.now();
      if (debounceMs && (now - this.lastSfxTs) < debounceMs) return;
      this.lastSfxTs = now;
      this.unlock();

      if (this.cache[url]) {
        this.decodeAndPlayArrayBuffer(this.cache[url], onDone);
        return;
      }
      if (typeof global.fetch !== 'function') {
        this.playViaAudioEl(url, onDone);
        return;
      }
      global.fetch(url).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.arrayBuffer();
      }).then(function (ab) {
        self.cache[url] = ab;
        self.decodeAndPlayArrayBuffer(ab, onDone);
      }).catch(function () {
        // file:// CORS fallback -> native HTML5 Audio element works on local index.html
        self.playViaAudioEl(url, onDone);
      });
    },

    playBase64Audio: function (b64, onDone) {
      if (!b64) { if (onDone) onDone(false); return; }
      try {
        var bin = atob(b64);
        var len = bin.length;
        var bytes = new Uint8Array(len);
        for (var i = 0; i < len; i++) bytes[i] = bin.charCodeAt(i);
        this.decodeAndPlayArrayBuffer(bytes.buffer, onDone);
      } catch (e) {
        if (onDone) onDone(false);
      }
    },

    speakFallback: function (text) {
      if (!global.speechSynthesis || typeof global.SpeechSynthesisUtterance !== 'function') return;
      try {
        global.speechSynthesis.cancel();
        var u = new global.SpeechSynthesisUtterance(text);
        u.lang = 'zh-CN';
        u.rate = 1.12;
        u.pitch = 1.25;
        global.speechSynthesis.speak(u);
      } catch (e) {}
    }
  };

  /* ==================== MAIN PINEACAM COMPANION CONTROLLER ==================== */
  var Companion = {
    cfg: loadCfg(),
    ws: null,
    hwConnected: false,
    hwStatus: null,
    reconnectTimer: null,
    context: { view: 'home', stage: 0, stageErrors: 0, streakErrors: 0, lastOutcome: '' },
    lastEncourageTs: 0,
    encourageIdx: 0,
    stageEnteredAt: Date.now(),
    sheetOpen: false,
    qaLoading: false,
    lastAnswerAudioB64: '',
    lastAnswerText: '',
    bannerTimer: null,
    idleTimer: null,
    listeningRec: null,

    init: function () {
      var self = this;
      // Unlock mobile audio on very first user gesture anywhere on page
      var unlockOnce = function () {
        SoundEngine.unlock();
        document.removeEventListener('pointerdown', unlockOnce, true);
        document.removeEventListener('touchstart', unlockOnce, true);
        document.removeEventListener('click', unlockOnce, true);
      };
      document.addEventListener('pointerdown', unlockOnce, true);
      document.addEventListener('touchstart', unlockOnce, true);
      document.addEventListener('click', unlockOnce, true);

      this.mountUI();
      this.connectHardware(true);
      // Behavioral idle monitor for standalone mobile/web Mie-Jianguo encouragement
      this.idleTimer = setInterval(function () {
        self.checkStandaloneIdleFrustration();
      }, 10000);
    },

    resolveWsUrl: function () {
      if (this.cfg.wsUrl) return this.cfg.wsUrl;
      if (this.cfg.room) {
        var proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
        var base = location.pathname.indexOf('/miner-isle') === 0 ? '/miner-isle' : '';
        return proto + '//' + location.host + base + '/ws/' + encodeURIComponent(this.cfg.room) + '?role=client';
      }
      // Auto probe localhost:8787 only when served via localhost (avoid console WS spam on offline file://)
      if (location.hostname === '127.0.0.1' || location.hostname === 'localhost') {
        return 'ws://127.0.0.1:8787/ws';
      }
      // On HTTPS deployed site without ?room=, do NOT spam failed localhost connections unless configured
      return '';
    },

    resolveQaApiUrl: function () {
      if (this.cfg.apiBase) return this.cfg.apiBase.replace(/\/+$/, '') + '/api/qa';
      if (location.protocol === 'http:' || location.protocol === 'https:') {
        var prefix = location.pathname.indexOf('/miner-isle') === 0 ? '/miner-isle' : '';
        return prefix + '/api/qa';
      }
      return 'http://127.0.0.1:8787/api/qa';
    },

    connectHardware: function (silent) {
      var self = this;
      if (this.reconnectTimer) { clearTimeout(this.reconnectTimer); this.reconnectTimer = null; }
      if (this.ws) {
        try { this.ws.close(); } catch (e) {}
        this.ws = null;
      }
      var url = this.resolveWsUrl();
      if (!url || typeof global.WebSocket !== 'function') {
        this.hwConnected = false;
        this.syncBadges();
        return;
      }
      try {
        var ws = new global.WebSocket(url);
        this.ws = ws;
        var opened = false;
        var guard = setTimeout(function () {
          if (!opened) {
            try { ws.close(); } catch (e) {}
          }
        }, 2500);

        ws.onopen = function () {
          opened = true;
          clearTimeout(guard);
          self.hwConnected = true;
          self.syncBadges();
          self.sendWs({ type: 'game.event', event: 'context.sync', payload: self.context });
          if (!silent) self.showBanner('🟢 已连接松果CAM 硬件！声光/情绪/板端ASR已接管', 'hw');
        };
        ws.onmessage = function (ev) {
          var msg = safeParse(ev.data, null);
          if (!msg) return;
          if (msg.type === 'hardware.status' || msg.type === 'pong') {
            self.hwStatus = msg.payload || null;
            self.syncBadges();
          } else if (msg.type === 'encourage.fired' && msg.payload) {
            self.showBanner('🧔 灭建国：' + (msg.payload.text || '别皱眉，稳住你能行！'), 'encourage', 6500);
          } else if (msg.type === 'qa.state' && msg.payload) {
            if (msg.payload.state === 'waking') self.showBanner('🐉 奶龙应答中，等提示音说完再开口哦~', 'qa', 3500);
            else if (msg.payload.state === 'listening') self.showBanner('🎤 松果CAM 麦克风已开启，请直接开口提问！', 'qa', 6000);
            else if (msg.payload.state === 'thinking') self.showBanner('🐉 奶龙思考中：' + (msg.payload.question || ''), 'qa', 5000);
            else if (msg.payload.state === 'idle') self.qaLoading = false;
          } else if (msg.type === 'qa.answer' && msg.payload) {
            self.qaLoading = false;
            self.renderAnswer(msg.payload.question || '', msg.payload.answer || '', '', true);
          }
        };
        ws.onclose = function () {
          clearTimeout(guard);
          var was = self.hwConnected;
          self.hwConnected = false;
          self.syncBadges();
          if (was || self.cfg.room || self.cfg.wsUrl) {
            self.reconnectTimer = setTimeout(function () { self.connectHardware(true); }, 6000);
          }
        };
        ws.onerror = function () {
          clearTimeout(guard);
        };
      } catch (e) {
        this.hwConnected = false;
        this.syncBadges();
      }
    },

    sendWs: function (obj) {
      if (this.ws && this.ws.readyState === 1) {
        try {
          this.ws.send(JSON.stringify(obj));
          return true;
        } catch (e) {}
      }
      return false;
    },

    /* ==================== GAME EVENT HOOK ==================== */
    onEvent: function (event, payload) {
      payload = payload || {};
      var prevStage = this.context.stage;
      var keys = Object.keys(payload);
      for (var i = 0; i < keys.length; i++) {
        var k = keys[i];
        if (payload[k] !== undefined && payload[k] !== null) this.context[k] = payload[k];
      }
      if (event === 'context.sync' && payload.stage !== undefined && payload.stage !== prevStage) {
        this.stageEnteredAt = Date.now();
        this.context.streakErrors = 0;
        payload.stageChanged = true;
      }

      if (event === 'game.praise' || event === 'game.praise_epic') {
        this.context.streakErrors = 0;
        if (this.hwConnected) {
          this.sendWs({ type: 'game.event', event: event, ts: Date.now(), payload: this.context });
          this.showBanner('🐾 松果CAM 播报：真棒！！', 'praise', 2400);
        } else if (this.cfg.sfxEnabled) {
          SoundEngine.playUrl(SFX_BASE + 'praise_kaimen.mp3', 350);
          this.showBanner('🐾 真棒！！', 'praise', 2200);
        }
        return;
      }

      if (event === 'game.laugh') {
        this.context.streakErrors = (this.context.streakErrors || 0) + 1;
        if (this.hwConnected) {
          this.sendWs({ type: 'game.event', event: 'game.laugh', ts: Date.now(), payload: this.context });
          this.showBanner('🐉 奶龙雷霆大笑中...', 'laugh', 2400);
        } else if (this.cfg.sfxEnabled) {
          SoundEngine.playUrl(SFX_BASE + 'laugh_nailong.mp3', 350);
          if (navigator.vibrate) { try { navigator.vibrate([60, 40, 60]); } catch (e) {} }
          this.showBanner('🐉 齁齁齁哈哈哈！再换个思路~', 'laugh', 2400);
          // Standalone behavioral frustration trigger: after >=2 consecutive mistakes, fire Mie-Jianguo encouragement
          var self = this;
          if (this.context.streakErrors >= 2) {
            setTimeout(function () { self.triggerStandaloneEncourage('streak'); }, 2600);
          }
        }
        return;
      }

      if (event === 'context.sync') {
        if (this.hwConnected) {
          this.sendWs({ type: 'game.event', event: 'context.sync', ts: Date.now(), payload: this.context });
        }
        if (this.sheetOpen) this.refreshQuickChips();
      }
    },

    checkStandaloneIdleFrustration: function () {
      if (this.hwConnected || !this.cfg.sfxEnabled || this.sheetOpen) return;
      if (this.context.view !== 'stage') return;
      var idleSec = (Date.now() - this.stageEnteredAt) / 1000;
      if (idleSec >= 50 && (this.context.stageErrors || 0) >= 1) {
        this.triggerStandaloneEncourage('idle');
      }
    },

    triggerStandaloneEncourage: function (reason) {
      var now = Date.now();
      if ((now - this.lastEncourageTs) < 55000) return;
      this.lastEncourageTs = now;
      var idx = 0;
      if (typeof this.context.stage === 'number' && this.context.stage >= 0 && this.context.stage <= 5 && (this.encourageIdx % 2 === 0)) {
        idx = this.context.stage + 1;
      } else {
        idx = this.encourageIdx % 2 === 1 ? 7 : 0;
      }
      this.encourageIdx++;
      var clip = MIE_CLIPS[idx] || MIE_CLIPS[0];
      SoundEngine.playUrl(SFX_BASE + clip.file, 0);
      this.showBanner('🧔 灭建国：' + clip.text, 'encourage', 7200);
    },

    setSfxEnabled: function (enabled) {
      this.cfg.sfxEnabled = !!enabled;
      saveCfg(this.cfg);
      if (enabled) SoundEngine.unlock();
      else SoundEngine.stopCurrent();
      this.syncBadges();
    },

    /* ==================== NAILONG QA (DUAL-PATH: BOARD ASR / CLOUD API) ==================== */
    askNailong: function (question) {
      var self = this;
      question = (question || '').trim();
      if (!question || this.qaLoading) return;
      SoundEngine.unlock();
      this.qaLoading = true;
      this.renderAnswer(question, '奶龙正在飞速翻矿工岛笔记，稍等 1 秒...', '', false);

      // Path 1: Connected to PineaCAM hardware -> let board answer & speak aloud!
      if (this.hwConnected) {
        this.sendWs({ type: 'qa.ask', question: question, context: this.context });
        setTimeout(function () { self.qaLoading = false; }, 12000);
        return;
      }

      // Path 2: No hardware (Judge Mobile / Web) -> call Cloud QA + VoxCPM2 API, fallback to offline KB
      var apiUrl = this.resolveQaApiUrl();
      var reqBody = JSON.stringify({
        question: question,
        context: this.context,
        needAudio: this.cfg.sfxEnabled
      });

      if (typeof global.fetch !== 'function') {
        this.finishOfflineQa(question);
        return;
      }

      global.fetch(apiUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: reqBody
      }).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      }).then(function (data) {
        self.qaLoading = false;
        if (!data || !data.answer) throw new Error('empty');
        self.renderAnswer(question, data.answer, data.audioB64 || '', false);
        if (self.cfg.sfxEnabled) {
          if (data.audioB64) {
            SoundEngine.playBase64Audio(data.audioB64);
          } else {
            SoundEngine.speakFallback(data.answer);
          }
        }
      }).catch(function () {
        self.finishOfflineQa(question);
      });
    },

    finishOfflineQa: function (question) {
      this.qaLoading = false;
      var st = this.context.stage;
      var ans = (typeof st === 'number' && OFFLINE_ANSWERS[st]) ? OFFLINE_ANSWERS[st] : OFFLINE_ANSWERS.default;
      if (question.indexOf('Yuma') >= 0 || question.indexOf('裁剪') >= 0 || question.indexOf('35%') >= 0) ans = OFFLINE_ANSWERS[2];
      else if (question.indexOf('Alpha') >= 0 || question.indexOf('TAO') >= 0 || question.indexOf('账') >= 0) ans = OFFLINE_ANSWERS[3];
      else if (question.indexOf('背题') >= 0 || question.indexOf('样例') >= 0) ans = OFFLINE_ANSWERS[1];
      else if (question.indexOf('保护期') >= 0 || question.indexOf('显卡') >= 0 || question.indexOf('零分') >= 0) ans = OFFLINE_ANSWERS[4];
      else if (question.indexOf('误差') >= 0 || question.indexOf('陌生') >= 0) ans = OFFLINE_ANSWERS[5];
      else if (question.indexOf('超时') >= 0 || question.indexOf('截单') >= 0 || question.indexOf('500') >= 0) ans = OFFLINE_ANSWERS[0];

      this.renderAnswer(question, ans + '（离线奶龙速答）', '', false);
      if (this.cfg.sfxEnabled) {
        SoundEngine.playUrl(SFX_BASE + 'nailong_wakeup.mp3', 0, function () {
          SoundEngine.speakFallback(ans);
        });
      }
    },

    startBrowserVoiceInput: function () {
      var self = this;
      SoundEngine.unlock();
      // If hardware connected, trigger PineaCAM onboard ASR directly!
      if (this.hwConnected) {
        this.sendWs({ type: 'game.event', event: 'qa.trigger', payload: this.context });
        this.showBanner('🎤 已唤醒松果CAM 板端麦克风，请直接开口提问！', 'qa', 4500);
        return;
      }
      var SR = global.SpeechRecognition || global.webkitSpeechRecognition;
      if (!SR) {
        this.showBanner('当前手机浏览器不支持直录，直接点上方快捷问题胶囊或打字吧~', 'qa', 3600);
        return;
      }
      try {
        if (this.listeningRec) { try { this.listeningRec.stop(); } catch (e) {} }
        var rec = new SR();
        rec.lang = 'zh-CN';
        rec.interimResults = false;
        rec.maxAlternatives = 1;
        this.listeningRec = rec;
        var btn = document.getElementById('pc-mic-btn');
        if (btn) btn.className = 'pc-mic listening';
        rec.onresult = function (e) {
          var txt = e.results && e.results[0] && e.results[0][0] ? e.results[0][0].transcript : '';
          if (btn) btn.className = 'pc-mic';
          if (txt) {
            var inp = document.getElementById('pc-qa-input');
            if (inp) inp.value = txt;
            self.askNailong(txt);
          }
        };
        rec.onerror = function () {
          if (btn) btn.className = 'pc-mic';
          self.showBanner('语音未授权或未听清，可点上方快捷问题胶囊一键听奶龙回答~', 'qa', 3200);
        };
        rec.onend = function () {
          if (btn) btn.className = 'pc-mic';
        };
        rec.start();
      } catch (e) {
        this.showBanner('请点上方快捷问题胶囊或输入文字问奶龙~', 'qa', 3000);
      }
    },

    /* ==================== MOBILE-FIRST UI MOUNTING ==================== */
    mountUI: function () {
      var self = this;
      // 1. Add compact PineaCAM status button into top .tools bar
      var tools = document.querySelector('.tools');
      if (tools && !document.getElementById('pc-hw-btn')) {
        var hwBtn = document.createElement('button');
        hwBtn.id = 'pc-hw-btn';
        hwBtn.type = 'button';
        hwBtn.className = 'plain square pc-hw-btn';
        hwBtn.setAttribute('aria-label', '松果CAM 节目效果设置');
        hwBtn.setAttribute('title', '松果CAM 节目效果 / 硬件联动');
        hwBtn.innerHTML = '<span class="pc-dot"></span><span class="pc-cam-ic">📷</span>';
        hwBtn.onclick = function () { SoundEngine.unlock(); self.openConfigModal(); };
        tools.appendChild(hwBtn);
      }

      // 2. Floating Banner for Mie-Jianguo / Kaimen / Nailong subtitles
      var banner = document.createElement('div');
      banner.id = 'pc-banner';
      banner.className = 'pc-banner';
      banner.setAttribute('role', 'status');
      banner.setAttribute('aria-live', 'polite');
      document.body.appendChild(banner);

      // 3. Floating Nailong FAB (safe-area aware for iPhone/Android mobile)
      var fab = document.createElement('button');
      fab.id = 'pc-fab';
      fab.type = 'button';
      fab.className = 'pc-fab';
      fab.setAttribute('aria-label', '召唤奶龙AI助教答疑');
      fab.innerHTML = '<span class="pc-fab-ico">🐉</span><span class="pc-fab-lbl">问奶龙</span>';
      fab.onclick = function () {
        SoundEngine.unlock();
        self.toggleSheet(true);
      };
      document.body.appendChild(fab);

      // 4. Mobile Bottom Sheet Backdrop + Drawer
      var mask = document.createElement('div');
      mask.id = 'pc-sheet-mask';
      mask.className = 'pc-sheet-mask';
      mask.hidden = true;
      mask.onclick = function () { self.toggleSheet(false); };
      document.body.appendChild(mask);

      var sheet = document.createElement('section');
      sheet.id = 'pc-sheet';
      sheet.className = 'pc-sheet';
      sheet.hidden = true;
      sheet.setAttribute('aria-label', '奶龙AI小助教');
      sheet.innerHTML =
        '<div class="pc-sheet-handle"></div>' +
        '<div class="pc-sheet-head">' +
          '<div class="pc-sheet-title"><span>🐉</span><strong>奶龙 AI 助教</strong><span id="pc-sheet-mode" class="pc-mode-pill">网页语音合成</span></div>' +
          '<button type="button" class="plain square" id="pc-sheet-close" aria-label="关闭">✕</button>' +
        '</div>' +
        '<div id="pc-quick-chips" class="pc-quick-chips"></div>' +
        '<div id="pc-qa-box" class="pc-qa-box">' +
          '<div class="pc-qa-empty">点上面任意问题，或喊松果CAM「奶龙奶龙」直接提问！</div>' +
        '</div>' +
        '<form id="pc-qa-form" class="pc-qa-form">' +
          '<button type="button" id="pc-mic-btn" class="pc-mic" title="语音提问" aria-label="语音提问">🎤</button>' +
          '<input id="pc-qa-input" type="text" placeholder="输入问题问奶龙..." autocomplete="off" maxlength="160">' +
          '<button type="submit" class="pc-send">发送</button>' +
        '</form>';
      document.body.appendChild(sheet);

      document.getElementById('pc-sheet-close').onclick = function () { self.toggleSheet(false); };
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && self.sheetOpen) self.toggleSheet(false);
      });
      document.getElementById('pc-mic-btn').onclick = function () { self.startBrowserVoiceInput(); };
      document.getElementById('pc-qa-form').onsubmit = function (e) {
        e.preventDefault();
        var inp = document.getElementById('pc-qa-input');
        var q = inp ? inp.value.trim() : '';
        if (q) {
          inp.value = '';
          self.askNailong(q);
        }
      };

      this.syncBadges();
      this.refreshQuickChips();
    },

    toggleSheet: function (open) {
      this.sheetOpen = !!open;
      var mask = document.getElementById('pc-sheet-mask');
      var sheet = document.getElementById('pc-sheet');
      if (mask) mask.hidden = !this.sheetOpen;
      if (sheet) {
        sheet.hidden = !this.sheetOpen;
        if (this.sheetOpen) {
          this.refreshQuickChips();
          this.syncBadges();
        }
      }
    },

    refreshQuickChips: function () {
      var self = this;
      var wrap = document.getElementById('pc-quick-chips');
      if (!wrap) return;
      var st = this.context.view === 'stage' ? this.context.stage : 'default';
      var list = QUICK_PROMPTS[st] || QUICK_PROMPTS.default;
      wrap.innerHTML = '';
      for (var i = 0; i < list.length; i++) {
        (function (txt) {
          var b = document.createElement('button');
          b.type = 'button';
          b.className = 'pc-chip';
          b.textContent = txt;
          b.onclick = function () { self.askNailong(txt); };
          wrap.appendChild(b);
        })(list[i]);
      }
    },

    renderAnswer: function (q, a, audioB64, fromBoard) {
      var self = this;
      this.lastAnswerText = a;
      this.lastAnswerAudioB64 = audioB64 || '';
      var box = document.getElementById('pc-qa-box');
      if (!box) return;
      var srcTag = fromBoard ? '📷 松果CAM 播报' : (audioB64 ? '🔊 奶龙萌音已合成' : '🐉 奶龙答疑');
      box.innerHTML =
        '<div class="pc-q-line"><strong>你：</strong><span></span></div>' +
        '<div class="pc-a-line"><div class="pc-a-meta">' + srcTag + '</div><p></p>' +
        (audioB64 ? '<button type="button" class="pc-replay" id="pc-replay-btn">🔊 重听一遍</button>' : '') +
        '</div>';
      box.querySelector('.pc-q-line span').textContent = q;
      box.querySelector('.pc-a-line p').textContent = a;
      var rb = document.getElementById('pc-replay-btn');
      if (rb) {
        rb.onclick = function () { SoundEngine.playBase64Audio(self.lastAnswerAudioB64); };
      }
    },

    showBanner: function (text, kind, ms) {
      var el = document.getElementById('pc-banner');
      if (!el) return;
      el.textContent = text;
      el.className = 'pc-banner show ' + (kind || '');
      if (this.bannerTimer) clearTimeout(this.bannerTimer);
      this.bannerTimer = setTimeout(function () {
        el.className = 'pc-banner';
      }, ms || 3000);
    },

    syncBadges: function () {
      var btn = document.getElementById('pc-hw-btn');
      if (btn) {
        btn.className = 'plain square pc-hw-btn ' + (this.hwConnected ? 'online' : 'offline');
      }
      var pill = document.getElementById('pc-sheet-mode');
      if (pill) {
        pill.textContent = this.hwConnected ? '🟢 松果CAM 板端ASR已联机' : '📱 独立网页 · 云端API合成';
        pill.className = 'pc-mode-pill ' + (this.hwConnected ? 'online' : '');
      }
    },

    openConfigModal: function () {
      var self = this;
      var dlg = document.getElementById('popup');
      var title = document.getElementById('dialog-title');
      var inside = document.getElementById('inside');
      if (!dlg || !inside) return;
      title.textContent = '松果CAM 节目效果 & 手机联动中心';
      var stText = this.hwConnected
        ? '🟢 已联机松果CAM' + (this.hwStatus && this.hwStatus.batteryPct >= 0 ? (' · 电量 ' + this.hwStatus.batteryPct + '% · 表情 ' + (this.hwStatus.emotion || 'neutral')) : '')
        : '⚪ 未检测到硬件（已自动开启手机/网页独立整活模式）';

      inside.innerHTML =
        '<div class="pc-cfg-status">' + stText + '</div>' +
        '<div class="pc-cfg-section">' +
          '<strong>🎬 一键试听节目效果（纯正原声 & 灭建国克隆）</strong>' +
          '<div class="pc-test-row">' +
            '<button type="button" class="secondary" id="pc-t-praise">🐾 大开门·真棒</button>' +
            '<button type="button" class="secondary" id="pc-t-laugh">🐉 奶龙·雷霆大笑</button>' +
            '<button type="button" class="secondary" id="pc-t-enc">🧔 灭建国鼓励</button>' +
          '</div>' +
        '</div>' +
        '<div class="pc-cfg-section">' +
          '<label class="pc-toggle"><input type="checkbox" id="pc-sfx-chk"' + (this.cfg.sfxEnabled ? ' checked' : '') + '> <span>开启网页/手机端整活语音（未连松果CAM时生效）</span></label>' +
        '</div>' +
        '<div class="pc-cfg-section">' +
          '<label>松果CAM 硬件地址（电脑隧道默认 ws://127.0.0.1:8787/ws）</label>' +
          '<input id="pc-ws-inp" type="text" class="pc-inp" placeholder="留空自动探测，或填 ws://192.168.1.100:8787/ws" value="">' +
          '<label style="margin-top:8px;display:block">路演遥控房间号（评委 5G 手机扫码遥控桌上板子）</label>' +
          '<input id="pc-room-inp" type="text" class="pc-inp" placeholder="例如 pinea01（留空则不走中继）" value="">' +
          '<div class="pc-test-row" style="margin-top:10px">' +
            '<button type="button" class="cta" id="pc-save-btn">保存并重连</button>' +
            '<button type="button" class="secondary" id="pc-local-btn">🔌 连本机隧道</button>' +
            '<button type="button" class="ghost-btn" id="pc-clear-btn">恢复手机独立模式</button>' +
          '</div>' +
        '</div>';

      document.getElementById('pc-ws-inp').value = this.cfg.wsUrl || '';
      document.getElementById('pc-room-inp').value = this.cfg.room || '';

      document.getElementById('pc-t-praise').onclick = function () {
        self.onEvent('game.praise', { summary: '节目效果试音：真棒！' });
      };
      document.getElementById('pc-t-laugh').onclick = function () {
        self.onEvent('game.laugh', { summary: '节目效果试音：奶龙大笑！' });
      };
      document.getElementById('pc-t-enc').onclick = function () {
        self.lastEncourageTs = 0;
        if (self.hwConnected) {
          self.sendWs({ type: 'game.event', event: 'encourage.trigger', payload: self.context });
        } else {
          self.triggerStandaloneEncourage('manual');
        }
      };
      document.getElementById('pc-sfx-chk').onchange = function (e) {
        self.setSfxEnabled(e.target.checked);
      };
      var closeDlg = function () {
        if (typeof dlg.close === 'function') {
          if (dlg.open) dlg.close();
        } else {
          dlg.removeAttribute('open');
          dlg.classList.remove('dialog-fallback');
        }
      };
      document.getElementById('pc-save-btn').onclick = function () {
        self.cfg.wsUrl = document.getElementById('pc-ws-inp').value.trim();
        self.cfg.room = document.getElementById('pc-room-inp').value.trim();
        saveCfg(self.cfg);
        self.connectHardware(false);
        closeDlg();
      };
      document.getElementById('pc-local-btn').onclick = function () {
        self.cfg.wsUrl = 'ws://127.0.0.1:8787/ws';
        self.cfg.room = '';
        saveCfg(self.cfg);
        self.connectHardware(false);
        closeDlg();
      };
      document.getElementById('pc-clear-btn').onclick = function () {
        self.cfg.wsUrl = '';
        self.cfg.room = '';
        saveCfg(self.cfg);
        self.connectHardware(true);
        self.showBanner('已切换回手机/网页独立整活模式', 'hw', 2500);
        closeDlg();
      };

      if (typeof dlg.showModal === 'function') {
        if (!dlg.open) dlg.showModal();
      } else {
        dlg.setAttribute('open', '');
        dlg.classList.add('dialog-fallback');
      }
    }
  };

  global.PineaCompanion = Companion;

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { Companion.init(); });
  } else {
    Companion.init();
  }
})(window);
