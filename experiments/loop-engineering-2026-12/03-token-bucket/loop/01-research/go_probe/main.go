// Probe against the real golang.org/x/time/rate v0.16.0 (byte-identical to sources/rate.go).
//   go run . backwards        : clock-step-backwards scenario (r=1/s, b=10)
//   go run . trace R B        : read "t_ns n" lines from stdin, print 1/0 per AllowN decision
package main

import (
	"bufio"
	"fmt"
	"os"
	"strconv"
	"time"

	"golang.org/x/time/rate"
)

func main() {
	t0 := time.Unix(1_000_000, 0)
	at := func(sec float64) time.Time { return t0.Add(time.Duration(sec * float64(time.Second))) }
	switch os.Args[1] {
	case "backwards":
		lim := rate.NewLimiter(1, 10)
		drained := 0
		for i := 0; i < 9; i++ {
			if lim.AllowN(at(10), 1) {
				drained++
			}
		}
		fmt.Printf("go x/time/rate v0.16.0 r=1 b=10: granted %d at t=10, tokens left %.1f\n", drained, lim.TokensAt(at(10)))
		ok5 := lim.AllowN(at(5), 1)
		fmt.Printf("AllowN at t=5 (clock stepped back 5 s) -> %v\n", ok5)
		g := 0
		for i := 0; i < 10; i++ {
			if lim.AllowN(at(10), 1) {
				g++
			}
		}
		fmt.Printf("then at t=10 again: granted %d of 10 (a design that never moves last backwards grants 0)\n", g)
	case "trace":
		r, _ := strconv.ParseFloat(os.Args[2], 64)
		b, _ := strconv.Atoi(os.Args[3])
		lim := rate.NewLimiter(rate.Limit(r), b)
		sc := bufio.NewScanner(os.Stdin)
		w := bufio.NewWriter(os.Stdout)
		defer w.Flush()
		for sc.Scan() {
			var ns int64
			var n int
			fmt.Sscan(sc.Text(), &ns, &n)
			if lim.AllowN(t0.Add(time.Duration(ns)), n) {
				w.WriteString("1\n")
			} else {
				w.WriteString("0\n")
			}
		}
	}
}
