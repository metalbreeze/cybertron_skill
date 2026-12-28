# React Frontend Patterns

Templates for the frontend described in `SKILL.md`. The code below was type-checked, built and opened in a browser at 390 px and 1280 px, mounted at `/` and at `/app/`
(React 19, Vite 8, TanStack Query 5, axios 1, React Router 7). It calls the backend from `references/go-backend.md`.

Beyond the Quick-Start packages: `npm install react-router-dom`, and Tailwind CSS for the `sm:` / `md:` / `lg:` classes.

---

## Mount Path

One build works at any path. `index.html` declares `<base href="/">` before every other URL, the Go server replaces it with the configured `base_path`, and everything else derives from it.

```html
<!-- index.html -->
<!doctype html>
<html lang="zh-CN">
  <head>
    <base href="/" />
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>app</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

```ts
// src/api/base.ts
/** Mount path, always with a trailing slash: "/" or "/app/". The server writes it into <base href>. */
export const BASE = new URL(document.baseURI).pathname

/** URL of a file served by the backend, for example an upload. */
export const fileUrl = (path: string) => BASE + path.replace(/^\/+/, '')
```

```ts
// vite.config.ts
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  base: './', // asset URLs resolve against <base href>, so one build works at any mount path
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 3591,
    strictPort: true,
    allowedHosts: true,
    proxy: { '/api': { target: 'http://localhost:3592', changeOrigin: true } },
  },
})
```

Never write a URL that starts with `/`: use `BASE`, `fileUrl()`, the `api` client or `<Link>`. Because of `<base href>`, a bare `href="#section"` leaves the current page; scroll with `element.scrollIntoView()` instead.

---

## API Client

Logs method, URL, status and latency in development, like the backend's request log. Use this client for every call.

```ts
// src/api/client.ts
import axios, { type AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import { BASE } from './base'

const startedAt = new WeakMap<InternalAxiosRequestConfig, number>()

/** Mirrors the backend's request log. Bodies stay out: the browser console is not redacted. */
function log(config: InternalAxiosRequestConfig | undefined, status: number | string) {
  if (!import.meta.env.DEV || !config) return
  const ms = Math.round(performance.now() - (startedAt.get(config) ?? performance.now()))
  console.debug(`[api] ${config.method?.toUpperCase()} ${config.url} ${status} ${ms}ms`)
}

export const api = axios.create({ baseURL: `${BASE}api`, timeout: 30_000 })

api.interceptors.request.use((config) => {
  startedAt.set(config, performance.now())
  return config
})

api.interceptors.response.use(
  (res: AxiosResponse) => {
    log(res.config, res.status)
    return res
  },
  (err: AxiosError) => {
    log(err.config, err.response?.status ?? err.code ?? 'failed')
    return Promise.reject(err)
  },
)

/** The message to show: the backend's own text when there is one. */
export function errorText(err: unknown): string {
  if (axios.isAxiosError<{ error?: string }>(err)) {
    if (err.response?.data?.error) return err.response.data.error
    return err.response ? '服务器错误，请稍后重试' : '网络连接失败，请稍后重试'
  }
  return err instanceof Error ? err.message : '未知错误'
}
```

One file per resource holds the calls; components never build URLs.

```ts
// src/api/items.ts
import { api } from './client'
import type { Item, NewItem, Page } from '../types/item'

export const listItems = (page: number, size = 20) =>
  api.get<Page<Item>>('/items', { params: { page, size } }).then((r) => r.data)

export const createItem = (data: NewItem) => api.post<Item>('/items', data).then((r) => r.data)
```

---

## Types

Types mirror `interface.md`: the same snake_case names, `?` only for fields the API may omit, `| null` for fields it may send as null. When an endpoint changes, update `interface.md`, the type and the callers together, then run `tsc`: it lists the callers that are left.

```ts
// src/types/item.ts
/** Same names, types and optionality as the Item object in interface.md. */
export interface Item {
  id: number
  name: string
  price_fen: number
  enabled: boolean
  created_at: string
  updated_at: string
}

export type NewItem = Pick<Item, 'name' | 'price_fen' | 'enabled'>

export interface Page<T> {
  items: T[]
  total: number
}
```

---

## Page Template

```tsx
// src/main.tsx
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { BASE } from './api/base'
import ItemList from './pages/ItemList'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={new QueryClient()}>
      <BrowserRouter basename={BASE}>
        <Routes>
          <Route path="/" element={<ItemList />} />
          <Route path="/items/list" element={<ItemList />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
```

```tsx
// src/pages/ItemList.tsx
import { useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { errorText } from '../api/client'
import { listItems } from '../api/items'

const SIZE = 20

export default function ItemList() {
  const [page, setPage] = useState(1)
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ['items', page],
    queryFn: () => listItems(page, SIZE),
    placeholderData: keepPreviousData,
  })

  if (isPending) return <p className="p-4 text-gray-500">加载中…</p>
  if (error) {
    return (
      <p className="p-4 text-red-600">
        {errorText(error)} <button className="underline" onClick={() => void refetch()}>重试</button>
      </p>
    )
  }
  if (data.total === 0) return <p className="p-4 text-gray-500">暂无数据</p>

  const pages = Math.ceil(data.total / SIZE)
  return (
    <main className="mx-auto max-w-6xl p-4 lg:p-8">
      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {data.items.map((item) => (
          <li key={item.id} className="min-w-0 rounded-lg border p-4">
            <p className="break-words font-medium">{item.name}</p>
            <p className="text-gray-600">¥{(item.price_fen / 100).toFixed(2)}</p>
          </li>
        ))}
      </ul>
      <nav className="mt-4 flex items-center justify-center gap-3">
        <button className="min-h-11 px-4 disabled:opacity-40" disabled={page <= 1} onClick={() => setPage(page - 1)}>上一页</button>
        <span>{page} / {pages}</span>
        <button className="min-h-11 px-4 disabled:opacity-40" disabled={page >= pages} onClick={() => setPage(page + 1)}>下一页</button>
      </nav>
    </main>
  )
}
```

Every page that loads data handles four states: loading, error with a retry button, empty, and data. Text follows `references/ui-wording.md`.

---

## Responsive Layout

Write the phone layout without a prefix and add `sm:`, `md:`, `lg:` for wider screens.

| Need | Classes |
|---|---|
| Card grid | `grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4` |
| Sidebar beside content | `flex flex-col lg:flex-row`, sidebar `lg:w-64 lg:shrink-0`, content `min-w-0 flex-1` |
| Table on a phone | hide secondary columns with `hidden sm:table-cell` and repeat them under the main cell in `sm:hidden` |
| Dialog | panel `flex max-h-[90vh] flex-col`, header and buttons `shrink-0`, body `min-h-0 flex-1 overflow-y-auto` |

- Give flex and grid children `min-w-0`, or one long word widens the page.
- Touch targets are at least 44 px high (`min-h-11`).
- Inputs need a font size of at least 16 px on touch screens. Below that, iOS Safari zooms in on focus and does not zoom back.
- Check 390 px and 1280 px. `document.documentElement.scrollWidth > innerWidth` means the page overflows sideways.
