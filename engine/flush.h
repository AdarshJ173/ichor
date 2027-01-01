// A jump inside a video that still loads could stop its page for good. The main thread empties the pipeline and waits for
// GStreamer's queue thread. That one may be parked where playsink holds the first track until the other one is there, and
// the other one only comes through the main thread. Emptying usually wakes it, but not if the two were linked just behind it.
// So look after a moment whether it still hangs, and empty the place where it is parked as well.
#pragma once

#include <gst/gst.h>
#include <wtf/Lock.h>
#include <wtf/NeverDestroyed.h>
#include <wtf/ThreadSafeRefCounted.h>
#include <wtf/WorkQueue.h>
#include <wtf/glib/GRefPtr.h>

namespace WebCore {

class IchorFlush final : public ThreadSafeRefCounted<IchorFlush> {
public:
    // playsink calls its entrances video_sink and audio_sink. Subtitles go another way and have no name here.
    static Ref<IchorFlush> start(GstElement* source, const char* kind)
    {
        Ref flush = adoptRef(*new IchorFlush(source, kind));
        if (kind)
            flush->lookLater();
        return flush;
    }

    // Once this returns nothing more is emptied, so what follows may fill the pipeline again.
    void finish()
    {
        Locker locker { m_lock };
        m_isDone = true;
        m_source = nullptr;
    }

private:
    IchorFlush(GstElement* source, const char* kind)
        : m_source(source)
        , m_kind(kind)
    {
    }

    void lookLater()
    {
        static LazyNeverDestroyed<Ref<WorkQueue>> queue;
        static std::once_flag once;
        std::call_once(once, [] { queue.construct(WorkQueue::create("IchorFlush"_s)); });
        queue.get()->dispatchAfter(30_ms, [protectedThis = Ref { *this }] { protectedThis->look(); });
    }

    void look()
    {
        {
            Locker locker { m_lock };
            if (m_isDone)
                return;
            wake();
        }
        lookLater();
    }

    void wake() WTF_REQUIRES_LOCK(m_lock)
    {
        GRefPtr<GstObject> top = GST_OBJECT_CAST(m_source.get());
        while (GRefPtr<GstObject> parent = adoptGRef(gst_object_get_parent(top.get())))
            top = WTF::move(parent);
        if (!GST_IS_BIN(top.get()))
            return;
        GRefPtr playsink = adoptGRef(gst_bin_get_by_name(GST_BIN_CAST(top.get()), "playsink"));
        if (!playsink)
            return;
        gst_element_foreach_sink_pad(playsink.get(), [](GstElement*, GstPad* pad, gpointer data) -> gboolean {
            if (!GST_IS_GHOST_PAD(pad) || !g_str_has_prefix(GST_PAD_NAME(pad), static_cast<const char*>(data)))
                return TRUE;
            GRefPtr<GstPad> inner = adoptGRef(GST_PAD_CAST(gst_proxy_pad_get_internal(GST_PROXY_PAD(pad))));
            if (inner && gst_pad_is_blocking(inner.get()))
                gst_pad_send_event(pad, gst_event_new_flush_start());
            return TRUE;
        }, const_cast<char*>(m_kind));
    }

    Lock m_lock;
    bool m_isDone WTF_GUARDED_BY_LOCK(m_lock) { false };
    GRefPtr<GstElement> m_source WTF_GUARDED_BY_LOCK(m_lock);
    const char* const m_kind;
};

} // namespace WebCore
