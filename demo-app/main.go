package main

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net/http"
	"os"
	"runtime/debug"
	"strconv"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/promauto"
	"github.com/prometheus/client_golang/prometheus/promhttp"
)

const serviceName = "demo-app"

// newRequestID: 16 hex char acak, cukup untuk korelasi log satu request.
func newRequestID() string {
	b := make([]byte, 8)
	if _, err := rand.Read(b); err != nil {
		return "unknown"
	}
	return hex.EncodeToString(b)
}

// accessLog menulis satu baris JSON per request ke stdout agar Loki bisa
// memfilter per field (| json | level="error") tanpa regex.
// panicJSON: pasang paling luar. Menangkap panic dan menulis satu baris JSON
// lengkap (level=error, panic, stack) lalu membalas 500.
func panicJSON() gin.HandlerFunc {
	return func(c *gin.Context) {
		defer func() {
			if r := recover(); r != nil {
				c.Abort()
				c.Status(http.StatusInternalServerError)
				writeLog(c, "error", map[string]any{
					"panic": fmt.Sprint(r),
					"stack": string(debug.Stack()),
				})
			}
		}()
		c.Next()
	}
}

func accessLog() gin.HandlerFunc {
	return func(c *gin.Context) {
		c.Set("request_id", newRequestID())
		c.Next()

		path := c.FullPath()
		if path == "" {
			path = "unmatched"
		}
		status := c.Writer.Status()
		level := "info"
		switch {
		case status >= 500:
			level = "error"
		case status >= 400:
			level = "warn"
		}

		latencyMS := float64(time.Since(c.GetTime("start")).Microseconds()) / 1000

		// Endpoint probe/metric tak pernah dilog: volume besar, nol informasi.
		if path == "/healthz" || path == "/metrics" {
			return
		}
		// Request lambat diangkat jadi level tersendiri agar tetap lolos filter:
		// Alloy hanya membuang level info/debug.
		if latencyMS > 1000 {
			level = "slow"
		}
		if level == "info" {
			return
		}

		entry := map[string]any{
			"level":      level,
			"service":    serviceName,
			"method":     c.Request.Method,
			"path":       path,
			"status":     status,
			"latency_ms": latencyMS,
			"request_id": c.GetString("request_id"),
			"client_ip":  c.ClientIP(),
		}
		if msg := c.Errors.ByType(gin.ErrorTypeAny).String(); msg != "" {
			entry["error"] = msg
		}
		if err := json.NewEncoder(os.Stdout).Encode(entry); err != nil {
			log.Printf("access log encode failed: %v", err)
		}
	}
}

// writeLog menulis satu baris log JSON (dipakai panicJSON).
func writeLog(c *gin.Context, level string, extra map[string]any) {
	entry := map[string]any{
		"level":      level,
		"service":    serviceName,
		"method":     c.Request.Method,
		"path":       c.FullPath(),
		"status":     c.Writer.Status(),
		"latency_ms": float64(time.Since(c.GetTime("start")).Microseconds()) / 1000,
		"request_id": c.GetString("request_id"),
		"client_ip":  c.ClientIP(),
	}
	for k, v := range extra {
		entry[k] = v
	}
	if err := json.NewEncoder(os.Stdout).Encode(entry); err != nil {
		log.Printf("panic log encode failed: %v", err)
	}
}

func startTimer() gin.HandlerFunc {
	return func(c *gin.Context) {
		c.Set("start", time.Now())
		c.Next()
	}
}

var (
	httpRequests = promauto.NewCounterVec(prometheus.CounterOpts{
		Name: "http_requests_total",
		Help: "Total HTTP requests.",
	}, []string{"method", "path", "status"})

	httpDuration = promauto.NewHistogramVec(prometheus.HistogramOpts{
		Name:    "http_request_duration_seconds",
		Help:    "HTTP request latency.",
		Buckets: prometheus.DefBuckets,
	}, []string{"method", "path"})

	httpInFlight = promauto.NewGauge(prometheus.GaugeOpts{
		Name: "http_requests_in_flight",
		Help: "Number of HTTP requests currently being processed.",
	})
)

func instrument() gin.HandlerFunc {
	return func(c *gin.Context) {
		start := time.Now()
		httpInFlight.Inc()
		defer httpInFlight.Dec()
		c.Next()

		path := c.FullPath()
		if path == "" {
			path = "unmatched"
		}
		httpRequests.WithLabelValues(c.Request.Method, path, strconv.Itoa(c.Writer.Status())).Inc()
		httpDuration.WithLabelValues(c.Request.Method, path).Observe(time.Since(start).Seconds())
	}
}

func main() {
	gin.SetMode(gin.ReleaseMode)
	r := gin.New()
	r.Use(panicJSON(), startTimer(), accessLog(), instrument())

	r.GET("/", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"message": "hello from demo-app"})
	})
	r.GET("/healthz", func(c *gin.Context) {
		c.String(http.StatusOK, "ok")
	})
	r.GET("/boom", func(c *gin.Context) {
		c.Error(errors.New("simulated database timeout"))
		c.JSON(http.StatusInternalServerError, gin.H{"error": "simulated failure"})
	})
	r.GET("/panic", func(c *gin.Context) {
		panic("simulated panic")
	})
	// Endpoint bisnis dengan validasi: parameter wajib `id`, harus angka.
	r.GET("/orders", func(c *gin.Context) {
		id := c.Query("id")
		if id == "" {
			c.Error(errors.New("missing required query param: id"))
			c.JSON(http.StatusBadRequest, gin.H{"error": "missing required query param: id"})
			return
		}
		if _, err := strconv.Atoi(id); err != nil {
			c.Error(fmt.Errorf("invalid id %q: must be a number", id))
			c.JSON(http.StatusBadRequest, gin.H{"error": "id must be a number"})
			return
		}
		c.JSON(http.StatusOK, gin.H{"id": id, "status": "ok"})
	})
	// Contoh API bisnis: /payments/:id. FullPath dihitung Gin (`/payments/:id`,
	// bukan `/payments/42`), jadi label `path` tidak meledak jadi satu seri per id.
	r.GET("/payments/:id", func(c *gin.Context) {
		id := c.Param("id")
		if _, err := strconv.Atoi(id); err != nil {
			c.Error(fmt.Errorf("invalid payment id %q: must be a number", id))
			c.JSON(http.StatusBadRequest, gin.H{"error": "id must be a number"})
			return
		}
		if id == "13" {
			c.Error(errors.New("payment gateway timeout"))
			c.JSON(http.StatusInternalServerError, gin.H{"error": "payment gateway timeout"})
			return
		}
		c.JSON(http.StatusOK, gin.H{"id": id, "status": "paid"})
	})
	r.GET("/metrics", gin.WrapH(promhttp.Handler()))

	r.Run(":8080")
}
