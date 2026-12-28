# Go Backend Patterns

Templates for the backend described in `SKILL.md`. The code below was compiled and run as one project
(Go 1.27, gin 1.12, gorm 1.31, SQLite). The MySQL and PostgreSQL drivers were compiled in but not run against a live server.

Module name: `cybertron.studio/backend`. `Item` stands for the project's first entity; rename it.

| Section | Use it when |
|---|---|
| Configuration | reading any setting |
| HTTP Logging Middleware | wiring the server or calling another service |
| Database Setup & Migration | adding a model, changing the database |
| Handler & Repository Template | adding an endpoint |
| Server Entry Point | starting a project, mounting below a path prefix |
| interface.md Template / database.md Template | after any API or schema change |

---

## Configuration

Settings come only from the app ini (Core Principle 15). `--env-ini` may be repeated; the later file wins.

```ini
# env.app.ini
# Address to listen on. Default: all IPv4 addresses.
http_addr = 0.0.0.0:3592
# Reverse proxies whose X-Forwarded-For is believed. Default: any.
trusted_proxies = 0.0.0.0/0,::/0
# Public path prefix; the proxy must pass it through unchanged. Default: /
base_path = /
# Built frontend.
dist_dir = ../frontend/dist
# sqlite, mysql or postgres
db_driver = sqlite
db_dsn = app.db?_foreign_keys=on&_journal_mode=WAL&_busy_timeout=5000
```

```go
// config/config.go
package config

import (
	"bufio"
	"fmt"
	"os"
	"strings"
)

// formerEnv lists settings that used to be environment variables. Starting with
// one still set would mean two sources for one setting, so Load refuses.
var formerEnv = map[string]string{
	"PORT":      "http_addr",
	"HTTP_ADDR": "http_addr",
	"DB_DSN":    "db_dsn",
}

// Load reads "key = value" files in order; a later file overrides an earlier one.
// Comments must be on their own line, starting with # or ;.
func Load(paths ...string) (map[string]string, error) {
	for env, key := range formerEnv {
		if os.Getenv(env) != "" {
			return nil, fmt.Errorf("environment variable %s is no longer read; set %q in the ini file and unset it", env, key)
		}
	}
	ini := map[string]string{}
	for _, p := range paths {
		f, err := os.Open(p)
		if err != nil {
			return nil, err
		}
		sc := bufio.NewScanner(f)
		for n := 1; sc.Scan(); n++ {
			line := strings.TrimSpace(sc.Text())
			if line == "" || line[0] == '#' || line[0] == ';' || line[0] == '[' {
				continue
			}
			k, v, ok := strings.Cut(line, "=")
			if !ok {
				f.Close()
				return nil, fmt.Errorf("%s:%d: expected key = value", p, n)
			}
			ini[strings.TrimSpace(k)] = strings.TrimSpace(v)
		}
		err = sc.Err()
		f.Close()
		if err != nil {
			return nil, err
		}
	}
	return ini, nil
}

// Get returns ini[key], or def when the key is missing or empty.
func Get(ini map[string]string, key, def string) string {
	if v := ini[key]; v != "" {
		return v
	}
	return def
}
```

Passwords and API keys belong in the same deployed ini. Keep that file out of git and commit an `env.app.ini.example`.

---

## HTTP Logging Middleware

Logs method, URL, status, latency and truncated bodies for inbound **and** outbound requests. Copy the file as it is. It guarantees:

- **Secrets are masked** in URLs, JSON, form bodies and error text (passwords, tokens, API keys, `sign`, `code`). When the project has other secret field names, extend `secretName`.
- **Large bodies are not buffered.** Only the first 2 KB is kept. Uploads and images are logged by type and size.
- **Streams are not delayed.** An outbound call is logged when its body reaches EOF or is closed, so callers must `defer resp.Body.Close()`.

