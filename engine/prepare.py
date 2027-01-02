#!/usr/bin/env python3
"""Apply Ichor's local GTK port changes to a verified WebKitGTK 2.54.6 tree."""
import hashlib
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
source = Path(sys.argv[1]).resolve() / "Source"
changes = {}


def write(path, data):
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def edit(name, digest, *edits):
    path = source / name
    backup = path.with_suffix(path.suffix + ".upstream")
    original = (backup if backup.exists() else path).read_bytes()
    if hashlib.sha256(original).hexdigest() != digest:
        raise SystemExit(f"Unexpected source version in {name}")
    text = original.decode()
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"Ambiguous edit in {name}: {old!r}")
        text = text.replace(old, new)
    changes[backup] = original
    changes[path] = text.encode()


def include(name):
    return f'#include "IchorPartitions.h"\n\nnamespace {name} {{'


# Keep WebKit's hardware display clock. Avoid waking an idle adapter just
# to learn that none of its outputs could have provided that clock.
display = "WebKit/UIProcess/glib/DisplayVBlankMonitorDRM.cpp"
changes[(source / display).with_name("IchorDisplay.h")] = (here / "display.h").read_bytes()
probe = "        auto fd = UnixFileDescriptor { open(devices[i]->nodes[DRM_NODE_PRIMARY], O_RDWR | O_CLOEXEC), UnixFileDescriptor::Adopt };"
edit(display, "0baf47495be09f05d15c56f499f90f4557adece338f36cedb831572edb2f690d",
     ('#include "ScreenManager.h"', '#include "ScreenManager.h"\n#include "IchorDisplay.h"'),
     (probe, """#if PLATFORM(GTK) && OS(LINUX)
        if (IchorDisplay::idle(devices[i]->nodes[DRM_NODE_PRIMARY]))
            continue;
#endif
""" + probe))


# Each redirect is a new SoupMessage. Keep the normal jar disconnected and
# honor the request's credentials mode before attaching the partition.
task = "WebKit/NetworkProcess/soup/NetworkDataTaskSoup.cpp"
store = "WebCore/platform/network/soup/NetworkStorageSessionSoup.cpp"
for unit in (task, store):
    changes[(source / unit).with_name("IchorPartitions.h")] = (here / "partitions.h").read_bytes()

edit(task, "25529bd6542ce878bbc0f17af5a7e3acdb1fe42d729d66ae4cf748c2e7b471b3",
     ("namespace WebKit {", include("WebKit")),
     ("    m_isBlockingCookies = shouldBlockCookies;", """    m_isBlockingCookies = shouldBlockCookies;
    if (shouldBlockCookies && !isTopLevelNavigation() && m_currentRequest.allowCookies()
        && m_storedCredentialsPolicy == StoredCredentialsPolicy::Use
        && NetworkSession::isResourceFromKnownCrossSiteTracker(m_currentRequest.firstPartyForCookies(), m_currentRequest.url()) == IsKnownCrossSiteTracker::No) {
        if (auto* storage = m_session->networkStorageSession())
            IchorCookies::prepare(m_soupMessage.get(), storage->cookieStorage());
    }"""))

# Don't short-circuit secure embedded documents in the renderer. The
# network process alone decides which jar, if any, the document may use.
edit("WebKit/WebProcess/WebPage/WebCookieJar.cpp", "824333051e2e5a45083dc487bcf7c1646ff5d06087c73bc765c40c2adeafd6fe",
     ("    return BlockCookies::Yes;", """    if (firstPartyForCookies.protocolIs("https"_s) && resourceURL.protocolIs("https"_s))
        return BlockCookies::WillDecideInNetworkProcess;
    return BlockCookies::Yes;"""))

edit("WebCore/platform/network/NetworkStorageSession.cpp", "4902c89b7f76e59915e31ff53a75d574c7eaaadae1ae5ce112fb739cb70ca587",
     ("    return thirdPartyCookieBlockingDecisionForRequest(firstParty, url, frameID, pageID, shouldRelaxThirdPartyCookieBlocking, isKnownCrossSiteTracker) !=",
      """    if (firstParty.protocolIs("https"_s) && url.protocolIs("https"_s) && isKnownCrossSiteTracker == IsKnownCrossSiteTracker::No
        && cookieAcceptPolicy() != HTTPCookieAcceptPolicy::Never)
        return true;
    return thirdPartyCookieBlockingDecisionForRequest(firstParty, url, frameID, pageID, shouldRelaxThirdPartyCookieBlocking, isKnownCrossSiteTracker) !="""))

