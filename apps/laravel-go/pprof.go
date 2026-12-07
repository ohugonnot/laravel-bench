//go:build pprof

// Profiling build only (go build -tags pprof): exposes net/http/pprof on 127.0.0.1:6061.
package main

import (
	"net/http"
	_ "net/http/pprof"
)

func init() {
	go http.ListenAndServe("127.0.0.1:6061", nil)
}
