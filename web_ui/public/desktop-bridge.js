/*
 * Slide Dictionary desktop bridge adapter.
 * Connects the React UI (window.slideDictBridge) to the PySide6 QWebChannel
 * backend (slidedictionaryBridge). Loaded only inside the desktop app; in a
 * normal browser QWebChannel is absent and the UI keeps working standalone.
 */
(function () {
  'use strict';

  if (typeof window === 'undefined') return;

  let bridge = null;
  const pendingPage = new Map();
  const pendingLesson = new Map();
  const pendingConvert = new Map();
  const progressListeners = new Set();
  const queuedLanguages = [];
  let requestSeq = 0;

  function bytesToBase64(buffer) {
    const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
    let binary = '';
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
      binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
    }
    return btoa(binary);
  }

  function base64ToArrayBuffer(b64) {
    const binary = atob(b64);
    const len = binary.length;
    const bytes = new Uint8Array(len);
    for (let i = 0; i < len; i++) bytes[i] = binary.charCodeAt(i);
    return bytes.buffer;
  }

  function nextId() {
    requestSeq += 1;
    return 'req-' + Date.now() + '-' + requestSeq;
  }

  function attachBridge(b) {
    bridge = b;

    if (b.translationPageReady && b.translationPageReady.connect) {
      b.translationPageReady.connect(function (requestId, resultJson) {
        const entry = pendingPage.get(requestId);
        if (!entry) return;
        pendingPage.delete(requestId);
        try {
          const res = JSON.parse(resultJson || '{}');
          if (res.ok && res.translatedPageBuffer) {
            res.translatedPageBuffer = base64ToArrayBuffer(res.translatedPageBuffer);
          }
          if (res.ok && res.fullTranslatedPdfBuffer) {
            res.fullTranslatedPdfBuffer = base64ToArrayBuffer(res.fullTranslatedPdfBuffer);
          }
          entry.resolve(res);
        } catch (err) {
          entry.resolve({ ok: false, message: 'Could not read translation result: ' + err });
        }
      });
    }

    if (b.translationProgress && b.translationProgress.connect) {
      b.translationProgress.connect(function (payload) {
        let progress;
        try {
          progress = JSON.parse(payload || '{}');
        } catch (_) {
          progress = { text: String(payload || '') };
        }
        progressListeners.forEach(function (cb) {
          try { cb(progress); } catch (_) {}
        });
      });
    }

    if (b.translationLessonReady && b.translationLessonReady.connect) {
      b.translationLessonReady.connect(function (requestId, resultJson) {
        const entry = pendingLesson.get(requestId);
        if (!entry) return;
        pendingLesson.delete(requestId);
        try {
          const res = JSON.parse(resultJson || '{}');
          if (res.ok && res.translatedBuffer) {
            res.translatedBuffer = base64ToArrayBuffer(res.translatedBuffer);
          }
          entry.resolve(res);
        } catch (err) {
          entry.resolve({ ok: false, message: 'Could not read translation result: ' + err });
        }
      });
    }

    if (b.presentationConverted && b.presentationConverted.connect) {
      b.presentationConverted.connect(function (requestId, resultJson) {
        const entry = pendingConvert.get(requestId);
        if (!entry) return;
        pendingConvert.delete(requestId);
        try {
          const res = JSON.parse(resultJson || '{}');
          if (res.ok && res.pdfBuffer) {
            res.pdfBuffer = base64ToArrayBuffer(res.pdfBuffer);
          }
          entry.resolve(res);
        } catch (err) {
          entry.resolve({ ok: false, message: 'Could not read converted PDF: ' + err });
        }
      });
    }
    // Flush language updates that were queued before the channel was ready.
    while (queuedLanguages.length) {
      const pair = queuedLanguages.shift();
      try { b.setLanguages(pair[0], pair[1]); } catch (_) {}
    }

    window.slideDictBridge = {
      syncLanguages: function (sourceLang, targetLang) {
        try { b.setLanguages(String(sourceLang || ''), String(targetLang || '')); } catch (_) {}
      },
      prewarmTranslation: function () {
        try { return b.prewarmTranslationModel(); } catch (_) { return false; }
      },
      onTranslationProgress: function (cb) {
        if (typeof cb !== 'function') return function () {};
        progressListeners.add(cb);
        return function () { progressListeners.delete(cb); };
      },
      translatePage: function (req) {
        return new Promise(function (resolve) {
          try {
            const id = nextId();
            pendingPage.set(id, { resolve: resolve });
            const payload = {
              lessonId: req && req.lessonId ? String(req.lessonId) : '',
              originalFileName: req && req.originalFileName ? String(req.originalFileName) : '',
              originalBuffer: bytesToBase64(req.originalBuffer),
              pageIndex: Number(req && req.pageIndex != null ? req.pageIndex : 0),
              displayPosition: Number(req && req.displayPosition != null ? req.displayPosition : 0),
              sourceLang: req && req.sourceLang ? String(req.sourceLang) : '',
              targetLang: req && req.targetLang ? String(req.targetLang) : '',
              glossary: Array.isArray(req && req.glossary) ? req.glossary : [],
            };
            b.startTranslatePage(id, JSON.stringify(payload));
          } catch (err) {
            resolve({ ok: false, message: 'Could not send page to translation engine: ' + err });
          }
        });
      },
      convertPresentation: function (req) {
        return new Promise(function (resolve) {
          try {
            if (!b.startConvertPresentation) {
              resolve({ ok: false, message: 'Presentation conversion is unavailable in this build.' });
              return;
            }
            const id = nextId();
            pendingConvert.set(id, { resolve: resolve });
            b.startConvertPresentation(id, JSON.stringify({
              fileName: req && req.fileName ? String(req.fileName) : 'presentation.pptx',
              fileBuffer: bytesToBase64(req.fileBuffer),
            }));
          } catch (err) {
            resolve({ ok: false, message: 'Could not convert presentation: ' + err });
          }
        });
      },
      translateLesson: function (req) {
        return new Promise(function (resolve) {
          try {
            const id = nextId();
            pendingLesson.set(id, { resolve: resolve });
            const payload = {
              lessonId: req && req.lessonId ? String(req.lessonId) : '',
              originalFileName: req && req.originalFileName ? String(req.originalFileName) : '',
              originalBuffer: bytesToBase64(req.originalBuffer),
              sourceLang: req && req.sourceLang ? String(req.sourceLang) : '',
              targetLang: req && req.targetLang ? String(req.targetLang) : '',
              glossary: Array.isArray(req && req.glossary) ? req.glossary : [],
            };
            b.startTranslateLesson(id, JSON.stringify(payload));
          } catch (err) {
            resolve({ ok: false, message: 'Could not send lesson to translation engine: ' + err });
          }
        });
      },
    };
  }

  let initAttempts = 0;
  function init() {
    // In a plain browser preview QWebChannel/transport never appears, so stop
    // trying after a few seconds and leave window.slideDictBridge undefined.
    if (!window.QWebChannel || !window.qt || !window.qt.webChannelTransport) {
      initAttempts += 1;
      if (initAttempts <= 40) setTimeout(init, 100);
      return;
    }
    new window.QWebChannel(window.qt.webChannelTransport, function (channel) {
      const b = channel.objects.slidedictionaryBridge;
      if (b) {
        attachBridge(b);
      }
    });
  }

  init();
})();