```go
// internal/middleware/logging.go
package middleware

import (
	"bytes"
	"fmt"
	"io"
	"net/http"
	"regexp"
	"strings"
	"sync"
	"time"

	"github.com/gin-gonic/gin"
	"go.uber.org/zap"
)

const maxLoggedBody = 2048

// NewLogger is zap's production config without sampling. The default drops
// repeated messages above 100 per second, which would lose request logs.
func NewLogger() (*zap.Logger, error) {
	cfg := zap.NewProductionConfig()
	cfg.Sampling = nil
	return cfg.Build()
}

// ---- redaction: secrets must never reach the log ----

const secretName = `[^"&=\s]*(?:password|passwd|secret|token|api_?key|app_?key|authorization|auth_?code)[^"&=\s]*`

var (
	secretJSON = regexp.MustCompile(`(?i)"(` + secretName + `)"\s*:\s*(?:"(?:[^"\\]|\\.)*"?|[^,}\]\s]+)`)
	secretForm = regexp.MustCompile(`(?i)(^|[&?\s])(` + secretName + `|sign|code)=[^&\s]*`)
)

func redact(s string) string {
	s = secretJSON.ReplaceAllString(s, `"$1":"***"`)
	return secretForm.ReplaceAllString(s, `$1$2=***`)
}

func loggable(contentType string) bool {
	ct := strings.ToLower(contentType)
	return strings.Contains(ct, "json") || strings.Contains(ct, "x-www-form-urlencoded") ||
		strings.HasPrefix(ct, "text/plain") || strings.Contains(ct, "xml")
}

// describe turns captured bytes into a log value. Uploads, images and HTML are
// reported by type only.
func describe(b []byte, contentType string) string {
	if len(b) == 0 {
		return ""
	}
	if !loggable(contentType) {
		return "[" + contentType + "]"
	}
	if len(b) > maxLoggedBody {
		return redact(string(b[:maxLoggedBody])) + "…(truncated)"
	}
	return redact(string(b))
}

// peek reads at most maxLoggedBody+1 bytes and returns a body that still yields
// everything, so large uploads are never buffered in memory.
func peek(body io.ReadCloser) ([]byte, io.ReadCloser) {
	if body == nil || body == http.NoBody {
		return nil, body
	}
	head, err := io.ReadAll(io.LimitReader(body, maxLoggedBody+1))
	rest := io.Reader(body)
	if err != nil {
		rest = errReader{err}
	}
	return head, struct {
		io.Reader
		io.Closer
	}{io.MultiReader(bytes.NewReader(head), rest), body}
}

type errReader struct{ err error }

func (e errReader) Read([]byte) (int, error) { return 0, e.err }

// capture keeps the first bytes written to it.
type capture struct{ buf []byte }

func (c *capture) add(p []byte) {
	if room := maxLoggedBody + 1 - len(c.buf); room > 0 {
		c.buf = append(c.buf, p[:min(room, len(p))]...)
	}
}

func write(log *zap.Logger, msg string, status int, fields ...zap.Field) {
	switch {
	case status >= 500:
		log.Error(msg, fields...)
	case status >= 400:
		log.Warn(msg, fields...)
	default:
		log.Info(msg, fields...)
	}
}

// ---- inbound ----

type bodyWriter struct {
	gin.ResponseWriter
	capture
}

func (w *bodyWriter) Write(p []byte) (int, error) {
	w.add(p)
	return w.ResponseWriter.Write(p)
}

func (w *bodyWriter) WriteString(s string) (int, error) {
	w.add([]byte(s))
	return w.ResponseWriter.WriteString(s)
}