blocked = "    if (applyTrackingPrevention == ApplyTrackingPrevention::Yes && "
check = "shouldBlockCookies(firstParty, url, frameID, pageID, "
set_check = blocked + check + "relaxThirdPartyCookieBlocking, isKnownCrossSiteTracker))"
get_check = blocked + "session." + check + "shouldRelaxThirdPartyCookieBlocking, isKnownCrossSiteTracker))"
edit(store, "3949db6c55c7a5edfb48346edfb53a68e6903d168d572a924a1bc58fe172da4b",
     ("namespace WebCore {", include("WebCore")),
     (set_check + "\n        return;", set_check + """ {
        if (isKnownCrossSiteTracker == IsKnownCrossSiteTracker::No)
            IchorCookies::store(cookieStorage(), urlToSoupURI(firstParty).get(), urlToSoupURI(url).get(), value.utf8().data(), true);
        return;
    }"""),
     (get_check + "\n        return nullptr;", get_check + """ {
        if (includeSecureCookies == IncludeSecureCookies::No || isKnownCrossSiteTracker == IsKnownCrossSiteTracker::Yes)
            return nullptr;
        auto uri = urlToSoupURI(url);
        auto* jar = IchorCookies::partition(session.cookieStorage(), urlToSoupURI(firstParty).get(), uri.get(), false);
        if (!jar)
            return nullptr;
        CookieList isolated(soup_cookie_jar_get_cookie_list(jar, uri.get(), forHTTPHeader == ForHTTPHeader::Yes));
        if (isolated && didAccessSecureCookies)
            *didAccessSecureCookies = true;
        return isolated;
    }"""),
     ("    CookieList cookies(soup_cookie_jar_all_cookies(cookieJar));\n    for (GSList*",
      "    IchorCookies::clear(cookieJar);\n    CookieList cookies(soup_cookie_jar_all_cookies(cookieJar));\n    for (GSList*"),
     ("        CString hostNameString = hostname.utf8();",
      """        CString hostNameString = hostname.utf8();
        IchorCookies::clearHost(cookieJar, hostNameString.data(), includeHttpOnlyCookies == IncludeHttpOnlyCookies::Yes);"""))

# An open MediaSource keeps its callbacks alive forever on GTK, even after
# its URL is revoked and the player has been removed and paused. Trace the
# owning DOM tree as WebKit does for RemotePlayback. Retained nodes keep
# their streams and listeners, including across moves between containers.
media = "WebCore/Modules/mediasource/"
for cls, header, idl in (
    ("MediaSource", "d8e70af1b0e927aadaf557b1880fcb9ee730a83b9b83aeff86a463d7facd2895",
     "a28874f0342164b5ad9c3561b01426df77170022b709b3272106d8cdac5c2bbc"),
    ("SourceBuffer", "1741f703f08f1f9e0bce2c7d216709594ec6e5de8a4371301399b2fba68987d9",
     "30be65c163e960918d911e8297bbca02900004f45fac0bfbeb97de5d514a41c7"),
):
    edit(media + cls + ".h", header,
         ("namespace WebCore {", "namespace WebCore {\nclass Node;"),
         ("    USING_CAN_MAKE_WEAKPTR(ActiveDOMObject);",
          "    USING_CAN_MAKE_WEAKPTR(ActiveDOMObject);\n    Node* ownerNode() const;"))
    extra = "    GenerateAddOpaqueRoot=ownerNode,\n" if cls == "MediaSource" else ""
    edit(media + cls + ".idl", idl,
         ("    ActiveDOMObject,", extra + "    GenerateIsReachable=ImplOwnerNodeRoot,\n    ActiveDOMObject,"))

edit(media + "MediaSource.cpp", "f56e3fb455931028ff5ece3f33e3ce9786797394b27e3e30abc170532ac80612",
     ("bool MediaSource::virtualHasPendingActivity() const", """Node* MediaSource::ownerNode() const
{
    return m_mediaElement.get();
}

bool MediaSource::virtualHasPendingActivity() const"""),
     ("    return m_private || m_associatedRegistryCount;",
      """    return m_associatedRegistryCount || (m_private && (!m_mediaElement || m_mediaElement->isConnected()
        || !m_mediaElement->paused() || m_mediaElement->seeking()));"""))

edit(media + "SourceBuffer.cpp", "7fa25101263f84a25342d6191b29e96b44bd4650289b6fae3af6650666041974",
     ("bool SourceBuffer::virtualHasPendingActivity() const", """Node* SourceBuffer::ownerNode() const
{
    return m_source ? m_source->ownerNode() : nullptr;
}

bool SourceBuffer::virtualHasPendingActivity() const"""),
     ("    return !!m_source;", "    return m_source && (m_updating || m_source->hasPendingActivity());"))

# The detached element already reports this cost to JavaScriptCore. The
# GTK MSE backend reported zero even while holding a decoded video frame.
edit("WebCore/platform/graphics/gstreamer/mse/MediaPlayerPrivateGStreamerMSE.cpp",
     "b3ab3741df5f1c944e14be00c768106a6ca5cece12f472f6e4d0f984fc3bca50",
     ("size_t MediaPlayerPrivateGStreamerMSE::extraMemoryCost() const\n{\n    return 0;",
      """size_t MediaPlayerPrivateGStreamerMSE::extraMemoryCost() const
{
    Locker lock { m_sampleMutex };
    auto* buffer = m_sample ? gst_sample_get_buffer(m_sample.get()) : nullptr;
    return buffer ? gst_buffer_get_size(buffer) : 0;"""))


