/* Host test of the stack merge (z8merge/src: pixel shift + mean / median of a series): the card scan, the grouping
   and the jobs run against a directory tree standing for the cards (<root>/A/DCIM/...), through a POSIX psm_platform.

   usage: host_job <root> make <source.nef> <folder> <first number> <count> <first shutter count> <seed> [seconds step]
          host_job <root> list              (scan both cards, print every group: kind, first file, count, status)
          host_job <root> run               (scan, merge every unmerged pixel-shift group and series mean = "select all")
          host_job <root> runmed            (scan, merge every unmerged series by median)
          host_job <root> check <output> <input>...   (decode with nef.c, compare the output with the rounded mean)
          host_job <root> checkmed <output> <input>... (same against the median)
          host_job <root> runramp <ramp>    (scan, merge every unmerged series by weighted mean with that ramp)
          host_job <root> checkramp <ramp> <output> <input>... (same against the rounded weighted mean)
          host_job <root> cycle             (scan, check the page's OK cycle on a weighted-mean row and the targets)
          host_job . weights                (every ramp's integer weights for 2..256 frames against a double reference)
          <ramp> = <up|down|both>-<linear|smooth|exp> (k1 names up, down, both = linear) */
#include <math.h>
#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "job.c"
#include "io_pipe.c"
#include "group.c"
#include "browser.c"
#include "nefx.c"
#include "nef.c"
#include "psm.c"
#include "af_window.c"
#include "lexp_enc.c"
#include "lexp_job.c"

/* pixel-shift AF kernel: AArch64 only (the camera's reviewed binary); the host test merges no pixel-shift group */
void ps8_af_one_batch(const uint16_t *f, uint16_t *o, uint32_t n) { (void)f; (void)o; (void)n; fprintf(stderr, "AF kernel called on the host\n"); abort(); }
/* the firmware build has these in browser.c / thumbnail.c (not needed by the job) */
static const char *root;
static FILE *files[64];

static void host_path(const char *path, char *out)
{
    /* "A:\DCIM\100NCZ_8\X.NEF" -> <root>/A/DCIM/100NCZ_8/X.NEF */
    size_t n = (size_t)sprintf(out, "%s/%c", root, path[0]);
    for (const char *c = path + 2; *c; ++c)
        out[n++] = *c == '\\' ? '/' : *c;
    out[n] = 0;
    if (n && out[n - 1] == '/') out[n - 1] = 0;
}
static void *h_alloc(void *c, uint32_t n) { (void)c; const char *l = getenv("H_ALLOC_LIMIT"); if (l && n > (uint32_t)atoi(l)) return 0; return malloc(n); }
static void h_free(void *c, void *p) { (void)c; free(p); }
static int slot(FILE *f) { for (int i = 0; i < 64; ++i) if (!files[i]) { files[i] = f; return i; } fclose(f); return -1; }
static int h_open(void *c, const char *path, uint32_t *size)
{
    (void)c; char hp[512]; host_path(path, hp);
    FILE *f = fopen(hp, "rb"); if (!f) return -1;
    fseek(f, 0, SEEK_END); *size = (uint32_t)ftell(f); return slot(f);
}
static int h_read(void *c, int fd, uint32_t off, void *out, uint32_t n)
{ (void)c; return fseek(files[fd], off, SEEK_SET) || fread(out, 1, n, files[fd]) != n; }
static int h_create(void *c, const char *path)
{ (void)c; char hp[512]; host_path(path, hp); FILE *f = fopen(hp, "w+b"); return f ? slot(f) : -1; }
static int h_write(void *c, int fd, uint32_t off, const void *d, uint32_t n)
{ (void)c; return fseek(files[fd], off, SEEK_SET) || fwrite(d, 1, n, files[fd]) != n; }
static int h_close(void *c, int fd) { (void)c; int r = fclose(files[fd]); files[fd] = 0; return r; }
static int h_exists(void *c, const char *path) { (void)c; char hp[512]; host_path(path, hp); return access(hp, F_OK) == 0; }
static int h_rename(void *c, const char *a, const char *b)
{ (void)c; char x[512], y[512]; host_path(a, x); host_path(b, y); return rename(x, y); }
static int h_remove(void *c, const char *path) { (void)c; char hp[512]; host_path(path, hp); return unlink(hp); }
static int h_cancelled(void *c) { (void)c; return 0; }
static int h_list(void *c, const char *path, uint32_t attrs, psm_list_fn fn, void *ctx)
{
    (void)c; (void)attrs; char hp[512]; host_path(path, hp);
    DIR *d = opendir(hp); if (!d) return 1;
    struct dirent *e;
    while ((e = readdir(d))) {
        if (e->d_name[0] == '.') continue;
        char full[1024]; struct stat st; snprintf(full, sizeof full, "%s/%s", hp, e->d_name);
        if (stat(full, &st)) continue;
        if (fn(ctx, e->d_name, (uint64_t)st.st_size, S_ISDIR(st.st_mode) ? 16u : 32u)) break;
    }
    closedir(d); return 0;
}
static uint32_t last_percent = 101;
static void h_progress(void *c, uint32_t done, uint32_t total)
{ (void)c; uint32_t p = total ? 100u * done / total : 0; if (p / 25 != last_percent / 25) { printf("  progress %u%%\n", p); last_percent = p; } }
static void h_group(void *c, uint32_t i, uint32_t n, const char *where, const char *frame)
{ (void)c; printf("group %u/%u %s %s\n", i, n, where, frame); last_percent = 101; }

