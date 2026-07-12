import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

// --- Markdown styling (theme-aware, no raw HTML) ---
const MD = {
  p: (p) => <p className="mb-2 last:mb-0" {...p} />,
  ul: (p) => <ul className="mb-2 list-disc space-y-0.5 pl-5 last:mb-0" {...p} />,
  ol: (p) => <ol className="mb-2 list-decimal space-y-0.5 pl-5 last:mb-0" {...p} />,
  li: (p) => <li className="marker:text-slate-400" {...p} />,
  strong: (p) => <strong className="font-semibold" {...p} />,
  code: (p) => (
    <code className="rounded bg-black/10 px-1 py-0.5 text-[0.85em] dark:bg-white/10" {...p} />
  ),
  a: (p) => <a className="text-indigo-600 underline dark:text-indigo-400" {...p} />,
  table: (p) => (
    <div className="my-2 overflow-x-auto">
      <table className="w-full border-collapse text-xs" {...p} />
    </div>
  ),
  th: (p) => <th className="border border-slate-300 px-2 py-1 text-left font-semibold dark:border-slate-600" {...p} />,
  td: (p) => <td className="border border-slate-200 px-2 py-1 dark:border-slate-700" {...p} />,
}

function ProductCard({ p }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-2.5 text-xs shadow-sm dark:border-slate-700 dark:bg-slate-800/60">
      <div className="mb-1 flex items-start justify-between gap-2">
        <span className="font-semibold leading-tight text-slate-800 dark:text-slate-100">{p.name}</span>
        <span className="whitespace-nowrap rounded-full bg-indigo-50 px-1.5 py-0.5 text-[10px] font-medium text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">
          {p.category}
        </span>
      </div>
      <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-slate-500 dark:text-slate-400">
        <span className="font-bold text-slate-900 dark:text-slate-50">${p.price}</span>
        <span className="text-emerald-600 dark:text-emerald-400">{p.margin_percent}% margin</span>
        <span>🚚 {p.shipping_days}d</span>
      </div>
    </div>
  )
}

function WhyPanel({ m }) {
  if (!m.retrieved?.length && !m.facts) return null
  return (
    <details className="mt-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-900/60">
      <summary className="cursor-pointer select-none font-medium text-slate-500 dark:text-slate-400">
        Why this answer?
      </summary>
      <div className="mt-2 space-y-2 text-slate-500 dark:text-slate-400">
        <p>
          Grounded in <strong>{m.retrieved?.length || 0}</strong> catalog products via
          semantic search{m.aggregate ? ', with exact figures computed in Python.' : '.'}
        </p>
        {m.retrieved?.length > 0 && (
          <p>
            <span className="font-medium">Retrieved:</span> {m.retrieved.join(', ')}
          </p>
        )}
        {m.facts && (
          <div>
            <span className="font-medium">Computed facts:</span>
            <pre className="mt-1 whitespace-pre-wrap rounded-lg bg-white p-2 font-mono text-[11px] leading-snug text-slate-600 dark:bg-slate-950 dark:text-slate-300">
              {m.facts}
            </pre>
          </div>
        )}
      </div>
    </details>
  )
}