// RequestLogger logs every request once it has finished. Register it before
// gin.Recovery so that a panic is logged as the 500 it becomes.
func RequestLogger(log *zap.Logger) gin.HandlerFunc {
	return func(c *gin.Context) {
		start := time.Now()
		var reqBody string
		if ct := c.GetHeader("Content-Type"); loggable(ct) {
			var head []byte
			head, c.Request.Body = peek(c.Request.Body)
			reqBody = describe(head, ct)
		} else if c.Request.ContentLength > 0 {
			reqBody = fmt.Sprintf("[%s, %d bytes]", ct, c.Request.ContentLength)
		}
		w := &bodyWriter{ResponseWriter: c.Writer}
		c.Writer = w
		c.Next()
		write(log, "http in", w.Status(),
			zap.String("method", c.Request.Method),
			zap.String("url", redact(c.Request.URL.RequestURI())),
			zap.Int("status", w.Status()),
			zap.Duration("latency", time.Since(start)),
			zap.String("client_ip", c.ClientIP()), // forgeable when any proxy is trusted: log only
			zap.String("error", redact(strings.Join(c.Errors.Errors(), "; "))),
			zap.String("req_body", reqBody),
			zap.String("resp_body", describe(w.buf, w.Header().Get("Content-Type"))),
		)
	}
}

// ---- outbound ----

// NewHTTPClient returns the client to use for every outbound call.
func NewHTTPClient(log *zap.Logger, timeout time.Duration) *http.Client {
	return &http.Client{Timeout: timeout, Transport: &loggingTransport{base: http.DefaultTransport, log: log}}
}

type loggingTransport struct {
	base http.RoundTripper
	log  *zap.Logger
}

func (t *loggingTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	start := time.Now()
	head, body := peek(req.Body)
	out := req.Clone(req.Context()) // a RoundTripper must not modify the caller's request
	out.Body = body
	fields := []zap.Field{
		zap.String("method", req.Method),
		zap.String("url", redact(req.URL.String())),
		zap.String("req_body", describe(head, req.Header.Get("Content-Type"))),
	}
	resp, err := t.base.RoundTrip(out)
	if err != nil {
		t.log.Error("http out", append(fields, zap.Duration("latency", time.Since(start)), zap.String("error", redact(err.Error())))...)
		return nil, err
	}
	b := &loggedBody{ReadCloser: resp.Body}
	b.done = func() {
		write(t.log, "http out", resp.StatusCode, append(fields,
			zap.Int("status", resp.StatusCode),
			zap.Duration("latency", time.Since(start)),
			zap.String("resp_body", describe(b.buf, resp.Header.Get("Content-Type"))))...)
	}
	resp.Body = b
	return resp, nil
}

// loggedBody writes the log line when the caller reaches EOF or closes the body,
// so streamed responses are not held back.
type loggedBody struct {
	io.ReadCloser
	capture
	once sync.Once
	done func()
}

func (b *loggedBody) Read(p []byte) (int, error) {
	n, err := b.ReadCloser.Read(p)
	b.add(p[:n])
	if err != nil {
		b.once.Do(b.done)
	}
	return n, err
}

func (b *loggedBody) Close() error {
	b.once.Do(b.done)
	return b.ReadCloser.Close()
}
```

Rules:

- Use `middleware.NewHTTPClient(logger, timeout)` for every outbound call. Never use `http.Get` or `http.DefaultClient`: they are not logged and have no timeout.
- `Timeout` covers reading the whole body. For long streams pass `0` and set a deadline on the request context.
- Never use `client_ip` for authorization or rate limiting: any client can forge it while all proxies are trusted.

---

## Database Setup & Migration

Switching database means changing `db_driver` and `db_dsn`; no code changes.

| Driver | `db_dsn` |
|---|---|
| `sqlite` | `app.db?_foreign_keys=on&_journal_mode=WAL&_busy_timeout=5000` |
| `mysql` | `user:pass@tcp(host:3306)/db?charset=utf8mb4&parseTime=True&loc=Local` |
| `postgres` | `host=… port=5432 user=… password=… dbname=… sslmode=disable` |

```go
// internal/repository/db.go
package repository