# A click to play one item must carry to its replacement when a feed scrolls.
# WebKit's global "inherit gestures" switch also counts scripts evaluated by
# the embedder and let a fresh page make noise without any click. Instead use
# WebKit's record of interaction with media, just for the audible rate check.
# A denied policy, another document, background audio and frames get no grant.
# Rate checks must not also reject pause() on a playing element, including
# WebKit's own pause after removal. The explicit PiP guard runs before this.
video_check = "    if (m_restrictions & RequireUserGestureForVideoRateChange && element->isVideo() && !document->processingUserGestureForMedia())"
audio_check = "    if (m_restrictions & RequireUserGestureForAudioRateChange && (!element->isVideo() || element->hasAudio()) && !element->muted() && element->volume() && !document->processingUserGestureForMedia())"
edit("WebCore/html/MediaElementSession.cpp", "212620036b5cca8868ec5365c7e8e8e7f5c0ed591ebf6bd77992fddec8aa8d48",
     (video_check, """    if (state == MediaPlaybackState::Paused && !element->paused())
        return { };

""" + video_check),
     (audio_check, """    bool continuingVideo = state == MediaPlaybackState::Playing && element->isVideo()
        && document->isTopDocument() && element->isConnected() && !document->hidden()
        && !page->requiresUserGestureForVideoPlayback()
        && document->mediaState().contains(MediaProducerMediaState::HasUserInteractedWithMediaElement);
""" + audio_check.replace("if (", "if (!continuingVideo && ")))

# One picture a decoder can't show ended the whole video: WebKit allows no
# error at all. Graphics cards refuse pictures that refer to one that was lost
# in a seek or a change of quality, and Instagram then says "we're having
# trouble with playing this video". Skip them, as GStreamer does by itself and
# the software decoder always did. One lost picture takes all with it that build
# on it, until the next whole one, which can be 300 later. A decoder that only
# fails gets through 600 in a moment, and then the video still ends.
edit("WebCore/platform/graphics/gstreamer/MediaPlayerPrivateGStreamer.cpp",
     "12d119807b1578bb23ec5d8b63b91085ad538cb46de358c6ceb204693fd473d8",
     ('g_object_set(decoder, "max-errors", 0, nullptr);', 'g_object_set(decoder, "max-errors", 600, nullptr);'))

# A jump inside a video that still loads could stop its page for good, see flush.h.
mse = "WebCore/platform/graphics/gstreamer/mse/"
changes[source / mse / "IchorFlush.h"] = (here / "flush.h").read_bytes()
edit(mse + "WebKitMediaSourceGStreamer.cpp",
     "c779875f90c1513b5c37554ef66b1758c2a3de44d3a905691cd43edeac7d08ab",
     ('#include "WebKitMediaSourceGStreamer.h"\n', '#include "WebKitMediaSourceGStreamer.h"\n\n#include "IchorFlush.h"\n'),
     ("""        gst_pad_push_event(stream->pad.get(), gst_event_new_flush_start());
""", """        auto ichorKind = stream->track->type() == GStreamerTrackType::Video ? "video" : stream->track->type() == GStreamerTrackType::Audio ? "audio" : nullptr;
        auto ichorFlush = IchorFlush::start(GST_ELEMENT_CAST(stream->source), ichorKind);
        gst_pad_push_event(stream->pad.get(), gst_event_new_flush_start());
        ichorFlush->finish();
"""))

# Instagram's HE-AAC edit list can put the start of the programme *inside*
# one 46 ms packet. Dropping that packet leaves the first 23-25 ms empty.
# The player seeks past the hole as soon as the audio arrives, flushing
# both decoders before they have even produced a picture. Keep the part
# after zero; don't move later timestamps, change seeks or hide real holes.
# Fully negative padding is not a video frame. Sending it down the normal
# discard path adds a dropped *picture* for each discarded audio packet.
edit("WebCore/platform/graphics/SourceBufferPrivate.h",
     "d64b16d2de086585af8e1ce68810a91c05508f5949ac63e3324ffd61da62d759",
     ("    void setMode(SourceBufferAppendMode);", """    void setMode(SourceBufferAppendMode);
    bool appendsMediaSegments() const
    {
        assertIsCurrent(m_dispatcher.get());
        return m_appendMode == SourceBufferAppendMode::Segments;
    }"""))
