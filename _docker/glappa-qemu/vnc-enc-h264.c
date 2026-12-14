/*
 * vnc-enc-h264.c - Bilder als H.264-Video ueber VNC, fuer die schnellen VMs auf glappa.de (term/turbo.js).
 *
 * Bewegt sich viel auf einmal (Video, Spiel, Scrollen), schafft es kein Verfahren, jedes Bild einzeln verlustfrei zu
 * schicken. Dann gibt es stattdessen ein Video: auf NVIDIA-Karten von der Karte kodiert (NVENC), sonst vom Prozessor
 * (x264). Steht das Bild wieder still, kommt es einmal ganz verlustfrei hinterher (vnc.c, vnc_h264_lohnt).
 *
 * Ein Rechteck mit der Kodierung 50: 32 Bit Laenge, 32 Bit Schalter (1: hier faengt ein neues Video an, Laenge 0: das
 * Video ist zu Ende, das Bild darunter gilt wieder), dann ein Bild als H.264 (Annex B). Es gehoert zu QEMU und steht wie
 * dieses unter der GPL, Version 2 oder spaeter.
 */
#include "qemu/osdep.h"
#include "qemu/bswap.h"
#include "qemu/error-report.h"
#include "vnc.h"
#include <libavcodec/avcodec.h>
#include <libavutil/opt.h>
#include <libswscale/swscale.h>

struct VncH264 {
    AVCodecContext *ctx;
    AVFrame *bild;
    AVPacket *paket;
    struct SwsContext *sws;
    int b, h;
    bool neu, geht_nicht;
};

/* Bilder je Sekunde, hoechstens: so viele wie der Monitor, der zusieht */
int vnc_glappa_hz(void)
{
    static int hz;

    if (!hz) {
        const char *s = getenv("GLAPPA_HZ");

        hz = s ? MIN(MAX(atoi(s), 30), 500) : 60;
    }
    return hz;
}

static void zu(VncH264 *e)
{
    avcodec_free_context(&e->ctx);
    av_frame_free(&e->bild);
    av_packet_free(&e->paket);
    sws_freeContext(e->sws);
    e->sws = NULL;
}

void vnc_h264_free(VncH264 **e)
{
    if (*e) {
        zu(*e);
        g_clear_pointer(e, g_free);
    }
}

/* false: auf diesem Rechner kodiert niemand H.264, dann bleibt es bei einzelnen Bildern */
bool vnc_h264_geht(VncWorker *worker)
{
    return !worker->h264 || !worker->h264->geht_nicht;
}

static bool auf(VncH264 *e, const char *name, int b, int h)
{
    const AVCodec *codec = avcodec_find_encoder_by_name(name);
    bool nvenc = !strcmp(name, "h264_nvenc");

    if (!codec) {
        return false;
    }
    e->ctx = avcodec_alloc_context3(codec);
    e->ctx->width = b;
    e->ctx->height = h;
    e->ctx->time_base = (AVRational) { 1, vnc_glappa_hz() };
    e->ctx->framerate = (AVRational) { vnc_glappa_hz(), 1 };
    e->ctx->gop_size = 1 << 20;             /* nur das erste Bild ist vollstaendig, es geht ja keins verloren */
    e->ctx->max_b_frames = 0;
    if (nvenc) {                            /* nimmt RGB, umrechnen tut die Karte */
        e->ctx->pix_fmt = AV_PIX_FMT_BGR0;
        av_opt_set(e->ctx->priv_data, "preset", "p1", 0);
        av_opt_set(e->ctx->priv_data, "tune", "ull", 0);
        av_opt_set(e->ctx->priv_data, "rc", "constqp", 0);
        av_opt_set_int(e->ctx->priv_data, "qp", 21, 0);
        av_opt_set_int(e->ctx->priv_data, "delay", 0, 0);
        av_opt_set_int(e->ctx->priv_data, "zerolatency", 1, 0);
        av_opt_set_int(e->ctx->priv_data, "surfaces", 2, 0);
    } else {
        e->ctx->pix_fmt = AV_PIX_FMT_YUV420P;
        e->ctx->colorspace = AVCOL_SPC_BT470BG;
        e->ctx->color_range = AVCOL_RANGE_MPEG;
        e->ctx->thread_count = MIN(8, MAX(1, g_get_num_processors() / 2));
        e->ctx->thread_type = FF_THREAD_SLICE;
        av_opt_set(e->ctx->priv_data, "preset", "ultrafast", 0);
        av_opt_set(e->ctx->priv_data, "tune", "zerolatency", 0);
        av_opt_set(e->ctx->priv_data, "crf", "20", 0);
        e->sws = sws_getContext(b, h, AV_PIX_FMT_BGR0, b, h, AV_PIX_FMT_YUV420P, SWS_POINT, NULL, NULL, NULL);
    }
    if (avcodec_open2(e->ctx, codec, NULL) < 0) {
        zu(e);
        return false;
    }
    e->paket = av_packet_alloc();
    e->bild = av_frame_alloc();
    e->bild->format = e->ctx->pix_fmt;
    e->bild->width = b;
    e->bild->height = h;
    if (!nvenc) {
        av_frame_get_buffer(e->bild, 0);
    }
    info_report("vnc: Video mit %s, %d x %d, bis %d Hz", name, b, h, vnc_glappa_hz());
    return true;
}