export default function Chat() {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [suggestions, setSuggestions] = useState([])
  const bottomRef = useRef(null)

  useEffect(() => {
    fetch('/api/chat/suggestions')
      .then((r) => r.json())
      .then((d) => setSuggestions(d.suggestions || []))
      .catch(() => {})
  }, [])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  // Update the last message (the streaming assistant one) in place.
  function patchLast(patch) {
    setMessages((msgs) => {
      const next = msgs.slice()
      const last = { ...next[next.length - 1] }
      next[next.length - 1] = typeof patch === 'function' ? patch(last) : { ...last, ...patch }
      return next
    })
  }

  async function ask(query) {
    const q = query.trim()
    if (!q || loading) return

    // Build conversation context from what's already on screen (no server storage).
    const history = messages
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.text }))
      .filter((t) => t.content)
    const lastAssistant = [...messages]
      .reverse()
      .find((m) => m.role === 'assistant' && m.products?.length)
    const priorProducts = lastAssistant ? lastAssistant.products.map((p) => p.name) : []

    setInput('')
    setLoading(true)
    setMessages((m) => [
      ...m,
      { role: 'user', text: q },
      { role: 'assistant', text: '', products: [], facts: '', retrieved: [], aggregate: false, streaming: true },
    ])

    try {
      const res = await fetch('/api/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: q, history, prior_products: priorProducts }),
      })
      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })

        let idx
        while ((idx = buffer.indexOf('\n\n')) !== -1) {
          const rawEvent = buffer.slice(0, idx)
          buffer = buffer.slice(idx + 2)
          handleEvent(rawEvent)
        }
      }
    } catch {
      patchLast({ text: 'Network error. Is the backend running?', streaming: false })
    } finally {
      patchLast({ streaming: false })
      setLoading(false)
    }
  }

  function handleEvent(rawEvent) {
    let event = 'message'
    let data = ''
    for (const line of rawEvent.split('\n')) {
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) data += line.slice(5).trim()
    }
    if (!data) return

    if (event === 'meta') {
      const meta = JSON.parse(data)
      patchLast({
        products: meta.products || [],
        facts: meta.facts || '',
        retrieved: meta.retrieved || [],
        aggregate: !!meta.aggregate,
      })
    } else if (event === 'token') {
      const chunk = JSON.parse(data) // data is a JSON-encoded string
      patchLast((last) => ({ ...last, text: last.text + chunk }))
    }
  }

  return (
    <div className="flex h-[calc(100vh-8.5rem)] flex-col animate-fade-up">
      <header className="mb-4">
        <h1 className="text-2xl font-bold tracking-tight">Sourcing Assistant</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Ask about products from your embedded catalog.
        </p>
      </header>

      <div className="scroll-soft flex-1 space-y-4 overflow-y-auto rounded-2xl border border-slate-200 bg-white p-4 shadow-soft transition-colors dark:border-slate-800 dark:bg-slate-900 dark:shadow-soft-dark">
        {messages.length === 0 && (
          <div className="flex h-full items-center justify-center px-6 text-center text-sm text-slate-400 dark:text-slate-500">
            {suggestions.length
              ? 'Ask about your catalog — or tap a suggestion below.'
              : 'Generate a catalog on the Products page, then ask away.'}
          </div>
        )}

        {messages.map((m, i) =>
          m.role === 'user' ? (
            <div key={i} className="flex justify-end">
              <div className="max-w-[85%] animate-fade-up rounded-2xl rounded-br-md bg-indigo-600 px-4 py-2.5 text-sm text-white shadow-sm">
                {m.text}
              </div>
            </div>
          ) : (
            <div key={i} className="flex justify-start">
              <div className="max-w-[90%] animate-fade-up">
                <div className="rounded-2xl rounded-bl-md bg-slate-100 px-4 py-2.5 text-sm leading-relaxed text-slate-800 shadow-sm dark:bg-slate-800 dark:text-slate-100">
                  {m.text ? (
                    <ReactMarkdown remarkPlugins={[remarkGfm]} components={MD}>
                      {m.text}
                    </ReactMarkdown>
                  ) : (
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2 w-2 animate-bounce rounded-full bg-slate-400 [animation-delay:-0.3s]" />
                      <span className="h-2 w-2 animate-bounce rounded-full bg-slate-400 [animation-delay:-0.15s]" />
                      <span className="h-2 w-2 animate-bounce rounded-full bg-slate-400" />
                    </span>
                  )}
                  {m.streaming && m.text && (
                    <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-slate-400 align-middle" />
                  )}
                </div>

                {m.products?.length > 0 && (
                  <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {m.products.map((p) => (
                      <ProductCard key={p.id ?? p.name} p={p} />
                    ))}
                  </div>
                )}

                <WhyPanel m={m} />
              </div>
            </div>
          )
        )}
        <div ref={bottomRef} />
      </div>

      {suggestions.length > 0 && (
        <div className="scroll-soft mt-3 flex gap-2 overflow-x-auto pb-1">
          {suggestions.map((s) => (
            <button
              key={s}
              onClick={() => ask(s)}
              disabled={loading}
              className="shrink-0 rounded-full border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 transition-all hover:border-indigo-400 hover:text-indigo-600 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:border-indigo-500"
            >
              {s}
            </button>
          ))}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault()
          ask(input)
        }}
        className="mt-3 flex gap-2"
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about a product…"
          className="flex-1 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm text-slate-900 shadow-sm transition-colors placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:placeholder:text-slate-500"
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          className="rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-all hover:bg-indigo-700 hover:shadow-md active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50"
        >
          Send
        </button>
      </form>
    </div>
  )
}
