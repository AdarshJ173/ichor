// What a page gets in place of a blocked script it waits for, where a filter rule asks for that (redirect=name). Without it
// some videos never start and some buttons never answer. Each one has the names a page calls, does nothing with them, and
// says at once that there is no ad. Written for Ichor from the public descriptions of these scripts; no filter project's code
// is in here. A line that starts with //! gives a stand-in the names that lists call it by. None of them sends anything.
//! google-ima.js google-ima3
(() => {
    if (window.google?.ima?.AdsLoader) return;
    const ima = {};
    // Anything else a page may call is there and does nothing.
    const soft = (o, answer) => new Proxy(o, { get: (o, name) => name in o ? o[name] : typeof name === 'string' && name !== 'then' ? () => answer?.(name) : undefined });
    const named = text => Object.fromEntries(text.split(' ').map(pair => pair.split('=')));
    class Heard {
        constructor() { this.heard = new Map(); return soft(this); }
        addEventListener(types, act, options, scope) { for (const type of [types].flat()) this.heard.set(type, [...this.heard.get(type) ?? [], [act, scope]]); }
        removeEventListener(types, act) { for (const type of [types].flat()) this.heard.set(type, (this.heard.get(type) ?? []).filter(([other]) => other !== act)); }
        tell(type, event) {
            for (const [act, scope] of this.heard.get(type) ?? []) try { (act.handleEvent ?? act).call(scope ?? act, event); } catch (e) { console.error(e); }
        }
    }
    const pod = soft({ getAdPosition: () => 1, getTotalAds: () => 1, getPodIndex: () => 0, getTimeOffset: () => 0, getMaxDuration: () => -1, getIsBumper: () => false });
    const ad = soft({ getAdPodInfo: () => pod, getDuration: () => 0, getMinSuggestedDuration: () => 0, getSkipTimeOffset: () => -1, isLinear: () => true, isSkippable: () => false,
        getWidth: () => 0, getHeight: () => 0, getVastMediaWidth: () => 0, getVastMediaHeight: () => 0, getWrapperAdIds: () => [], getWrapperAdSystems: () => [], getWrapperCreativeIds: () => [],
        getCompanionAds: () => [], getUniversalAdIds: () => [], getTraffickingParameters: () => ({}), getUiElements: () => [] }, () => '');
    ima.AdEvent = class { constructor(type) { this.type = type; } getAd() { return ad; } getAdData() { return {}; } };
    ima.AdEvent.Type = named('AD_BREAK_READY=adBreakReady AD_BUFFERING=adBuffering AD_CAN_PLAY=adCanPlay AD_METADATA=adMetadata AD_PROGRESS=adProgress ALL_ADS_COMPLETED=allAdsCompleted CLICK=click COMPLETE=complete CONTENT_PAUSE_REQUESTED=contentPauseRequested CONTENT_RESUME_REQUESTED=contentResumeRequested DURATION_CHANGE=durationChange EXPANDED_CHANGED=expandedChanged FIRST_QUARTILE=firstQuartile IMPRESSION=impression INTERACTION=interaction LINEAR_CHANGE=linearChange LINEAR_CHANGED=linearChanged LOADED=loaded LOG=log MIDPOINT=midpoint PAUSED=pause RESUMED=resume SKIPPABLE_STATE_CHANGED=skippableStateChanged SKIPPED=skip STARTED=start THIRD_QUARTILE=thirdQuartile USER_CLOSE=userClose VIDEO_CLICKED=videoClicked VIDEO_ICON_CLICKED=videoIconClicked VIEWABLE_IMPRESSION=viewable_impression VOLUME_CHANGED=volumeChange VOLUME_MUTED=mute');
    ima.AdError = class extends Error { getErrorCode() { return 1009; } getVastErrorCode() { return 303; } getInnerError() { return null; } getMessage() { return this.message; } getType() { return 'adLoadError'; } };
    ima.AdError.ErrorCode = {};
    ima.AdError.Type = named('AD_LOAD=adLoadError AD_PLAY=adPlayError');
    ima.AdErrorEvent = class { constructor() { this.type = 'adError'; this.error = new ima.AdError('No ads'); } getError() { return this.error; } getUserRequestContext() { return {}; } };
    ima.AdErrorEvent.Type = { AD_ERROR: 'adError' };
    ima.AdsManagerLoadedEvent = class { constructor(manager, context) { this.type = 'adsManagerLoaded'; this.manager = manager; this.context = context; } getAdsManager() { return this.manager; } getUserRequestContext() { return this.context; } };
    ima.AdsManagerLoadedEvent.Type = { ADS_MANAGER_LOADED: 'adsManagerLoaded' };
    // An ad that is over as soon as it starts, so that the player goes on with what it is there for.
    ima.AdsManager = class extends Heard {
        constructor() { super(); Object.assign(this, { volume: 1, begun: false, gone: false }); }
        say(names) { setTimeout(() => { for (const name of names) if (!this.gone) this.tell(ima.AdEvent.Type[name], new ima.AdEvent(ima.AdEvent.Type[name])); }, 0); }
        init() { this.say(['LOADED']); }
        start() { if (!this.begun) { this.begun = true; this.say(['STARTED', 'IMPRESSION', 'COMPLETE', 'CONTENT_RESUME_REQUESTED', 'ALL_ADS_COMPLETED']); } }
        skip() {} stop() { this.start(); } destroy() { this.gone = true; }
        getVolume() { return this.volume; } setVolume(to) { this.volume = to; }
        getRemainingTime() { return 0; } getCuePoints() { return []; } getAdSkippableState() { return false; } isCustomPlaybackUsed() { return false; } isCustomClickTrackingUsed() { return false; }
    };
    ima.AdsLoader = class extends Heard {
        constructor() { super(); this.settings = new ima.ImaSdkSettings(); }
        getSettings() { return this.settings; }
        getVersion() { return ima.VERSION; }
        requestAds(request, context) { setTimeout(() => this.tell('adsManagerLoaded', new ima.AdsManagerLoadedEvent(new ima.AdsManager(), context)), 0); }
    };
    ima.ImaSdkSettings = class { constructor() { this.values = {}; return new Proxy(this, { get: (o, name) => name in o ? o[name] : /^set/.test(name) ? to => { o.values[name.slice(3)] = to; } : /^(get|is)/.test(name) ? () => o.values[name.replace(/^(get|is)/, '')] ?? (name[0] === 'i' ? false : '') : undefined }); } };
    ima.ImaSdkSettings.VpaidMode = { DISABLED: 0, ENABLED: 1, INSECURE: 2 };
    ima.ImaSdkSettings.CompanionBackfillMode = named('ALWAYS=always ON_MASTER_AD=on_master_ad');
    for (const name of ['AdDisplayContainer', 'AdsRequest', 'AdsRenderingSettings', 'AdCuePoints', 'CompanionAdSelectionSettings', 'AdPodInfo', 'UniversalAdIdInfo']) ima[name] = class { constructor() { return soft(this); } };
    ima.AdsRenderingSettings.AUTO_SCALE = -1;
    ima.CompanionAdSelectionSettings.CreativeType = named('ALL=All FLASH=Flash IMAGE=Image');
    ima.CompanionAdSelectionSettings.ResourceType = named('ALL=All HTML=Html IFRAME=IFrame STATIC=Static');
    ima.CompanionAdSelectionSettings.SizeCriteria = named('IGNORE=IgnoreSize SELECT_EXACT_MATCH=SelectExactMatch SELECT_NEAR_MATCH=SelectNearMatch SELECT_FLUID=SelectFluid');
    ima.UiElements = named('AD_ATTRIBUTION=adAttribution COUNTDOWN=countdown');
    ima.ViewMode = named('FULLSCREEN=fullscreen NORMAL=normal');
    ima.OmidAccessMode = named('DOMAIN=domain FULL=full LIMITED=limited');
    ima.VERSION = '3.700.0';
    ima.settings = new ima.ImaSdkSettings();
    // Live streams with ads built in have to take the way they keep for errors.
    const api = {};
    api.StreamEvent = class { constructor(type) { this.type = type; } getStreamData() { return { errorMessage: 'No ads' }; } getAd() { return null; } };
    api.StreamEvent.Type = named('AD_BREAK_ENDED=adBreakEnded AD_BREAK_STARTED=adBreakStarted AD_PROGRESS=adProgress CLICK=click COMPLETE=complete CUEPOINTS_CHANGED=cuepointsChanged ERROR=error LOADED=loaded STARTED=started STREAM_INITIALIZED=streamInitialized');
    api.StreamManager = class extends Heard { requestStream() { setTimeout(() => this.tell('error', new api.StreamEvent('error')), 0); } contentTimeForStreamTime(t) { return t; } streamTimeForContentTime(t) { return t; } previousCuePointForStreamTime() { return null; } };
    for (const name of ['StreamRequest', 'LiveStreamRequest', 'VODStreamRequest', 'UiSettings']) api[name] = class { constructor(values) { Object.assign(this, values); return soft(this); } };
    ima.dai = { api };
    (window.google ??= {}).ima = ima;
})();
//! googletagservices_gpt.js googletagservices.com/gpt.js googletagservices-gpt
(() => {
    const queue = window.googletag?.cmd ?? [], slots = [], heard = {};
    // Most of these calls are made in one long chain.
    const chain = o => { const all = new Proxy(o, { get: (o, name) => name in o ? o[name] : typeof name !== 'string' || name === 'then' ? undefined : /^get.*(s|Targeting)$/.test(name) ? () => [] : /^get/.test(name) ? () => null : () => all }); return all; };
    const over = slot => { for (const type of ['slotRequested', 'slotResponseReceived', 'slotRenderEnded']) for (const act of heard[type] ?? []) setTimeout(act, 0, { slot, isEmpty: true, serviceName: 'publisher_ads', size: null }); };
    const service = chain({ addEventListener(type, act) { (heard[type] ??= []).push(act); return service; }, removeEventListener(type, act) { heard[type] = (heard[type] ?? []).filter(other => other !== act); }, getSlots: () => slots, refresh(some) { (some ?? slots).forEach(over); }, isInitialLoadDisabled: () => false });
    const define = (path, size, id) => { const slot = chain({ getAdUnitPath: () => path, getSlotElementId: () => id ?? '', getResponseInformation: () => null }); slots.push(slot); return slot; };
    const tag = window.googletag ??= {};
    Object.assign(tag, { apiReady: true, pubadsReady: true, pubads: () => service, companionAds: () => service, content: () => service, defineSlot: define, defineOutOfPageSlot: (path, id) => define(path, null, id),
        display(what) { const slot = slots.find(s => s === what || s.getSlotElementId() === (what?.id ?? what)); if (slot) over(slot); }, destroySlots(some) { for (const slot of some ?? [...slots]) slots.splice(slots.indexOf(slot), 1); return true; },
        enableServices() {}, disablePublisherConsole() {}, openConsole() {}, setAdIframeTitle() {}, setConfig() {}, getConfig: () => ({}), getVersion: () => '', sizeMapping: () => { const all = chain({ build: () => [] }); return all; },
        enums: { OutOfPageFormat: { TOP_ANCHOR: 2, BOTTOM_ANCHOR: 3, REWARDED: 4, INTERSTITIAL: 5 } } });
    const run = act => { try { act.call(tag); } catch (e) { console.error(e); } };
    tag.cmd = { push(...acts) { acts.forEach(run); return acts.length; } };
    [...queue].forEach(run);
})();
//! googlesyndication_adsbygoogle.js googlesyndication.com/adsbygoogle.js googlesyndication-adsbygoogle
(() => {
    const done = () => { for (const el of document.querySelectorAll('ins.adsbygoogle:not([data-adsbygoogle-status])')) { el.dataset.adsbygoogleStatus = 'done'; el.dataset.adStatus = 'unfilled'; } };
    window.adsbygoogle = { loaded: true, length: 0, push() { done(); } };
    done();
    document.addEventListener('DOMContentLoaded', done);
})();
//! google-analytics_analytics.js google-analytics.com/analytics.js google-analytics
(() => {
    const name = window.GoogleAnalyticsObject || 'ga', before = window[name]?.q ?? [];
    const tracker = new Proxy({}, { get: (_, key) => typeof key === 'string' && key !== 'then' ? () => undefined : undefined });
    // Some links wait until they were counted.
    const ga = (...args) => {
        const last = args[args.length - 1];
        if (typeof args[0] === 'function') setTimeout(args[0], 0, tracker);
        else if (typeof last?.hitCallback === 'function') setTimeout(last.hitCallback, 0);
        else if (args[0] === 'set' && args[1] === 'hitCallback' && typeof last === 'function') setTimeout(last, 0);
    };
    Object.assign(ga, { create: () => tracker, getByName: () => tracker, getAll: () => [tracker], remove() {}, loaded: true });
    window[name] = ga;
    for (const args of before) ga(...args);
    window.dataLayer?.hide?.end?.();
})();
//! google-analytics_ga.js google-analytics.com/ga.js google-analytics-ga
(() => {
    const before = Array.isArray(window._gaq) ? window._gaq : [];
    const tracker = new Proxy({}, { get: (_, key) => key === '_getLinkerUrl' ? url => url : typeof key === 'string' && key !== 'then' ? () => undefined : undefined });
    const run = act => { if (typeof act === 'function') act(); else if (act?.[0] === '_link' && act[1]) location.assign(act[1]); else if (act?.[0] === '_set' && act[1] === 'hitCallback') act[2]?.(); };
    window._gat = { _getTracker: () => tracker, _createTracker: () => tracker, _getTrackerByName: () => tracker, _anonymizeIp() {} };
    window._gaq = { push(...acts) { acts.forEach(run); return 0; }, _createAsyncTracker: () => tracker, _getAsyncTracker: () => tracker };
    before.forEach(run);
})();
//! googletagmanager_gtm.js googletagmanager.com/gtm.js googletagmanager-gtm
(() => {
    const layer = window.dataLayer ??= [], push = layer.push;
    const run = o => { if (typeof o?.eventCallback === 'function') setTimeout(o.eventCallback, 0, 'GTM-0'); else if (typeof o?.[2]?.event_callback === 'function') setTimeout(o[2].event_callback, 0); };
    layer.push = function (...all) { const n = push.apply(this, all); all.forEach(run); return n; };
    layer.forEach(run);
    layer.hide?.end?.();
})();
//! amazon_apstag.js amazon-apstag
(() => {
    const before = window.apstag?._Q ?? [];
    const tag = window.apstag = { init(_, act) { act?.(); }, fetchBids(_, act) { if (act) setTimeout(act, 0, []); }, setDisplayBids() {}, targetingKeys: () => [], renderImp() {}, debug() {}, dpa() {}, rpa() {}, upa() {}, _Q: [] };
    for (const [kind, args] of before) (kind === 'i' ? tag.init : kind === 'f' ? tag.fetchBids : () => {})(...args);
})();
//! prebid-ads.js
window.canRunAds = true;
window.isAdBlockActive = false;
//! fuckadblock.js-3.2.0 nofab.js prevent-fab-3.2.0 blockadblock.js
(() => {
    // Says "no ad blocker" to whoever asks.
    class Check {
        constructor() { this.acts = []; }
        setOption() { return this; }
        check() { this.acts.forEach(act => setTimeout(act, 0)); return true; }
        emitEvent(found) { if (!found) this.check(); return this; }
        clearEvent() { this.acts = []; }
        on(found, act) { if (!found) { this.acts.push(act); setTimeout(act, 0); } return this; }
        onDetected() { return this; }
        onNotDetected(act) { return this.on(false, act); }
    }
    for (const name of ['FuckAdBlock', 'BlockAdBlock', 'SniffAdBlock']) {
        window[name] = Check;
        window[name[0].toLowerCase() + name.slice(1)] = new Check();
    }
})();
//! fingerprint2.js
(() => {
    const Print = window.Fingerprint2 = function () {};
    const give = (options, act) => setTimeout(act ?? options, 0, []);
    Object.assign(Print, { get: give, getV18: give, getPromise: () => Promise.resolve([]), x64hash128: () => crypto.randomUUID().replace(/-/g, '') });
    Print.prototype.get = act => setTimeout(act, 0, Print.x64hash128(), []);
})();
//! fingerprint3.js
window.FingerprintJS = (() => {
    const get = async () => ({ visitorId: crypto.randomUUID().replace(/-/g, ''), components: {}, confidence: { score: 0 }, version: '3' });
    const load = async () => ({ get });
    return { load, hashComponents: () => '', default: { load } };
})();
//! chartbeat.js
window.pSUPERFLY = window.pSUPERFLY_mab = new Proxy({}, { get: (_, key) => typeof key === 'string' && key !== 'then' ? () => undefined : undefined });