/* ---- making test frames from a real NEF: noisy copies with consecutive shutter counts ---- */
static uint32_t hash(uint32_t x) { x ^= x >> 16; x *= 0x7feb352dU; x ^= x >> 15; x *= 0x846ca68bU; x ^= x >> 16; return x; }
static FILE *mk_out; static uint32_t mk_pos;
static int mk_sink(void *c, const uint8_t *d, uint32_t n) { (void)c; fwrite(d, 1, n, mk_out); mk_pos += n; return 0; }
static FILE *src_file;
static int src_read(void *c, uint32_t off, void *out, uint32_t n) { (void)c; return fseek(src_file, off, SEEK_SET) || fread(out, 1, n, src_file) != n; }

/* makernote tag position (value field) in the file, or 0 */
static uint32_t maker_tag(const uint8_t *f, uint32_t size, uint16_t want)
{
    uint32_t ifd = *(const uint32_t *)(f + 4), exif = 0;
    uint16_t n = *(const uint16_t *)(f + ifd);
    for (uint32_t i = 0; i < n; ++i) if (*(const uint16_t *)(f + ifd + 2 + 12 * i) == 0x8769) exif = *(const uint32_t *)(f + ifd + 2 + 12 * i + 8);
    n = *(const uint16_t *)(f + exif);
    for (uint32_t i = 0; i < n; ++i) {
        const uint8_t *e = f + exif + 2 + 12 * i;
        if (*(const uint16_t *)e != 0x927c) continue;
        uint32_t at = *(const uint32_t *)(e + 8), base = at + 10, mifd = base + *(const uint32_t *)(f + at + 14);
        uint16_t m = *(const uint16_t *)(f + mifd);
        for (uint32_t k = 0; k < m; ++k) {
            const uint8_t *me = f + mifd + 2 + 12 * k;
            if (*(const uint16_t *)me == want) {
                uint32_t type = *(const uint16_t *)(me + 2), count = *(const uint32_t *)(me + 4);
                uint32_t bytes = count * (type == 4 ? 4u : type == 3 ? 2u : 1u);
                return bytes <= 4 ? (uint32_t)(me + 8 - f) : base + *(const uint32_t *)(me + 8);
            }
        }
    }
    (void)size; return 0;
}
static uint32_t exif_tag(const uint8_t *f, uint16_t want)
{
    uint32_t ifd = *(const uint32_t *)(f + 4), exif = 0;
    uint16_t n = *(const uint16_t *)(f + ifd);
    for (uint32_t i = 0; i < n; ++i) if (*(const uint16_t *)(f + ifd + 2 + 12 * i) == 0x8769) exif = *(const uint32_t *)(f + ifd + 2 + 12 * i + 8);
    n = *(const uint16_t *)(f + exif);
    for (uint32_t i = 0; i < n; ++i) if (*(const uint16_t *)(f + exif + 2 + 12 * i) == want) return *(const uint32_t *)(f + exif + 2 + 12 * i + 8);
    return 0;
}