import (
	"fmt"

	"gorm.io/driver/mysql"
	"gorm.io/driver/postgres"
	"gorm.io/driver/sqlite"
	"gorm.io/gorm"

	"cybertron.studio/backend/internal/model"
)

// Open connects with the driver named in the ini and migrates the schema.
func Open(driver, dsn string) (*gorm.DB, error) {
	var d gorm.Dialector
	switch driver {
	case "sqlite":
		d = sqlite.Open(dsn)
	case "mysql":
		d = mysql.Open(dsn)
	case "postgres":
		d = postgres.Open(dsn)
	default:
		return nil, fmt.Errorf("db_driver %q: want sqlite, mysql or postgres", driver)
	}
	db, err := gorm.Open(d, &gorm.Config{})
	if err != nil {
		return nil, err
	}
	return db, db.AutoMigrate(&model.Item{})
}
```

```go
// internal/model/item.go
package model

import "time"

type Item struct {
	ID        uint      `gorm:"primaryKey" json:"id"`
	Name      string    `gorm:"size:100;not null;index" json:"name"`
	PriceFen  int64     `gorm:"not null" json:"price_fen"` // money as an integer number of fen
	Enabled   bool      `gorm:"not null" json:"enabled"`
	CreatedAt time.Time `json:"created_at"`
	UpdatedAt time.Time `json:"updated_at"`
}
```

Rules:

- **Set SQLite pragmas in the DSN, not with `db.Exec("PRAGMA foreign_keys=ON")`.** `Exec` changes one pooled connection; the others stay without foreign keys.
- **`gorm.io/driver/sqlite` needs cgo.** A plain `GOOS=linux go build` on macOS disables cgo and the binary fails when it opens the database. To cross-compile, use the pure-Go `github.com/glebarez/sqlite` (same `sqlite.Open`). Its pragmas are written `?_pragma=foreign_keys(1)&_pragma=journal_mode(WAL)&_pragma=busy_timeout(5000)`.
- **Do not put `default:true` on a `bool`.** GORM treats `false` as "not set" on `Create` and stores `true`. Set the value in code, or use `*bool`.
- **Check column names that end in a digit.** `Price1` becomes `price1`, not `price_1`. Raw SQL using the wrong name fails. Set `gorm:"column:…"` when it matters.
- Store money as an integer in the smallest unit.
- Keep raw SQL inside `internal/repository`, and avoid functions that exist in one database only (`json_each`, `strftime`, `ON DUPLICATE KEY`).
- `AutoMigrate` adds tables, columns and indexes. It does not drop or rename columns: write those steps by hand, back up the database first and record them in `database.md`.

---

## Handler & Repository Template

```go
// internal/handler/item.go
package handler

import (
	"net/http"

	"github.com/gin-gonic/gin"

	"cybertron.studio/backend/internal/model"
	"cybertron.studio/backend/internal/repository"
)

type ItemHandler struct{ Repo repository.ItemRepo }

func (h ItemHandler) Register(api *gin.RouterGroup) {
	api.GET("/items", h.list)
	api.POST("/items", h.create)
}

func (h ItemHandler) list(c *gin.Context) {
	q := struct {
		Page int `form:"page" binding:"min=1"`
		Size int `form:"size" binding:"min=1,max=100"`
	}{Page: 1, Size: 20}
	if err := c.ShouldBindQuery(&q); err != nil {
		fail(c, http.StatusBadRequest, "分页参数无效：page 从 1 开始，size 为 1～100", err)
		return
	}
	items, total, err := h.Repo.List(c.Request.Context(), q.Page, q.Size)
	if err != nil {
		fail(c, http.StatusInternalServerError, "列表加载失败，请稍后重试", err)
		return
	}
	c.JSON(http.StatusOK, gin.H{"items": items, "total": total})
}

