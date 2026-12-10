// Probe against the installed Boost 1.83 headers (byte-identical to sources/p_square_quantile.hpp).
//   boost_probe rng N         : N samples of boost::lagged_fibonacci607 (default seed), hex floats
//   boost_probe trace p       : read hex/decimal doubles from stdin, print p_square_quantile after each obs >= 5th
#include <boost/accumulators/accumulators.hpp>
#include <boost/accumulators/statistics/stats.hpp>
#include <boost/accumulators/statistics/p_square_quantile.hpp>
#include <boost/random/lagged_fibonacci.hpp>
#include <boost/version.hpp>
#include <cstdio>
#include <cstdlib>
#include <cstring>
using namespace boost::accumulators;
typedef accumulator_set<double, stats<tag::p_square_quantile> > acc_t;
int main(int argc, char** argv) {
    if (argc == 3 && !std::strcmp(argv[1], "rng")) {
        boost::lagged_fibonacci607 rng;
        long n = std::atol(argv[2]);
        for (long i = 0; i < n; ++i) std::printf("%a\n", rng());
        return 0;
    }
    if (argc == 3 && !std::strcmp(argv[1], "trace")) {
        acc_t acc(quantile_probability = std::strtod(argv[2], nullptr));
        double x; long k = 0;
        while (std::scanf("%la", &x) == 1) {
            acc(x); ++k;
            if (k >= 5) std::printf("%a\n", p_square_quantile(acc));
        }
        return 0;
    }
    if (argc == 2 && !std::strcmp(argv[1], "version")) { std::printf("%d\n", BOOST_VERSION); return 0; }
    std::fprintf(stderr, "usage\n"); return 2;
}
