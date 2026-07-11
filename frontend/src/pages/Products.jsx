import { useEffect, useState } from 'react'

export default function Products() {
  const [categories, setCategories] = useState([])
  const [selected, setSelected] = useState(new Set())
  const [products, setProducts] = useState([])
  const [total, setTotal] = useState(0)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [suggesting, setSuggesting] = useState(false)
  const [generating, setGenerating] = useState(false)

  useEffect(() => {
    fetch('/api/products')
      .then((r) => r.json())
      .then((d) => {
        setProducts(d.products || [])
        setTotal(d.total || 0)
      })
      .catch(() => {})
  }, [])

  async function suggestCategories() {
    setSuggesting(true)
    setError('')
    try {
      const res = await fetch('/api/suggest-categories', { method: 'POST' })
      const data = await res.json()
      setCategories(data.categories || [])
    } catch {
      setError('Could not fetch category suggestions.')
    } finally {
      setSuggesting(false)
    }
  }

  function toggle(cat) {
    setSelected((prev) => {
      const next = new Set(prev)
      next.has(cat) ? next.delete(cat) : next.add(cat)
      return next
    })
  }

  async function generate() {
    if (selected.size === 0) return
    setGenerating(true)
    setError('')
    setMessage('')
    try {
      const res = await fetch('/api/generate-products', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ categories: [...selected], count_per_category: 5 }),
      })
      const data = await res.json()
      setMessage(data.message)
      const all = await (await fetch('/api/products')).json()
      setProducts(all.products || [])
      setTotal(all.total || 0)
    } catch {
      setError('Generation failed. Is the backend running?')
    } finally {
      setGenerating(false)
    }
  }

  async function clearCatalog() {
    setError('')
    setMessage('')
    try {
      const res = await fetch('/api/products', { method: 'DELETE' })
      const data = await res.json()
      setProducts([])
      setTotal(0)
      setMessage(data.message)
    } catch {
      setError('Could not clear the catalog.')
    }
  }

  return (
    <div className="animate-fade-up">
      <header className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight">Product Catalog</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Get AI category ideas, pick a few, and generate a fresh batch. Products
          accumulate into the chatbot’s knowledge base.
        </p>
      </header>

      {/* Step 1: categories */}
      <section className="mb-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-soft transition-colors dark:border-slate-800 dark:bg-slate-900 dark:shadow-soft-dark">
        <div className="mb-3 flex items-center justify-between gap-3">
          <h2 className="text-sm font-semibold text-slate-700 dark:text-slate-200">
            1. Pick categories {selected.size > 0 && (
              <span className="text-indigo-500 dark:text-indigo-400">({selected.size} selected)</span>
            )}
          </h2>
          <button
            onClick={suggestCategories}
            disabled={suggesting}
            className="shrink-0 rounded-full border border-indigo-200 bg-indigo-50 px-3.5 py-1.5 text-xs font-semibold text-indigo-700 transition-colors hover:bg-indigo-100 disabled:opacity-60 dark:border-indigo-500/30 dark:bg-indigo-500/10 dark:text-indigo-300 dark:hover:bg-indigo-500/20"
          >
            {suggesting ? 'Thinking…' : categories.length ? '↻ Refresh ideas' : '✨ Suggest Categories'}
          </button>
        </div>

        {categories.length === 0 ? (
          <p className="text-xs text-slate-400 dark:text-slate-500">
            Click “Suggest Categories” to get AI-generated ideas.
          </p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {categories.map((cat) => {
              const isOn = selected.has(cat)
              return (
                <button
                  key={cat}
                  onClick={() => toggle(cat)}
                  className={`rounded-full border px-3 py-1.5 text-xs font-medium transition-all duration-200 ${
                    isOn
                      ? 'border-indigo-600 bg-indigo-600 text-white shadow-sm'
                      : 'border-slate-300 bg-white text-slate-600 hover:border-indigo-400 hover:text-indigo-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:border-indigo-500'
                  }`}
                >
                  {isOn ? '✓ ' : ''}
                  {cat}
                </button>
              )
            })}
          </div>
        )}
      </section>

      {/* Step 2: actions */}
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <button
          onClick={generate}
          disabled={generating || selected.size === 0}
          className="rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-all hover:bg-indigo-700 hover:shadow-md active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50"
        >
          {generating ? 'Generating…' : `Generate Products${selected.size ? ` (${selected.size} × 5)` : ''}`}
        </button>
        <span className="text-sm text-slate-500 dark:text-slate-400">
          {total} product{total === 1 ? '' : 's'} in catalog
        </span>
        {total > 0 && (
          <button
            onClick={clearCatalog}
            className="ml-auto rounded-xl border border-red-200 bg-red-50 px-3.5 py-2 text-xs font-semibold text-red-700 transition-colors hover:bg-red-100 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300 dark:hover:bg-red-500/20"
          >
            Clear Catalog
          </button>
        )}
      </div>

      {message && (
        <div className="mb-6 animate-fade-up rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300">
          ✅ {message}
        </div>
      )}
      {error && (
        <div className="mb-6 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
          {error}
        </div>
      )}

      {products.length === 0 && !message && (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white py-16 text-center text-sm text-slate-400 shadow-soft dark:border-slate-700 dark:bg-slate-900/60 dark:text-slate-500 dark:shadow-soft-dark">
          No products yet. Suggest categories, select some, then generate.
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {products.map((p) => (
          <div
            key={p.id}
            className="group flex flex-col rounded-2xl border border-slate-200 bg-white p-4 shadow-soft transition-all duration-200 hover:-translate-y-0.5 hover:border-indigo-300 hover:shadow-md dark:border-slate-800 dark:bg-slate-900 dark:shadow-soft-dark dark:hover:border-indigo-500/50"
          >
            <div className="mb-2 flex items-start justify-between gap-2">
              <h3 className="font-semibold leading-tight">{p.name}</h3>
              <span className="whitespace-nowrap rounded-full bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">
                {p.category}
              </span>
            </div>
            <p className="mb-3 line-clamp-2 text-xs text-slate-500 dark:text-slate-400">
              {p.description}
            </p>
            <div className="mt-auto grid grid-cols-2 gap-y-1 border-t border-slate-100 pt-3 text-xs text-slate-600 dark:border-slate-800 dark:text-slate-300">
              <span className="text-sm font-bold text-slate-900 dark:text-slate-50">${p.price}</span>
              <span className="text-right font-medium text-emerald-600 dark:text-emerald-400">
                {p.margin_percent}% margin
              </span>
              <span>🚚 {p.shipping_days}d</span>
              <span className="text-right">Stock: {p.stock}</span>
              <span className="col-span-2 truncate pt-0.5 text-slate-400 dark:text-slate-500">
                {p.supplier}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