static int make(int argc, char **argv)
{
    if (argc < 9) return 2;
    const char *source = argv[3], *folder = argv[4];
    uint32_t number = (uint32_t)atoi(argv[5]), count = (uint32_t)atoi(argv[6]), shutter = (uint32_t)atoi(argv[7]);
    uint32_t seed = (uint32_t)atoi(argv[8]), step = argc > 9 ? (uint32_t)atoi(argv[9]) : 1;
    src_file = fopen(source, "rb"); fseek(src_file, 0, SEEK_END); uint32_t size = (uint32_t)ftell(src_file);
    uint8_t *whole = malloc(size); fseek(src_file, 0, SEEK_SET); fread(whole, 1, size, src_file);
    static int32_t fast[1u << PSM_FAST_BITS]; psm_nef_fast_table(fast);
    psm_nef n; uint32_t count_at = 0;
    uint32_t shutter_at = maker_tag(whole, size, 0xa7), time_at = exif_tag(whole, 0x9003);
    if (!shutter_at || !time_at) { printf("no shutter count / time tag\n"); return 1; }
    for (uint32_t k = 0; k < count; ++k) {
        memset(&n, 0, sizeof n); n.cache = aligned_alloc(64, 1 << 18); n.cache_size = 1 << 18; n.fast = fast;
        psm_file file = {src_read, 0, size};
        if (psm_nef_open(&n, &file) || lexp_strip_count_at(&n, &count_at)) { printf("source NEF refused\n"); return 1; }
        char path[1024]; snprintf(path, sizeof path, "%s/%s/DSC_%04u.NEF", root, folder, number + k);
        mk_out = fopen(path, "wb"); mk_pos = 0;
        uint8_t *head = malloc(n.strip_offset); memcpy(head, whole, n.strip_offset);
        *(uint32_t *)(head + shutter_at) = shutter + k;
        /* DateTimeOriginal: 2026:11:16, 10:00:00 + 10 s per file number + step seconds per frame */
        uint32_t t = 36000 + number * 10 + k * step;
        char when[20]; snprintf(when, sizeof when, "2026:11:16 %02u:%02u:%02u", t / 3600 % 24, t / 60 % 60, t % 60);
        memcpy(head + time_at, when, 20);
        fwrite(head, 1, n.strip_offset, mk_out);
        uint16_t *row = malloc(2 * n.width); static uint8_t stage[1 << 16]; lexp_encoder e;
        lexp_enc_init(&e, n.width, n.seeds, stage, sizeof stage, mk_sink, 0);
        for (uint32_t r = 0; r < n.height; ++r) {
            psm_nef_row(&n, r, row, n.width);
            for (uint32_t x = 0; x < n.width; ++x) {
                int32_t v = row[x] + (int32_t)(hash(seed * 7919u + k * 104729u + r * 8280u + x) % 801u) - 400;
                if (k == 0 && x < 16 && r < 16) v = 16383;    /* a clipped corner in one frame only */
                row[x] = (uint16_t)(v < 0 ? 0 : v > 16383 ? 16383 : v);
            }
            lexp_enc_row(&e, row);
        }
        lexp_enc_finish(&e, 16);
        fseek(mk_out, count_at, SEEK_SET); fwrite(&mk_pos, 4, 1, mk_out); fclose(mk_out);
        printf("wrote %s strip %u\n", path, mk_pos);
        free(head); free(row); free(n.cache);
    }
    return 0;
}

/* fill <nef>: writes a 14-bit lossless test pattern (gradient + texture) as the raw strip of a synthetic container
   (mk_synthetic_nef.py) with the merge's encoder, then patches StripByteCounts. */