func (h ItemHandler) create(c *gin.Context) {
	var in struct {
		Name     string `json:"name" binding:"required,max=100"`
		PriceFen *int64 `json:"price_fen" binding:"required,min=0"` // pointer: 0 is valid, missing is not
		Enabled  bool   `json:"enabled"`
	}
	if err := c.ShouldBindJSON(&in); err != nil {
		fail(c, http.StatusBadRequest, "请填写名称（不超过 100 个字）和价格", err)
		return
	}
	item := model.Item{Name: in.Name, PriceFen: *in.PriceFen, Enabled: in.Enabled}
	if err := h.Repo.Create(c.Request.Context(), &item); err != nil {
		fail(c, http.StatusInternalServerError, "保存失败，请稍后重试", err)
		return
	}
	c.JSON(http.StatusCreated, item)
}

// fail sends the message the user sees; the cause goes to c.Errors for the log.
func fail(c *gin.Context, status int, msg string, cause error) {
	_ = c.Error(cause)
	c.AbortWithStatusJSON(status, gin.H{"error": msg})
}
```

```go
// internal/repository/item.go
package repository

import (
	"context"

	"gorm.io/gorm"

	"cybertron.studio/backend/internal/model"
)

type ItemRepo struct{ DB *gorm.DB }

func (r ItemRepo) List(ctx context.Context, page, size int) (items []model.Item, total int64, err error) {
	q := r.DB.WithContext(ctx).Model(&model.Item{})
	if err = q.Count(&total).Error; err != nil {
		return
	}
	err = q.Order("id DESC").Offset((page - 1) * size).Limit(size).Find(&items).Error
	return
}

func (r ItemRepo) Create(ctx context.Context, item *model.Item) error {
	return r.DB.WithContext(ctx).Create(item).Error
}
```

Rules:

- Errors are always `{"error": "…"}`. The text is shown to users, so follow `references/ui-wording.md`; put the technical cause in `c.Error`, which the request log records.
- Reject out-of-range input with a message. Do not silently clamp or truncate it.
- Add `internal/service` when a rule spans several repositories or calls another system. Do not add an empty layer.

---

## Server Entry Point

```go
// cmd/server/main.go
package main

import (
	"flag"
	"log"
	"os"
	"strings"

	"github.com/gin-gonic/gin"

	"cybertron.studio/backend/config"
	"cybertron.studio/backend/internal/handler"
	"cybertron.studio/backend/internal/middleware"
	"cybertron.studio/backend/internal/repository"
)

func main() {
	var iniFiles []string
	flag.Func("env-ini", "ini file; repeat to layer, the later file wins", func(p string) error {
		iniFiles = append(iniFiles, p)
		return nil
	})
	flag.Parse()
	if len(iniFiles) == 0 {
		iniFiles = []string{"env.app.ini"}
	}
	ini, err := config.Load(iniFiles...)
	if err != nil {
		log.Fatal(err)
	}
	logger, err := middleware.NewLogger()
	if err != nil {
		log.Fatal(err)
	}
	defer logger.Sync()

	db, err := repository.Open(config.Get(ini, "db_driver", "sqlite"), config.Get(ini, "db_dsn", "app.db?_foreign_keys=on&_journal_mode=WAL&_busy_timeout=5000"))
	if err != nil {
		log.Fatal(err)
	}

	r := gin.New()
	r.Use(middleware.RequestLogger(logger), gin.Recovery())
	if err := r.SetTrustedProxies(strings.Split(config.Get(ini, "trusted_proxies", "0.0.0.0/0,::/0"), ",")); err != nil {
		log.Fatal(err)
	}

	basePath := "/" + strings.Trim(config.Get(ini, "base_path", "/"), "/") + "/"
	if basePath == "//" {
		basePath = "/"
	}
	handler.ItemHandler{Repo: repository.ItemRepo{DB: db}}.Register(r.Group(basePath + "api"))
	r.NoRoute(handler.SPA(os.DirFS(config.Get(ini, "dist_dir", "../frontend/dist")), basePath))

	log.Fatal(r.Run(config.Get(ini, "http_addr", "0.0.0.0:3592")))
}
```

```go
// internal/handler/spa.go
package handler