edit(mse + "AppendPipeline.cpp", "bbf1a5c72624985deaffd5c219dd0eda788551810e9a5be565c5e1f12b6443ae",
     ('#include <gst/app/gstappsrc.h>', '#include <gst/app/gstappsrc.h>\n#include <gst/audio/gstaudiometa.h>'),
     ("static MediaTime bufferTimeToStreamTime(const GstSegment& segment, GstClockTime bufferTime)",
      """static bool isInstagramPlayback(const SecurityOriginData& origin)
{
    return origin.protocol() == "https"_s && (origin.host() == "www.instagram.com"_s || origin.host() == "instagram.com"_s || origin.host() == "m.instagram.com"_s);
}

static MediaTime bufferTimeToStreamTime(const GstSegment& segment, GstClockTime bufferTime)"""),
     ("        mediaSample->setTimestamps(pts, dts);", """        mediaSample->setTimestamps(pts, dts);
        if (track.streamType == StreamType::Audio && pts.isFinite() && pts < MediaTime::zeroTime() && pts == dts
            && mediaSample->duration() <= MediaTime(1, 20) && mediaSample->isSync()
            && sourceBufferPrivate().appendsMediaSegments() && !sourceBufferPrivate().timestampOffset()
            && !sourceBufferPrivate().appendWindow().first
            && sourceBufferPrivate().type().containerType() == "audio/mp4"_s) {
            RefPtr backend = playerPrivate();
            RefPtr player = backend ? backend->m_player.get() : nullptr;
            auto origin = player ? player->documentSecurityOrigin() : SecurityOriginData { };
            auto* caps = gst_sample_get_caps(mediaSample->sample().get());
            auto* format = caps && gst_caps_is_fixed(caps) ? gst_caps_get_structure(caps, 0) : nullptr;
            int version = 0;
            if (isInstagramPlayback(origin)
                && format && gst_structure_has_name(format, "audio/mpeg")
                && gst_structure_get_int(format, "mpegversion", &version) && version == 4) {
                auto trim = MediaTime::zeroTime() - pts;
                if (trim >= mediaSample->duration())
                    return;
                auto clipped = mediaSample->createCopyWithAdjustedStartTime(trim);
                auto* packet = gst_sample_get_buffer(clipped->platformSample().gstSample());
                if (packet && gst_buffer_is_writable(packet) && !gst_buffer_get_audio_clipping_meta(packet)
                    && gst_buffer_add_audio_clipping_meta(packet, GST_FORMAT_TIME, toGstClockTime(trim), 0)) {
                    m_sourceBufferPrivate.didReceiveSample(WTF::move(clipped));
                    return;
                }
            }
        }"""),
     # The append pipeline has its own H.264 parser. The initial caps, taken
     # from the demuxer, didn't say so. A second parser in playbin then
     # invented timestamps for the opening B frames after negative decode
     # times were clamped to zero. Advertise the installed parser only for
     # complete AVC access units. WebKit still checks decoder acceptance.
     ("    gstreamerTrack->setInitialCaps(appendPipelineTrack.finalCaps.get());",
      """    GRefPtr<GstCaps> initialCaps = appendPipelineTrack.finalCaps;
    if (player && appendPipelineTrack.streamType == StreamType::Video && appendPipelineTrack.parser && gst_caps_is_fixed(initialCaps.get())) {
        RefPtr client = player->m_player.get();
        auto* format = gst_caps_get_structure(initialCaps.get(), 0);
        auto* factory = gst_element_get_factory(appendPipelineTrack.parser.get());
        if (client && isInstagramPlayback(client->documentSecurityOrigin()) && factory
            && StringView::fromLatin1(gst_plugin_feature_get_name(GST_PLUGIN_FEATURE_CAST(factory))) == "h264parse"_s
            && gst_structure_has_name(format, "video/x-h264") && gst_structure_has_field(format, "codec_data")
            && !g_strcmp0(gst_structure_get_string(format, "stream-format"), "avc")
            && !g_strcmp0(gst_structure_get_string(format, "alignment"), "au")) {
            initialCaps = adoptGRef(gst_caps_copy(initialCaps.get()));
            gst_caps_set_simple(initialCaps.get(), "parsed", G_TYPE_BOOLEAN, TRUE, nullptr);
        }
    }
    gstreamerTrack->setInitialCaps(WTF::move(initialCaps));"""))

# Instagram can queue twenty or more avatars and grid previews as <link>
# preloads before the next photo arrives. At the default image priority the
# photo waits behind them all. Only move unprioritized thumbnail hints down
# one rung. No rewritten image URLs, no cancelled loads or new requests.
edit("WebCore/loader/cache/CachedResourceLoader.cpp", "ce3411cc00fa43d9f42d6b4348ce66dc273f55248b7134a795b7f80f5c0983a9",
     ("    auto resource = requestResource(type, WTF::move(request), ForPreload::Yes);",
      """    if (type == CachedResource::Type::ImageResource && request.isLinkPreload() && request.fetchPriority() == RequestPriority::Auto
        && document && document->isTopDocument()) {
        auto& page = document->url();
        auto& image = request.resourceRequest().url();
        if (page.protocolIs("https"_s) && (page.host() == "www.instagram.com"_s || page.host() == "instagram.com"_s || page.host() == "m.instagram.com"_s)
            && image.protocolIs("https"_s) && image.isMatchingDomain("cdninstagram.com"_s)
            && (image.query().contains("_s150x150_"_s) || image.query().contains("_s640x640_"_s)))
            request.setPriority(ResourceLoadPriority::VeryLow);
    }
    auto resource = requestResource(type, WTF::move(request), ForPreload::Yes);"""))