static int fill(const char *path)
{
    src_file = fopen(path, "r+b"); if (!src_file) return 1;
    fseek(src_file, 0, SEEK_END); uint32_t size = (uint32_t)ftell(src_file);
    static int32_t fast[1u << PSM_FAST_BITS]; psm_nef_fast_table(fast);
    psm_nef n; memset(&n, 0, sizeof n); n.cache = aligned_alloc(64, 1 << 18); n.cache_size = 1 << 18; n.fast = fast;
    psm_file file = {src_read, 0, size}; uint32_t count_at = 0;
    if (psm_nef_open(&n, &file) || lexp_strip_count_at(&n, &count_at)) { printf("container refused\n"); return 1; }
    fclose(src_file);
    if (truncate(path, n.strip_offset)) return 1;
    mk_out = fopen(path, "r+b"); fseek(mk_out, n.strip_offset, SEEK_SET); mk_pos = 0;
    uint16_t *row = malloc(2 * n.width); static uint8_t stage[1 << 16]; lexp_encoder e;
    lexp_enc_init(&e, n.width, n.seeds, stage, sizeof stage, mk_sink, 0);
    for (uint32_t r = 0; r < n.height; ++r) {
        for (uint32_t x = 0; x < n.width; ++x)
            row[x] = (uint16_t)(1008 + (x * 7 + r * 3) % 4000 + ((x ^ r) & 63) * 9);
        lexp_enc_row(&e, row);
    }
    lexp_enc_finish(&e, 16);
    fseek(mk_out, count_at, SEEK_SET); fwrite(&mk_pos, 4, 1, mk_out); fclose(mk_out);
    printf("filled %s: %ux%u strip %u bytes at %u\n", path, n.width, n.height, mk_pos, n.strip_offset);
    return 0;
}
static int cmp16(const void *a, const void *b) { return (int)*(const uint16_t *)a - (int)*(const uint16_t *)b; }
static int median_mode, ramp_mode;
/* written apart from lexp_weight on purpose: doubles, the formulas of group.h */
static uint32_t reference_weight(uint32_t code, uint32_t i, uint32_t n)
{
    if (code < 1 || code > 9) return 1;
    uint32_t direction = (code - 1) / 3, shape = (code - 1) % 3;
    double a, b;
    if (direction == 0) { a = i + 1; b = n; }
    else if (direction == 1) { a = n - i; b = n; }
    else { a = i + 1 <= n - i ? i + 1 : n - i; b = (n + 1) / 2; }
    if (shape == 0) return (uint32_t)a;
    double t = a / b, w = shape == 1 ? 256.0 * (3 * t * t - 2 * t * t * t) : 256.0 * exp(-4.0 * (1.0 - t));
    long r = lround(w);
    return r < 1 ? 1 : r > 256 ? 256 : (uint32_t)r;
}
static int use_firmware_weights;   /* checkramp: 1 = lexp_weight (only if `weights` reported differences) */
static uint32_t want_weight(uint32_t i, uint32_t n)
{
    if (!ramp_mode) return 1;
    return use_firmware_weights ? lexp_weight(ramp_mode, i, n) : reference_weight(ramp_mode, i, n);
}
static int ramp_of(const char *s)
{
    static const char *names[10] = {"", "up-linear", "up-smooth", "up-exp", "down-linear", "down-smooth", "down-exp",
                                    "both-linear", "both-smooth", "both-exp"};
    if (!strcmp(s, "up")) return 1;
    if (!strcmp(s, "down")) return 4;
    if (!strcmp(s, "both")) return 7;
    for (int c = 1; c <= 9; ++c) if (!strcmp(s, names[c])) return c;
    return 0;
}
static int weights_test(void)
{
    uint64_t compared = 0, differ = 0, per_code[10] = {0}; uint32_t worst = 0, first_code = 0, first_n = 0, first_i = 0;
    for (uint32_t code = 1; code <= 9; ++code)
        for (uint32_t n = 2; n <= 256; ++n) {
            uint32_t sum = 0;
            for (uint32_t i = 0; i < n; ++i) {
                uint32_t w = lexp_weight(code, i, n), r = reference_weight(code, i, n), d = w > r ? w - r : r - w;
                ++compared; sum += w;
                if (w < 1 || w > 256) { printf("weight %u out of range (code %u n %u i %u)\n", w, code, n, i); return 1; }
                if (d) { ++per_code[code]; if (!differ) { first_code = code; first_n = n; first_i = i; } ++differ; if (d > worst) worst = d; }
            }
            if (sum > 65536) { printf("sum %u > 65536\n", sum); return 1; }
        }
    printf("weights: %llu compared, %llu differ from the double reference (largest difference %u", (unsigned long long)compared,
           (unsigned long long)differ, worst);
    if (differ) printf(", first: code %u n %u i %u", first_code, first_n, first_i);
    printf(")\n  differences per code 1..9:");
    for (uint32_t code = 1; code <= 9; ++code) printf(" %llu", (unsigned long long)per_code[code]);
    printf("\n");
    for (uint32_t code = 1; code <= 9; ++code) {          /* a 20-frame profile per ramp, for the docs */
        printf("  code %u n=20:", code);
        for (uint32_t i = 0; i < 20; ++i) printf(" %u", lexp_weight(code, i, 20));
        printf("\n");
    }
    return worst > 1;
}
static int check(int argc, char **argv)
{
    uint32_t inputs = (uint32_t)(argc - 4);
    static int32_t fast[1u << PSM_FAST_BITS]; psm_nef_fast_table(fast);
    psm_nef *n = calloc(inputs + 1, sizeof *n);
    FILE **f = calloc(inputs + 1, sizeof *f);
    for (uint32_t i = 0; i <= inputs; ++i) {
        f[i] = fopen(argv[3 + i], "rb"); fseek(f[i], 0, SEEK_END);
        psm_file file = {0, f[i], (uint32_t)ftell(f[i])};
        file.read_at = (psm_read_at_fn)(void *)0;
        n[i].cache = aligned_alloc(64, 1 << 18); n[i].cache_size = 1 << 18; n[i].fast = fast;
        int fread_at(void *c, uint32_t off, void *out, uint32_t len);
        file.read_at = fread_at;
        if (psm_nef_open(&n[i], &file)) { printf("open %s refused\n", argv[3 + i]); return 1; }
    }
    uint16_t *row = malloc(2 * n[0].width), *mean = malloc(2 * n[0].width); uint32_t *sum = malloc(4 * n[0].width);
    uint64_t diff = 0, clipped_ok = 0, weights = 0;
    for (uint32_t i = 0; i < inputs; ++i) weights += want_weight(i, inputs);
    uint16_t *all = malloc(2u * inputs * n[0].width), v[256];
    for (uint32_t r = 0; r < n[0].height; ++r) {
        memset(sum, 0, 4 * n[0].width);
        for (uint32_t i = 1; i <= inputs; ++i) {
            psm_nef_row(&n[i], r, row, n[i].width);
            uint32_t w = want_weight(i - 1, inputs);
            for (uint32_t x = 0; x < n[i].width; ++x) { sum[x] += w * row[x]; all[(i - 1) * n[0].width + x] = row[x]; }
        }
        psm_nef_row(&n[0], r, mean, n[0].width);
        for (uint32_t x = 0; x < n[0].width; ++x) {
            uint32_t want;
            if (median_mode) {
                for (uint32_t i = 0; i < inputs; ++i) v[i] = all[i * n[0].width + x];
                qsort(v, inputs, 2, cmp16);
                want = inputs & 1 ? v[inputs / 2] : ((uint32_t)v[inputs / 2 - 1] + v[inputs / 2] + 1) / 2;
            } else want = (uint32_t)((sum[x] + weights / 2) / weights);
            if (mean[x] != want) ++diff;
        }
        if (r == 0) clipped_ok = mean[0];
    }
    printf("output %ux%u, %llu samples differ from the rounded %s of %u inputs; corner sample %llu\n",
           n[0].width, n[0].height, (unsigned long long)diff,
           median_mode ? "median" : ramp_mode ? "weighted mean" : "mean", inputs,
           (unsigned long long)clipped_ok);
    return diff != 0;
}
int fread_at(void *c, uint32_t off, void *out, uint32_t len) { FILE *f = c; return fseek(f, off, SEEK_SET) || fread(out, 1, len, f) != len; }

