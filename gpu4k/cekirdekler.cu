// 4K motorunun küçük CUDA çekirdekleri (torch'un yerine).
// araclar/ptx_derle.py bunları cekirdekler.ptx'e derler; uygulama PTX'i sürücüye yükler (NVRTC gerekmez).
// Kare düzeni: float16 [3, ph, pw] (düzlemsel, dolgulu; dolgu bölgesi sıfır kalır).
// float16 dönüşümleri satır içi PTX ile yapılır (cuda_fp16.h başlığına gerek kalmasın).

typedef unsigned short u16;
typedef unsigned char u8;

__device__ __forceinline__ float h2f(u16 h) { float f; asm("cvt.f32.f16 %0, %1;" : "=f"(f) : "h"(h)); return f; }
__device__ __forceinline__ u16 f2h(float f) { u16 h; asm("cvt.rn.f16.f32 %0, %1;" : "=h"(h) : "f"(f)); return h; }

// HDR10 P016 (Y düzlemi + yarım boyut iç içe CbCr, 10 bit değer 16 bitin üstünde) -> SDR RGB.
// Renk dizinin tamamı (PQ, ton eşleme, BT.2020->709, gama) önceden 3B tabloya (lut) hesaplanmıştır.
// lut: float16 [3][Cr][Cb][Y], n nokta; üç doğrusal okuma (grid_sample align_corners=True ile aynı).
// Renk farkı (CbCr) tam boyuta çift doğrusal büyütülür (interpolate align_corners=False ile aynı).
extern "C" __global__ void p016_lut(const u16* __restrict__ src, int w, int h, const u16* __restrict__ lut, int n,
                                    u16* __restrict__ dst, int dpitch, long long dplane)
{
    int x = blockIdx.x * blockDim.x + threadIdx.x, y = blockIdx.y * blockDim.y + threadIdx.y;
    if (x >= w || y >= h) return;
    const float k = 1.0f / 65535.0f;
    float Y = src[(long long)y * w + x] * k;

    int cw = w / 2, ch = h / 2;
    float sx = fmaxf((x + 0.5f) * 0.5f - 0.5f, 0.0f), sy = fmaxf((y + 0.5f) * 0.5f - 0.5f, 0.0f);
    int x0 = (int)sx, y0 = (int)sy;
    int x1 = min(x0 + 1, cw - 1), y1 = min(y0 + 1, ch - 1);
    float fx = sx - x0, fy = sy - y0;
    const u16* uv = src + (long long)h * w;
    const u16* r0 = uv + (long long)y0 * w;
    const u16* r1 = uv + (long long)y1 * w;
    float cb = (1 - fy) * ((1 - fx) * r0[2 * x0] + fx * r0[2 * x1]) + fy * ((1 - fx) * r1[2 * x0] + fx * r1[2 * x1]);
    float cr = (1 - fy) * ((1 - fx) * r0[2 * x0 + 1] + fx * r0[2 * x1 + 1])
             + fy * ((1 - fx) * r1[2 * x0 + 1] + fx * r1[2 * x1 + 1]);
    cb *= k;
    cr *= k;

    float m = (float)(n - 1);
    float gx = fminf(fmaxf(Y * m, 0.0f), m), gy = fminf(fmaxf(cb * m, 0.0f), m), gz = fminf(fmaxf(cr * m, 0.0f), m);
    int ix = min((int)gx, n - 2), iy = min((int)gy, n - 2), iz = min((int)gz, n - 2);
    float tx = gx - ix, ty = gy - iy, tz = gz - iz;
    long long n2 = (long long)n * n, n3 = n2 * n;
    long long b = iz * n2 + (long long)iy * n + ix;
    long long o = (long long)y * dpitch + x;
    for (int c = 0; c < 3; c++) {
        const u16* l = lut + c * n3 + b;
        float v00 = h2f(l[0]) * (1 - tx) + h2f(l[1]) * tx;
        float v01 = h2f(l[n]) * (1 - tx) + h2f(l[n + 1]) * tx;
        float v10 = h2f(l[n2]) * (1 - tx) + h2f(l[n2 + 1]) * tx;
        float v11 = h2f(l[n2 + n]) * (1 - tx) + h2f(l[n2 + n + 1]) * tx;
        float v = (v00 * (1 - ty) + v01 * ty) * (1 - tz) + (v10 * (1 - ty) + v11 * ty) * tz;
        dst[c * dplane + o] = f2h(v);
    }
}

// SDR: çözücünün düzlemsel RGB (uint8, bitişik) çıktısı -> float16 0-1.
extern "C" __global__ void rgbp_u8(const u8* __restrict__ src, int w, int h, u16* __restrict__ dst, int dpitch,
                                   long long dplane)
{
    int x = blockIdx.x * blockDim.x + threadIdx.x, y = blockIdx.y * blockDim.y + threadIdx.y;
    if (x >= w || y >= h) return;
    long long s = (long long)y * w + x, o = (long long)y * dpitch + x, p = (long long)w * h;
    for (int c = 0; c < 3; c++)
        dst[c * dplane + o] = f2h(src[c * p + s] * (1.0f / 255.0f));
}

// float16 düzlemsel RGB -> RGBA8 (alfa 255), ekrana gidecek doku düzeni. 255 ile çarpıp aşağı yuvarlar.
extern "C" __global__ void paketle(const u16* __restrict__ src, int spitch, long long splane, int w, int h,
                                   uchar4* __restrict__ dst)
{
    int x = blockIdx.x * blockDim.x + threadIdx.x, y = blockIdx.y * blockDim.y + threadIdx.y;
    if (x >= w || y >= h) return;
    long long s = (long long)y * spitch + x;
    u8 c[3];
    for (int i = 0; i < 3; i++) {
        float v = h2f(f2h(h2f(src[i * splane + s]) * 255.0f));
        c[i] = (u8)fminf(fmaxf(v, 0.0f), 255.0f);
    }
    dst[(long long)y * w + x] = make_uchar4(c[0], c[1], c[2], 255);
}

// Sahne algılama için küçültme: [3, h, w] -> float32 [3, oh, ow], alan ortalaması (adaptive_avg_pool2d ile aynı).
extern "C" __global__ void kucult(const u16* __restrict__ src, int spitch, long long splane, int w, int h,
                                  float* __restrict__ dst, int ow, int oh)
{
    int x = blockIdx.x * blockDim.x + threadIdx.x, y = blockIdx.y * blockDim.y + threadIdx.y;
    if (x >= ow || y >= oh) return;
    int xs = (x * w) / ow, xe = ((x + 1) * w + ow - 1) / ow;
    int ys = (y * h) / oh, ye = ((y + 1) * h + oh - 1) / oh;
    float inv = 1.0f / ((xe - xs) * (ye - ys));
    for (int c = 0; c < 3; c++) {
        float t = 0.0f;
        for (int yy = ys; yy < ye; yy++) {
            const u16* r = src + c * splane + (long long)yy * spitch;
            for (int xx = xs; xx < xe; xx++) t += h2f(r[xx]);
        }
        dst[(c * oh + y) * ow + x] = t * inv;
    }
}