# Files from another program. WebKitGTK hides dropped and copied files from
# every page (webkit.org/b/271957), because a page can name a file itself, put
# the name on the clipboard or in a drag, and read it after the next paste.
# Names now count only when no page can have written them, and the files are
# readable before the page hears of them. Otherwise the page could ask first
# and be ended for it. Nothing but these files is granted, unless the browser
# is about to open the file as a page.
ui = "WebKit/UIProcess/"
changes[source / ui / "gtk/IchorFiles.h"] = (here / "files.h").read_bytes()
edit("WebCore/dom/DataTransfer.cpp", "0e4a60ae96eb9c13703556200311c2184512c380be9d2faecd7074c05498d886",
     ("""    return !forDrag() && m_pasteboard && m_pasteboard->fileContentState() == Pasteboard::FileContentState::InMemoryImage;""",
      """    if (forDrag())
        return forFileDrag();
    return m_pasteboard && m_pasteboard->fileContentState() != Pasteboard::FileContentState::NoFileOrImageData;"""))
edit(ui + "API/gtk/DropTargetGtk4.cpp", "291b3d0b783a6d792066d879e5b1928c201455cea59e2aff1a83fde3ae68b59d",
     ('#include "GtkUtilities.h"', '#include "GtkUtilities.h"\n#include "IchorFiles.h"'),
     ("    if (DragSource::isWebViewDrag(gdk_drop_get_drag(m_drop.get())))",
      "    if (DragSource::isWebViewDrag(gdk_drop_get_drag(m_drop.get())) || IchorFiles::writtenByPage(gdk_drop_get_formats(m_drop.get())))"))
edit(ui + "gtk/ClipboardGtk4.cpp", "ca11e052c20fc23c2037600ecb61c614c765b182870d855797d0a4df57c5b3fa",
     ('#include "GtkUtilities.h"', '#include "GtkUtilities.h"\n#include "IchorFiles.h"'),
     ("    ClipboardTask::create(m_clipboard, readMode)->readFilePaths(WTF::move(completionHandler));",
      """    if (gdk_clipboard_is_local(m_clipboard) || IchorFiles::writtenByPage(gdk_clipboard_get_formats(m_clipboard)))
        return completionHandler({ });
    ClipboardTask::create(m_clipboard, readMode)->readFilePaths(WTF::move(completionHandler));"""))
edit(ui + "gtk/WebPasteboardProxyGtk.cpp", "0c4c803d2f1f86818bedc98e5bd24eeac9d21a132af41cc2f41fdf0304e784df",
     ('#include "WebFrameProxy.h"', '#include "WebFrameProxy.h"\n#include "NetworkProcessMessages.h"\n#include "NetworkProcessProxy.h"\n#include "WebProcessProxy.h"\n#include "WebsiteDataStore.h"'),
     ("    Clipboard::get(pasteboardName).readFilePaths(WTF::move(completionHandler), connection.inDispatchSyncMessageCount() > 1 ? Clipboard::ReadMode::Synchronous : Clipboard::ReadMode::Asynchronous);",
      """    // The grant needs the main loop, which a nested message would hold up.
    if (connection.inDispatchSyncMessageCount() > 1)
        return completionHandler({ });
    Clipboard::get(pasteboardName).readFilePaths([process = WebProcessProxy::fromConnection(connection), completionHandler = WTF::move(completionHandler)](Vector<String>&& paths) mutable {
        RefPtr dataStore = process->websiteDataStore();
        if (paths.isEmpty() || !dataStore)
            return completionHandler({ });
        auto granted = paths;
        protect(dataStore->networkProcess())->sendWithAsyncReply(Messages::NetworkProcess::AllowFilesAccessFromWebProcess(process->coreProcessIdentifier(), WTF::move(granted)), [paths = WTF::move(paths), completionHandler = WTF::move(completionHandler)] mutable {
            completionHandler(WTF::move(paths));
        });
    }, Clipboard::ReadMode::Asynchronous);"""))
edit(ui + "WebPageProxy.cpp", "15b346cf9d816536fd59392d4d97ae40bd244b4c09c2a6d26c45234eed5bdca0",
     ("""    if (url.protocolIsFile())
        protect(legacyMainFrameProcess())->assumeReadAccessToBaseURL(*this, url.string(), [] { });
    else if (!dragData.fileNames().isEmpty())
        protect(protect(websiteDataStore())->networkProcess())->sendWithAsyncReply(Messages::NetworkProcess::AllowFilesAccessFromWebProcess(siteIsolatedProcess().coreProcessIdentifier(), dragData.fileNames()), [] { });

    performDragControllerAction(DragControllerAction::PerformDragOperation, dragData);
#elif""", """    auto files = dragData.asFilenames();
    if (url.protocolIsFile() && (files.isEmpty() || currentDragHandlingMethod() == DragHandlingMethod::PageLoad))
        protect(legacyMainFrameProcess())->assumeReadAccessToBaseURL(*this, url.string(), [] { });
    if (files.isEmpty()) {
        performDragControllerAction(DragControllerAction::PerformDragOperation, dragData);
        return;
    }
    // The drop's own data is gone once it has ended, so the last one is kept.
    static NeverDestroyed<std::unique_ptr<SelectionData>> dropped;
    dropped.get() = makeUnique<SelectionData>(*dragData.platformData());
    protect(protect(websiteDataStore())->networkProcess())->sendWithAsyncReply(Messages::NetworkProcess::AllowFilesAccessFromWebProcess(siteIsolatedProcess().coreProcessIdentifier(), WTF::move(files)), [weakThis = WeakPtr { *this }, data = dropped.get().get(), client = dragData.clientPosition(), global = dragData.globalPosition(), mask = dragData.draggingSourceOperationMask(), flags = dragData.flags()] {
        RefPtr protectedThis = weakThis.get();
        if (!protectedThis || data != dropped.get().get())
            return;
        DragData later(data, client, global, mask, flags);
        protectedThis->performDragControllerAction(DragControllerAction::PerformDragOperation, later);
    });
#elif"""))

