// SPDX-License-Identifier: Zlib
/** \file
 *  \brief Run the round trip, stack and instruction benchmarks of one library.
 *
 *  The harness is the same for every library. It calls `enc_<M>()`,
 *  `dec_<M>()` and `size_<M>` of the adapter for the messages listed in
 *  `bench_list.h`, and prints one line per message over semihosting.
 */
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "bench_list.h"

extern "C" void* sbrk(std::ptrdiff_t increment);
#include "vectors.h"

#define X(M)                                                                                       \
    extern "C" int enc_##M(std::uint8_t* out, std::size_t cap);                                    \
    extern "C" int dec_##M(const std::uint8_t* in, std::size_t len);                               \
    extern "C" const std::size_t size_##M;
BENCH_MESSAGES(X)
#undef X

namespace
{

struct Entry
{
    const char* name;
    int (*enc)(std::uint8_t*, std::size_t);
    int (*dec)(const std::uint8_t*, std::size_t);
    const std::uint8_t* vec;
    std::size_t len;
    const std::size_t* obj_size;
};

#define X(M) {#M, enc_##M, dec_##M, vec_##M, vec_##M##_len, &size_##M},
const Entry entries[] = {BENCH_MESSAGES(X){nullptr, nullptr, nullptr, nullptr, 0, nullptr}};
#undef X

std::uint8_t out_buf[1024];

/* SysTick, counting down at the processor clock. Under QEMU with
 * -icount shift=0 the clock advances with the instructions executed. */
volatile std::uint32_t* const SYST_CSR = reinterpret_cast<volatile std::uint32_t*>(0xE000E010);
volatile std::uint32_t* const SYST_RVR = reinterpret_cast<volatile std::uint32_t*>(0xE000E014);
volatile std::uint32_t* const SYST_CVR = reinterpret_cast<volatile std::uint32_t*>(0xE000E018);

void systick_start()
{
    *SYST_RVR = 0x00FFFFFFu;
    *SYST_CVR = 0;
    *SYST_CSR = 5u; /* enable, processor clock, no interrupt */
}

std::uint32_t ticks()
{
    return *SYST_CVR;
}

std::uint32_t elapsed(std::uint32_t start)
{
    return (start - ticks()) & 0x00FFFFFFu;
}

/* Two instructions per iteration: subs, bne. */
__attribute__((noinline)) void spin(std::uint32_t n)
{
    asm volatile("1: subs %0, %0, #1\n bne 1b" : "+r"(n));
}

constexpr std::uint32_t kPattern = 0xA5A5A5A5u;
constexpr std::size_t kWindowWords = 2048;

/** \brief Return the stack depth that one call of `run(e)` reaches. */
template <class F>
__attribute__((noinline)) unsigned stack_depth(const Entry& e, F run)
{
    volatile std::uint32_t* sp;
    asm volatile("mov %0, sp" : "=r"(sp));
    volatile std::uint32_t* lo = sp - kWindowWords;
    volatile std::uint32_t* hi = sp;
    for (volatile std::uint32_t* p = lo; p < hi; ++p)
    {
        *p = kPattern;
    }
    run(e);
    volatile std::uint32_t* p = lo;
    while (p < hi && *p == kPattern)
    {
        ++p;
    }
    return p == lo ? 0xFFFFFFFFu : static_cast<unsigned>((sp - p) * 4);
}

int run_dec(const Entry& e)
{
    return e.dec(e.vec, e.len);
}
int run_enc(const Entry& e)
{
    return e.enc(out_buf, sizeof(out_buf));
}

constexpr unsigned kIterations = 200;

/** \brief Return the ticks of `kIterations` calls of `run(e)`. */
template <class F>
std::uint32_t time_ticks(const Entry& e, F run)
{
    const std::uint32_t t0 = ticks();
    for (unsigned i = 0; i < kIterations; ++i)
    {
        run(e);
    }
    return elapsed(t0);
}

} // namespace

int main()
{
    char* const heap_start = static_cast<char*>(sbrk(0));
    systick_start();
    {
        const std::uint32_t t0 = ticks();
        spin(1000000);
        std::printf("CAL ticks=%lu insns=2000000\n", static_cast<unsigned long>(elapsed(t0)));
    }
    int failures = 0;
    for (const Entry* e = entries; e->name != nullptr; ++e)
    {
        const int dec_ok = e->dec(e->vec, e->len);
        const int len = e->enc(out_buf, sizeof(out_buf));
        const bool match = dec_ok == 0 && len == static_cast<int>(e->len) &&
                           std::memcmp(out_buf, e->vec, e->len) == 0;
        if (!match)
        {
            failures++;
        }
        const unsigned dec_stack = stack_depth(*e, run_dec);
        const unsigned enc_stack = stack_depth(*e, run_enc);
        const std::uint32_t dec_ticks = time_ticks(*e, run_dec);
        const std::uint32_t enc_ticks = time_ticks(*e, run_enc);
        std::printf("MSG %s obj=%u vec=%u dec=%d enc=%d match=%d dec_stack=%u enc_stack=%u "
                    "dec_ticks=%lu enc_ticks=%lu iters=%u\n",
                    e->name, static_cast<unsigned>(*e->obj_size), static_cast<unsigned>(e->len),
                    dec_ok, len, match ? 1 : 0, dec_stack, enc_stack,
                    static_cast<unsigned long>(dec_ticks), static_cast<unsigned long>(enc_ticks),
                    kIterations);
        if (!match && len > 0)
        {
            std::printf("GOT");
            for (int i = 0; i < len; ++i)
                std::printf(" %02x", out_buf[i]);
            std::printf("\nEXP");
            for (std::size_t i = 0; i < e->len; ++i)
                std::printf(" %02x", e->vec[i]);
            std::printf("\n");
        }
    }
    /* Heap held by the decoded messages, plus what the allocator kept. */
    std::printf("HEAP bytes=%u\n", static_cast<unsigned>(static_cast<char*>(sbrk(0)) - heap_start));
    std::printf("DONE failures=%d\n", failures);
    std::fflush(stdout);
    std::exit(failures);
}
