import { useState } from 'react'
import axios from 'axios'
import {
  Search,
  ChevronDown,
  ExternalLink,
  Loader2,
  AlertCircle,
  Layers,
  Zap,
  Database,
} from 'lucide-react'

const SOURCE_CONFIG = {
  hybrid: {
    label: 'Hybrid',
    icon: Layers,
    className: 'badge-green',
  },
  bm25: {
    label: 'BM25',
    icon: Zap,
    className: 'badge-blue',
  },
  dense: {
    label: 'Dense',
    icon: Database,
    className: 'badge-yellow',
  },
}

function ResultCard({ result, index }) {
  const [expanded, setExpanded] = useState(false)
  const source = SOURCE_CONFIG[result.retrieval_source] || SOURCE_CONFIG.hybrid
  const SourceIcon = source.icon
  const scorePercent = Math.round(Math.min(Math.max(result.score, 0), 1) * 100)

  const snippet = expanded ? result.text : result.text.slice(0, 300) + (result.text.length > 300 ? '…' : '')

  return (
    <div className="card p-4 space-y-3">
      {/* Header */}
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3 flex-1 min-w-0">
          <div className="flex-shrink-0 w-7 h-7 rounded-full bg-indigo-900/50 border border-indigo-800 flex items-center justify-center text-xs font-bold text-indigo-400">
            {index + 1}
          </div>
          <div className="min-w-0">
            <div className="font-medium text-white text-sm truncate">
              {result.metadata.page_title || 'Unknown Page'}
            </div>
            {result.metadata.section_title && (
              <div className="text-xs text-gray-400 truncate">
                § {result.metadata.section_title}
              </div>
            )}
          </div>
        </div>
        <div className="flex items-center gap-2 flex-shrink-0">
          <span className={`${source.className} flex items-center gap-1`}>
            <SourceIcon className="w-3 h-3" />
            {source.label}
          </span>
          <div className="text-xs text-gray-500 tabular-nums">
            {scorePercent > 0 ? `${scorePercent}%` : result.score.toFixed(3)}
          </div>
        </div>
      </div>

      {/* Score bar */}
      <div className="h-1 bg-gray-800 rounded-full overflow-hidden">
        <div
          className="h-full bg-indigo-500 rounded-full"
          style={{ width: `${Math.max(scorePercent, 3)}%` }}
        />
      </div>

      {/* Text */}
      <div className="text-sm text-gray-300 leading-relaxed">
        {snippet}
        {result.text.length > 300 && (
          <button
            className="text-indigo-400 hover:text-indigo-300 ml-1 text-xs"
            onClick={() => setExpanded(!expanded)}
          >
            {expanded ? 'Show less' : 'Show more'}
          </button>
        )}
      </div>

      {/* Footer */}
      <div className="flex items-center justify-between pt-1 border-t border-gray-800">
        <div className="flex flex-wrap gap-1">
          {(result.metadata.categories || []).slice(0, 4).map((cat) => (
            <span key={cat} className="badge-gray text-xs">
              {cat}
            </span>
          ))}
        </div>
        {result.metadata.page_url && (
          <a
            href={result.metadata.page_url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1 text-xs text-indigo-400 hover:text-indigo-300 flex-shrink-0 ml-2"
          >
            Source <ExternalLink className="w-3 h-3" />
          </a>
        )}
      </div>
    </div>
  )
}

export default function SearchPanel({ wikis }) {
  const [selectedWikiId, setSelectedWikiId] = useState('')
  const [query, setQuery] = useState('')
  const [topK, setTopK] = useState(5)
  const [categoryInput, setCategoryInput] = useState('')
  const [categories, setCategories] = useState([])
  const [results, setResults] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const addCategory = (e) => {
    if (e.key === 'Enter' && categoryInput.trim()) {
      e.preventDefault()
      const cat = categoryInput.trim()
      if (!categories.includes(cat)) {
        setCategories([...categories, cat])
      }
      setCategoryInput('')
    }
  }

  const removeCategory = (cat) => {
    setCategories(categories.filter((c) => c !== cat))
  }

  const handleSearch = async (e) => {
    e.preventDefault()
    if (!selectedWikiId || !query.trim()) return

    setError('')
    setLoading(true)
    setResults(null)

    try {
      const res = await axios.post('/api/search', {
        query: query.trim(),
        wiki_id: selectedWikiId,
        top_k: topK,
        filters: categories.length > 0 ? { categories } : null,
      })
      setResults(res.data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Search failed. Make sure the wiki has been scraped.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-white">Search Tester</h2>
        <p className="text-sm text-gray-400 mt-0.5">
          Test hybrid BM25 + dense retrieval with cross-encoder reranking
        </p>
      </div>

      {/* Search form */}
      <div className="card p-5 space-y-4">
        <form onSubmit={handleSearch} className="space-y-4">
          {/* Wiki + Query row */}
          <div className="flex flex-col sm:flex-row gap-3">
            <div className="sm:w-56 flex-shrink-0">
              <label className="block text-xs font-medium text-gray-400 mb-1">Wiki</label>
              <div className="relative">
                <select
                  className="input appearance-none pr-8 cursor-pointer"
                  value={selectedWikiId}
                  onChange={(e) => setSelectedWikiId(e.target.value)}
                >
                  <option value="">Choose wiki…</option>
                  {wikis.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name}
                    </option>
                  ))}
                </select>
                <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500 pointer-events-none" />
              </div>
            </div>
            <div className="flex-1">
              <label className="block text-xs font-medium text-gray-400 mb-1">Query</label>
              <input
                className="input"
                placeholder="Enter your search query…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
          </div>

          {/* Top-K slider */}
          <div>
            <label className="block text-xs font-medium text-gray-400 mb-2">
              Top-K Results: <span className="text-white font-semibold">{topK}</span>
            </label>
            <input
              type="range"
              min={1}
              max={20}
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="w-full h-1.5 bg-gray-700 rounded-full appearance-none cursor-pointer accent-indigo-500"
            />
            <div className="flex justify-between text-xs text-gray-600 mt-1">
              <span>1</span>
              <span>20</span>
            </div>
          </div>

          {/* Category filter */}
          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1">
              Category Filter{' '}
              <span className="text-gray-600 font-normal">(optional — press Enter to add)</span>
            </label>
            <input
              className="input"
              placeholder="e.g. Champions, Items…"
              value={categoryInput}
              onChange={(e) => setCategoryInput(e.target.value)}
              onKeyDown={addCategory}
            />
            {categories.length > 0 && (
              <div className="flex flex-wrap gap-1.5 mt-2">
                {categories.map((cat) => (
                  <span
                    key={cat}
                    className="inline-flex items-center gap-1 badge-blue text-xs cursor-pointer hover:bg-red-900/40 hover:text-red-400 transition-colors"
                    onClick={() => removeCategory(cat)}
                  >
                    {cat}
                    <span className="text-xs">×</span>
                  </span>
                ))}
              </div>
            )}
          </div>

          {error && (
            <div className="flex items-center gap-2 text-red-400 text-sm bg-red-900/20 border border-red-800 rounded-lg px-3 py-2">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              {error}
            </div>
          )}

          <button
            type="submit"
            className="btn-primary w-full justify-center"
            disabled={!selectedWikiId || !query.trim() || loading}
          >
            {loading ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Search className="w-4 h-4" />
            )}
            Search
          </button>
        </form>
      </div>

      {/* Results */}
      {results && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-medium text-gray-300">
              {results.total_found} result{results.total_found !== 1 ? 's' : ''} for{' '}
              <span className="text-white">"{results.query}"</span>
            </h3>
            <div className="flex items-center gap-3 text-xs text-gray-500">
              <span className="flex items-center gap-1">
                <Layers className="w-3 h-3 text-emerald-400" /> Hybrid
              </span>
              <span className="flex items-center gap-1">
                <Zap className="w-3 h-3 text-blue-400" /> BM25
              </span>
              <span className="flex items-center gap-1">
                <Database className="w-3 h-3 text-yellow-400" /> Dense
              </span>
            </div>
          </div>

          {results.results.length === 0 ? (
            <div className="card text-center py-10 text-gray-500 text-sm">
              No results found. Try a different query or ensure the wiki has been scraped.
            </div>
          ) : (
            <div className="space-y-3">
              {results.results.map((result, i) => (
                <ResultCard key={i} result={result} index={i} />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