# A burst of wheel notches used to leave as much as 200 ms of animation
# outstanding. Worse, an opposite notch was added to that old destination
# even when it was still several notches ahead of the visible page. Keep
# native easing and the full step, but turn from the position on screen.
# Precise touchpad motion, momentum, keyboard and scripted scrolling keep
# their own timing. A snapped page gets more time to cover its distance.
platform = "WebCore/platform/"
edit(platform + "ScrollAnimationSmooth.h", "45efe025364e76bbfe32c212810213f92db094c89f75dc9da00c37099e15971c",
     ("    bool retargetActiveAnimation(const FloatPoint& newOffset) final;",
      "    bool retargetActiveAnimation(const FloatPoint& newOffset) final;\n    void followWheel(bool snapping);"))
edit(platform + "ScrollAnimationSmooth.cpp", "cfc422c95770001b1c2e6296419f67610ae8dcacf07683ab7a659dad1f74efe6",
     ("void ScrollAnimationSmooth::updateScrollExtents()", """void ScrollAnimationSmooth::followWheel(bool snapping)
{
    m_duration = std::min(m_duration, snapping ? 110_ms : 48_ms);
    downcast<CubicBezierTimingFunction>(*m_timingFunction).setTimingFunctionPreset(CubicBezierTimingFunction::TimingFunctionPreset::EaseOut);
}

void ScrollAnimationSmooth::updateScrollExtents()"""))
edit(platform + "ScrollingEffectsController.cpp", "2e3c9b34e30a07af0b1c61e3dedd0d0f82a9a13ebc4764608390bddeaf0fc4c6",
     ("""        if (!retargetAnimatedScrollBy({ deltaX, deltaY }))
            startAnimatedScrollToDestination(scrollOffset, scrollOffset + FloatSize { deltaX, deltaY });""",
      """        bool followsWheel = !wheelEvent.hasPreciseScrollingDeltas() && wheelEvent.granularity() == PlatformWheelEventGranularity::ScrollByPixelWheelEvent;
        if (followsWheel && !usesScrollSnap() && is<ScrollAnimationSmooth>(m_currentAnimation.get()) && m_currentAnimation->isActive()) {
            if (auto target = m_currentAnimation->destinationOffset()) {
                auto remaining = *target - scrollOffset;
                if (remaining.width() * deltaX < 0 || remaining.height() * deltaY < 0)
                    stopAnimatedScroll();
            }
        }
        if (!retargetAnimatedScrollBy({ deltaX, deltaY }))
            startAnimatedScrollToDestination(scrollOffset, scrollOffset + FloatSize { deltaX, deltaY });
        if (followsWheel && is<ScrollAnimationSmooth>(m_currentAnimation.get()) && m_currentAnimation->isActive())
            downcast<ScrollAnimationSmooth>(*m_currentAnimation).followWheel(usesScrollSnap());"""))

# When many scripts finish loading together, WebKit used to run the whole
# list in one timer, without a chance for a press, a wheel event or a paint.
# Yield only between scripts. Keep the two queues separate: a newly arrived
# in-order script must not get ahead of the ones already ready to run.
edit("WebCore/dom/ScriptRunner.cpp", "2174f4c91a9f0d522e26d39b899f3e3fabdb8b9bc4a0172a0dcf2912094efa7a",
     ("    while (!m_scriptsToExecuteInOrder.isEmpty() && Ref { m_scriptsToExecuteInOrder.first() }->isLoaded())",
      """    size_t asyncCount = scripts.size();
    while (!m_scriptsToExecuteInOrder.isEmpty() && Ref { m_scriptsToExecuteInOrder.first() }->isLoaded())"""),
     ("""    for (Ref script : scripts) {
        ASSERT(script->needsLoading());
        script->element().executePendingScript(script);
        document->decrementLoadEventDelayCount();
    }""", """    auto deadline = MonotonicTime::now() + 6_ms;
    size_t done = 0;
    while (done < scripts.size()) {
        Ref script = scripts[done++];
        ASSERT(script->needsLoading());
        script->element().executePendingScript(script);
        document->decrementLoadEventDelayCount();
        if (done == scripts.size() || MonotonicTime::now() < deadline || !document->frame() || document->activeDOMObjectsAreStopped())
            continue;

        while (scripts.size() > std::max(done, asyncCount))
            m_scriptsToExecuteInOrder.prepend(scripts.takeLast());
        if (done < asyncCount) {
            scripts.removeAt(0, done);
            scripts.appendVector(WTF::move(m_scriptsToExecuteSoon));
            scripts.swap(m_scriptsToExecuteSoon);
        }
        if (!document->activeDOMObjectsAreSuspended())
            resume();
        break;
    }"""))