import (
	"bytes"
	"io/fs"
	"net/http"
	"path"
	"strings"

	"github.com/gin-gonic/gin"
)

// SPA serves the built frontend below basePath ("/" or "/app/").
func SPA(dist fs.FS, basePath string) gin.HandlerFunc {
	return func(c *gin.Context) {
		rel, ok := strings.CutPrefix(c.Request.URL.Path, basePath)
		if c.Request.URL.Path+"/" == basePath { // "/app" → "/app/"
			c.Redirect(http.StatusMovedPermanently, basePath)
			return
		}
		read := c.Request.Method == http.MethodGet || c.Request.Method == http.MethodHead
		if !ok || !read || strings.HasPrefix(rel, "api/") {
			c.JSON(http.StatusNotFound, gin.H{"error": "接口不存在"})
			return
		}
		name := strings.TrimPrefix(path.Clean("/"+rel), "/")
		if st, err := fs.Stat(dist, name); err == nil && !st.IsDir() && name != "index.html" {
			if strings.HasPrefix(name, "assets/") { // file names contain a content hash
				c.Header("Cache-Control", "public, max-age=31536000, immutable")
			}
			c.Status(http.StatusOK)
			http.ServeFileFS(c.Writer, c.Request, dist, name)
			return
		}
		if strings.HasPrefix(name, "assets/") { // never answer a missing script with index.html
			c.Status(http.StatusNotFound)
			return
		}
		html, err := fs.ReadFile(dist, "index.html")
		if err != nil {
			c.String(http.StatusInternalServerError, "frontend is not built")
			return
		}
		html = bytes.Replace(html, []byte(`<base href="/"`), []byte(`<base href="`+basePath+`"`), 1)
		c.Header("Cache-Control", "no-cache") // otherwise browsers keep the old release
		c.Data(http.StatusOK, "text/html; charset=utf-8", html)
	}
}
```

`base_path` lets one build run at `/` or below a prefix such as `/app/` (Core Principle 14): the server writes the prefix into `<base href>`, and the frontend derives its routes, assets and API calls from it (see `references/react-frontend.md`).

The frontend and API share an origin, so no CORS middleware is needed. If a separate origin must call the API, allow the origins listed in the ini, never `*` together with credentials.

---

## interface.md Template

One block per endpoint, grouped by resource. Update it in the same change as the handler.

````markdown
# API

Base path: `<base_path>api`. All bodies are JSON. Errors: `{"error": "message shown to the user"}`.

## Items

### GET /items

List items, newest first. Auth: none.

| Query | Type | Required | Notes |
|---|---|---|---|
| page | int | no | from 1, default 1 |
| size | int | no | 1–100, default 20 |

Response 200:

```json
{"items": [{"id": 1, "name": "…", "price_fen": 1250, "enabled": true, "created_at": "RFC 3339", "updated_at": "RFC 3339"}], "total": 1}
```

Errors: 400 invalid paging; 500.

### POST /items

Create an item. Auth: none.

| Field | Type | Required | Notes |
|---|---|---|---|
| name | string | yes | at most 100 characters |
| price_fen | int | yes | ≥ 0 |
| enabled | bool | no | default false |

Response 201: the item. Errors: 400 invalid field; 500.
````

---

## database.md Template

````markdown
# Database

Driver: sqlite (`db_driver`). Migrated by `AutoMigrate` at startup.

## items

| Column | Type | Constraints | Meaning |
|---|---|---|---|
| id | integer | primary key | |
| name | varchar(100) | not null, indexed | |
| price_fen | bigint | not null | price in fen |
| enabled | bool | not null | shown to users |
| created_at, updated_at | datetime | | |

Indexes: `idx_items_name (name)`.
Foreign keys: none.

Migration notes:
- 2026-03-25: added `enabled`; existing rows set to true by hand.
````
