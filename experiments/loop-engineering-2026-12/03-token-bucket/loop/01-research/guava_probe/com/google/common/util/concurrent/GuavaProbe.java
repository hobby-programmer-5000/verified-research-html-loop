// Probe against the real Guava 33.3.1 jar (SHA-1 matches Maven Central). Lives in Guava's package
// only to reach the package-private RateLimiter.create(double, SleepingStopwatch) with a fake clock.
package com.google.common.util.concurrent;

import java.util.concurrent.TimeUnit;

public class GuavaProbe {
  static final class FakeClock extends RateLimiter.SleepingStopwatch {
    long micros = 0;
    @Override protected long readMicros() { return micros; }
    @Override protected void sleepMicrosUninterruptibly(long m) { micros += m; }
  }

  static boolean tryAt(RateLimiter r, FakeClock c, double sec, int n) {
    c.micros = (long) (sec * 1_000_000L);
    return r.tryAcquire(n, 0, TimeUnit.MICROSECONDS);
  }

  public static void main(String[] args) {
    FakeClock c = new FakeClock();
    RateLimiter r = RateLimiter.create(5.0, c);  // SmoothBursty, maxBurstSeconds = 1
    int g = 0;
    for (int i = 0; i < 10; i++) if (tryAt(r, c, 0.0, 1)) g++;
    System.out.println("guava 33.3.1 SmoothBursty r=5/s at t=0 (fresh): granted " + g + " of 10 single permits");

    FakeClock c2 = new FakeClock();
    RateLimiter r2 = RateLimiter.create(5.0, c2);
    boolean big = tryAt(r2, c2, 0.0, 10);
    System.out.println("fresh limiter, tryAcquire(10) at t=0 -> " + big + " (10 > 5 = 1 s of permits)");
    System.out.println("then tryAcquire(1) at t=1.0 -> " + tryAt(r2, c2, 1.0, 1) + ", at t=1.999 -> " + tryAt(r2, c2, 1.999, 1) + ", at t=2.0 -> " + tryAt(r2, c2, 2.0, 1));

    FakeClock c3 = new FakeClock();
    RateLimiter r3 = RateLimiter.create(5.0, c3);
    int g3 = 0;
    for (int i = 0; i < 20; i++) if (tryAt(r3, c3, 10.0, 1)) g3++;
    System.out.println("after 10 s idle (stored permits capped at 5): granted " + g3 + " of 20 single permits at t=10");
  }
}