# The bar meant to fade for a moment, but the time until it starts was counted
# twice. Every small move over a long page kept the window drawing for 4 s.
edit("WebCore/platform/generic/ScrollbarsControllerGeneric.cpp", "d3a2b6bcb215bed692a616ea73df8447ad2a8ed6db1d2a8b96bdb7d8193cbd70",
     (" + overflowScrollbarsAnimationDuration + overflowScrollbarsAnimationHideDelay;", " + overflowScrollbarsAnimationDuration;"))

# A page may connect to another site while the button goes down on a link. At the click the engine connected once more, and
# the next page took that one, although the first was ready sooner.
network = "WebKit/NetworkProcess/"
changes[source / network / "IchorPreconnect.h"] = (here / "preconnect.h").read_bytes()
edit(network + "NetworkConnectionToWebProcess.cpp", "acde7944bcffd3c098f1094dbeb54964be61c045eb6658721c05e3d826cb92a0",
     ('#include "NetworkConnectionToWebProcess.h"\n', '#include "NetworkConnectionToWebProcess.h"\n#include "IchorPreconnect.h"\n'),
     ("""    CheckedPtr session = networkSession();
    if (session && session->allowsServerPreconnect()) {
        NetworkLoadParameters parameters;
        parameters.webPageProxyID = preconnectRequest""", """    CheckedPtr session = networkSession();
    if (session && session->allowsServerPreconnect()) {
        if (IchorPreconnect::underWay(m_sessionID, preconnectRequest.request)) {
            completionHandler({ });
            return;
        }
        NetworkLoadParameters parameters;
        parameters.webPageProxyID = preconnectRequest"""))
edit(network + "NetworkProcess.cpp", "82c5ea8627ed8128df2dc73c193a0f3de57c4fad2e4e91b5afbaf50cd09e3b54",
     ('#include "NetworkProcess.h"\n', '#include "NetworkProcess.h"\n#include "IchorPreconnect.h"\n'),
     ("""    CheckedPtr session = networkSession(sessionID);
    if (!session)
        return;

    NetworkLoadParameters parameters;
    parameters.request = WTF::move(request);""", """    CheckedPtr session = networkSession(sessionID);
    if (!session || IchorPreconnect::underWay(sessionID, request))
        return;

    NetworkLoadParameters parameters;
    parameters.request = WTF::move(request);"""))

# A process for the next site is kept ready, but only after the first change of site, which was twice as slow as all others.
edit("WebKit/UIProcess/API/APIProcessPoolConfiguration.h", "70e920c39f52860cd28491252e643f86a6e1e8ce638844bdd90c4e9356138cad",
     ("bool m_clientWouldBenefitFromAutomaticProcessPrewarming { false };", "bool m_clientWouldBenefitFromAutomaticProcessPrewarming { true };"))

# The process of a closed page waits for the next visit to the same site, with everything the page had in memory. Five minutes
# of that is a closed tab that frees nothing. Ten seconds are enough for a sign-in that goes back and forth between two sites.
edit("WebKit/UIProcess/WebProcessCache.cpp", "01b809015151d45b5ec5e5b9b05a334e25fa7dad2dc5f1dfafabe3a36cd60509",
     ("Seconds WebProcessCache::cachedProcessLifetime { 5_min };", "Seconds WebProcessCache::cachedProcessLifetime { 10_s };"))

# One site without its scripts. The engine can do that for each visit, and then also shows what a page keeps for readers without
# them, but GTK programs had no way to say it. Only the page itself decides, not what it embeds.
edit("WebKit/UIProcess/API/glib/WebKitWebsitePolicies.cpp", "f2f04e66fc64043850a006f3b05500be85b8bd69174857fd1223b1b5f30caa96",
     ("    PROP_CUSTOM_USER_AGENT,\n};", "    PROP_CUSTOM_USER_AGENT,\n    PROP_ICHOR_SCRIPTS,\n};"),
     ("""        g_value_set_string(value, webkit_website_policies_get_custom_user_agent(policies));
        break;
""", """        g_value_set_string(value, webkit_website_policies_get_custom_user_agent(policies));
        break;
    case PROP_ICHOR_SCRIPTS:
        g_value_set_boolean(value, policies->priv->websitePolicies->allowsContentJavaScript() == WebCore::AllowsContentJavaScript::Yes);
        break;
"""),
     ("""            policies->priv->websitePolicies->setCustomUserAgent(String::fromUTF8(customUserAgent));
        break;
""", """            policies->priv->websitePolicies->setCustomUserAgent(String::fromUTF8(customUserAgent));
        break;
    case PROP_ICHOR_SCRIPTS:
        policies->priv->websitePolicies->setAllowsContentJavaScript(g_value_get_boolean(value) ? WebCore::AllowsContentJavaScript::Yes : WebCore::AllowsContentJavaScript::No);
        break;
"""),
     ("""            "custom-user-agent",
            nullptr, nullptr,
            nullptr,
            static_cast<GParamFlags>(WEBKIT_PARAM_READWRITE | G_PARAM_CONSTRUCT_ONLY)));
""", """            "custom-user-agent",
            nullptr, nullptr,
            nullptr,
            static_cast<GParamFlags>(WEBKIT_PARAM_READWRITE | G_PARAM_CONSTRUCT_ONLY)));

    g_object_class_install_property(
        gObjectClass,
        PROP_ICHOR_SCRIPTS,
        g_param_spec_boolean(
            "ichor-scripts",
            nullptr, nullptr,
            TRUE,
            static_cast<GParamFlags>(WEBKIT_PARAM_READWRITE | G_PARAM_CONSTRUCT_ONLY)));
"""))
edit("WebKit/WebProcess/WebPage/WebFrame.cpp", "012dea38695b1e7729412201e470699f13ba39e35b0f1dd2030ed2ca44d93b8d",
     ("""        if (page())
            page()->setAllowsContentJavaScriptFromMostRecentNavigation(""", """        if (page() && isMainFrame())
            page()->setAllowsContentJavaScriptFromMostRecentNavigation("""))