int main(int argc, char **argv)
{
    if (argc < 3) return 2;
    root = argv[1];
    if (!strcmp(argv[2], "make")) return make(argc, argv);
    if (!strcmp(argv[2], "fill")) return fill(argv[3]);
    if (!strcmp(argv[2], "check")) return check(argc, argv);
    if (!strcmp(argv[2], "checkmed")) { median_mode = 1; return check(argc, argv); }
    if (!strcmp(argv[2], "checkramp")) { ramp_mode = ramp_of(argv[3]); if (!ramp_mode) return 2; use_firmware_weights = getenv("FW_WEIGHTS") != 0; return check(argc - 1, argv + 1); }
    if (!strcmp(argv[2], "weights")) return weights_test();
    psm_platform p; memset(&p, 0, sizeof p);
    p.allocate = h_alloc; p.release = h_free; p.open = h_open; p.read_at = h_read; p.create = h_create;
    p.write_at = h_write; p.close = h_close; p.exists = h_exists; p.rename = h_rename; p.remove = h_remove;
    p.cancelled = h_cancelled; p.list = h_list; p.progress = h_progress; p.group = h_group;
    psm_summary s;
    if (!strcmp(argv[2], "cycle")) {
        /* the selection controller: a ramp row cycles up -> down -> both -> off; the target carries the ramp */
        psm_scan *scan = calloc(1, sizeof *scan); psb_browser b; memset(&b, 0, sizeof b);
        int st = psm_scan_cards(&p, scan), bad = 0; uint32_t row = 0xFFFFFFFFu, mean_row = 0xFFFFFFFFu;
        psb_begin_scan(&b, 1); if (st || psb_publish(&b, 1, scan)) { printf("scan/publish failed\n"); return 1; }
        for (uint32_t i = 0; i < scan->ngroups; ++i) {
            const psm_group *g = &scan->groups[scan->order[i]];
            if (g->kind == PSM_KIND_RAMP && row == 0xFFFFFFFFu) row = i;
            if (g->kind == PSM_KIND_MEAN && mean_row == 0xFFFFFFFFu) mean_row = i;
        }
        if (row == 0xFFFFFFFFu || mean_row == 0xFFFFFFFFu) { printf("no ramp / mean row\n"); return 1; }
        uint32_t k = scan->order[row];
        static const uint8_t want_ramp[11] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 0, 1};
        static const uint32_t want_count[11] = {1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1};
        for (int step = 0; step < 11; ++step) {
            psb_toggle(&b, row);
            int sel = (b.selected[k / 32] >> (k % 32)) & 1;
            printf("  OK %d: selected %d ramp %u count %u\n", step + 1, sel, b.ramp[k], b.selected_count);
            if (b.ramp[k] != want_ramp[step] || b.selected_count != want_count[step] || sel != (want_count[step] != 0)) bad = 1;
        }
        psb_toggle(&b, row); psb_toggle(&b, mean_row);          /* a ramp + the mean of a series */
        psb_select_unmerged(&b);                                 /* must drop ramp rows (and median rows) */
        for (uint32_t i = 0; i < scan->ngroups; ++i) if (b.ramp[i]) bad = 1;
        for (uint32_t i = 0; i < scan->ngroups; ++i) {
            const psm_group *g = &scan->groups[scan->order[i]]; uint32_t q = scan->order[i];
            if (((b.selected[q / 32] >> (q % 32)) & 1) && (g->kind == PSM_KIND_RAMP || g->kind == PSM_KIND_MEDIAN)) bad = 1;
        }
        printf("  select all unmerged: %u selected, no ramp or median row: %s\n", b.selected_count, bad ? "NO" : "yes");
        psb_select_unmerged(&b); memset(b.selected, 0, sizeof b.selected); memset(b.ramp, 0, sizeof b.ramp); b.selected_count = 0;
        for (int q = 0; q < 5; ++q) psb_toggle(&b, row);         /* code 5: down smooth */
        psb_toggle(&b, mean_row);
        if (psb_confirm(&b)) bad = 1;
        for (uint32_t i = 0; i < b.target_count; ++i) {
            uint32_t idx = b.targets[i] & PSM_TARGET_INDEX, r = b.targets[i] >> PSM_TARGET_RAMP_SHIFT;
            printf("  target %u: group %u kind %u ramp %u\n", i, idx, scan->groups[idx].kind, r);
            if ((scan->groups[idx].kind == PSM_KIND_RAMP) != (r == 5) || (scan->groups[idx].kind != PSM_KIND_RAMP && r)) bad = 1;
        }
        /* the job refuses a ramp row without a ramp and another row with one */
        uint16_t t0 = (uint16_t)k, t1 = (uint16_t)(scan->order[mean_row] | 1u << PSM_TARGET_RAMP_SHIFT);
        int s0 = ps8_selected_job(&p, scan, &t0, 1, &s), s1 = ps8_selected_job(&p, scan, &t1, 1, &s);
        printf("  job without ramp: %d, mean with ramp: %d (want %d)\n", s0, s1, PSM_BAD_PLAN);
        if (s0 != PSM_BAD_PLAN || s1 != PSM_BAD_PLAN) bad = 1;
        printf("cycle %s\n", bad ? "FAILED" : "ok");
        return bad;
    }
    if (!strcmp(argv[2], "list") || !strcmp(argv[2], "runmed") || !strcmp(argv[2], "runramp")) {
        static const char *kinds[4] = {"shift", "mean", "median", "ramp"};
        if (!strcmp(argv[2], "runramp") && argc > 3 && !strcmp(argv[3], "all")) {
            /* every ramp of every series, one job per ramp code */
            int worst = 0;
            for (int c = 1; c <= 9; ++c) {
                psm_scan *sc = calloc(1, sizeof *sc); uint16_t tg[PSM_SCAN_GROUPS]; uint32_t n = 0;
                if (psm_scan_cards(&p, sc)) return 1;
                for (uint32_t i = 0; i < sc->ngroups; ++i) {
                    const psm_group *g = &sc->groups[sc->order[i]];
                    if (g->kind == PSM_KIND_RAMP && !((g->merged >> (c - 1)) & 1) && psm_group_mergeable(g))
                        tg[n++] = (uint16_t)(sc->order[i] | (uint32_t)c << PSM_TARGET_RAMP_SHIFT);
                }
                int st = n ? ps8_selected_job(&p, sc, tg, n, &s) : 0;
                printf("ramp code %d: job status %d targets %u merged %u\n", c, st, n, n ? s.merged : 0);
                if (st) worst = st;
                free(sc);
            }
            return worst;
        }
        int ramp = !strcmp(argv[2], "runramp") ? ramp_of(argc > 3 ? argv[3] : "") : 0;
        if (!strcmp(argv[2], "runramp") && !ramp) return 2;
        psm_scan *scan = calloc(1, sizeof *scan);
        int st = psm_scan_cards(&p, scan);
        uint16_t targets[PSM_SCAN_GROUPS]; uint32_t nt = 0;
        printf("scan status %d groups %u frames %u dropped %u\n", st, scan->ngroups, scan->nframes, scan->series_dropped);
        for (uint32_t i = 0; i < scan->ngroups; ++i) {
            const psm_group *g = &scan->groups[scan->order[i]]; char path[128] = "";
            psm_frame_path(scan, g, 0, path);
            printf("  %-6s %s count %u merged %u mergeable %d status %u\n", kinds[g->kind], path, g->count, g->merged,
                   psm_group_mergeable(g), g->status);
            if (!ramp && !strcmp(argv[2], "runmed") && g->kind == PSM_KIND_MEDIAN && !g->merged && psm_group_mergeable(g))
                targets[nt++] = scan->order[i];
            if (ramp && g->kind == PSM_KIND_RAMP && !((g->merged >> (ramp - 1)) & 1) && psm_group_mergeable(g))
                targets[nt++] = (uint16_t)(scan->order[i] | (uint32_t)ramp << PSM_TARGET_RAMP_SHIFT);
        }
        if (!strcmp(argv[2], "list")) return st;
        int status = ps8_selected_job(&p, scan, targets, nt, &s);
        printf("job status %d groups %u targets %u merged %u first_error %d\n", status, s.groups, s.targets, s.merged, s.first_error);
        return status;
    }
    int status = psm_camera_job(&p, PSM_MODE_ALL, &s);
    printf("job status %d groups %u targets %u merged %u first_error %d\n", status, s.groups, s.targets, s.merged, s.first_error);
    return status;
}