/* Das Video ist zu Ende: die Seite blendet es aus, sobald alles davor gezeichnet ist */
int vnc_h264_ende(VncState *vs)
{
    vnc_framebuffer_update(vs, 0, 0, 0, 0, VNC_ENCODING_H264);
    vnc_write_u32(vs, 0);
    vnc_write_u32(vs, 0);
    return 1;
}

/* Das ganze Bild (vd->server) als naechstes Videobild. anfang: ein neues Video. -1: geht nicht */
int vnc_h264_send(VncState *vs, VncWorker *worker, bool anfang)
{
    VncDisplay *vd = vs->vd;
    VncH264 *e = worker->h264;
    uint8_t *daten = (uint8_t *)pixman_image_get_data(vd->server);
    int schritt = pixman_image_get_stride(vd->server);
    int b = pixman_image_get_width(vd->server) & ~1, h = pixman_image_get_height(vd->server) & ~1;
    size_t wo;

    if (!e) {
        e = worker->h264 = g_new0(VncH264, 1);
    }
    if (e->geht_nicht) {
        return -1;
    }
    if (!e->ctx || e->b != b || e->h != h) {
        zu(e);
        if (!auf(e, "h264_nvenc", b, h) && !auf(e, "libx264", b, h)) {
            warn_report("vnc: kein H.264 verfuegbar");
            e->geht_nicht = true;
            return -1;
        }
        e->b = b;
        e->h = h;
        anfang = true;
    }
    if (e->sws) {
        const uint8_t *von[] = { daten };

        av_frame_make_writable(e->bild);
        sws_scale(e->sws, von, &schritt, 0, h, e->bild->data, e->bild->linesize);
    } else {
        e->bild->data[0] = daten;
        e->bild->linesize[0] = schritt;
    }
    e->bild->pts++;
    e->bild->pict_type = anfang ? AV_PICTURE_TYPE_I : AV_PICTURE_TYPE_NONE;
    e->bild->flags = anfang ? AV_FRAME_FLAG_KEY : 0;
    if (avcodec_send_frame(e->ctx, e->bild) < 0) {
        return -1;
    }
    vnc_framebuffer_update(vs, 0, 0, b, h, VNC_ENCODING_H264);
    wo = vs->output.offset;
    vnc_write_u32(vs, 0);
    vnc_write_u32(vs, anfang ? 1 : 0);
    while (avcodec_receive_packet(e->ctx, e->paket) >= 0) {
        vnc_write(vs, e->paket->data, e->paket->size);
        av_packet_unref(e->paket);
    }
    stl_be_p(vs->output.buffer + wo, vs->output.offset - wo - 8);
    return 1;
}