edit("WebCore/bindings/js/ScriptController.cpp", "4b01fdd90cd79b397b63fef91f2c44545222a6bdf11925557fdd78d6bcdb33ba",
     ("""    if (!frame->page())
        return;

    JSDOMGlobalObject* globalObject = jsWindowProxy(mainThreadNormalWorldSingleton()).window();""", """    if (!frame->page() || !ownerDocument->allowsContentJavaScript())
        return;

    JSDOMGlobalObject* globalObject = jsWindowProxy(mainThreadNormalWorldSingleton()).window();"""))

# The back button shows a page at once when the engine still has it. It kept two, for all tabs together, whatever the computer.
edit("WebKit/Shared/CacheModel.cpp", "dc7f77d5dacfe4836cc2612f78cb33b7ba13bfd1aa5ed512a15512ac60152a5d",
     ("""    case CacheModel::PrimaryWebBrowser: {
        // back/forward cache capacity (in pages)
        if (memorySize >= 512)""", """    case CacheModel::PrimaryWebBrowser: {
        // back/forward cache capacity (in pages)
        if (memorySize >= 12288)
            backForwardCacheCapacity = 8;
        else if (memorySize >= 6144)
            backForwardCacheCapacity = 5;
        else if (memorySize >= 512)"""))

# Such a page waits in the process it had, if the next one was on another site. After ten seconds its memory goes into compressed
# swap, like that of a tab behind the others, so eight of them take about as much as two did. See blocker/squeeze.h.
for name in ("squeeze", "swap"):
    changes[source / "WebKit/WebProcess/WebPage" / f"Ichor{name.title()}.h"] = (here.parent / "blocker" / f"{name}.h").read_bytes()
edit("WebKit/WebProcess/WebPage/WebPage.cpp", "93cbc93699a721da8845a0d8ea3ca10c26a220c4b51ab2f0d970967948171aab",
     ('#include "WebPage.h"\n', '#include "WebPage.h"\n#include "IchorSqueeze.h"\n#include "IchorSwap.h"\n'),
     ("    WebProcess::singleton().sendPrewarmInformation(m_mainFrame->url());\n\n    suspendForProcessSwap(WTF::move(completionHandler));",
      """    WebProcess::singleton().sendPrewarmInformation(m_mainFrame->url());

    RunLoop::mainSingleton().dispatchAfter(10_s, [weakThis = WeakPtr { *this }] {
        RefPtr waits = weakThis.get();
        if (!waits || !waits->isSuspended() || !swap_is_memory(TRUE))
            return;
        bool inSight = false;
        Page::forEachPage([&](auto& page) {
            // One that waits is never told that nobody sees it.
            RefPtr owner = WebPage::fromCorePage(page);
            inSight |= page.isVisible() && !(owner && owner->isSuspended());
        });
        if (!inSight)
            start_squeeze();
    });

    // The place on the page is written down 300 ms after the last scroll. Who scrolls and follows a link at once
    // found the top of the page again on coming back.
    if (RefPtr frame = m_mainFrame->coreLocalFrame())
        frame->loader().history().saveDocumentAndScrollState();

    suspendForProcessSwap(WTF::move(completionHandler));"""))

# What a page writes down while it is being set aside, its place and what was typed, was thrown away.
edit("WebKit/UIProcess/SuspendedPageProxy.cpp", "00289c9de23921ce26e36453f6cbc5b7b54c857897289a8697070dc65a3c8551",
     ("""&SuspendedPageProxy::didDestroyNavigation);
        return;
    }
""", """&SuspendedPageProxy::didDestroyNavigation);
        return;
    }

    if (m_suspensionState == SuspensionState::Suspending && decoder.messageName() == Messages::WebBackForwardList::BackForwardUpdateItem::name()) {
        if (RefPtr page = m_page.get())
            protect(page->backForwardList())->didReceiveMessage(connection, decoder);
        return;
    }
"""))

for path, data in changes.items():
    write(path, data)
