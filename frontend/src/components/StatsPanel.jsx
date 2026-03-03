import { useState, useCallback } from 'react'
import axios from 'axios'
import {
  BarChart3,
  RefreshCw,
  FileText,
  Layers,
  Hash,
  Tag,
  HardDrive,
  Clock,
  AlertCircle,
  ChevronDown,
} from 'lucide-react'

function StatCard({ icon: Icon, label, value, sub, color = 'indigo' }) {
  const colorMap = {
    indigo: 'text-indigo-400 bg-indigo-900/30 border-indigo-800',
    emerald: 'text-emerald-400 bg-emerald-900/30 border-emerald-800',
    yellow: 'text-yellow-400 bg-yellow-900/30 border-yellow-800',
    blue: 'text-blue-400 bg-blue-900/30 border-blue-800',
  }
  return (
    <div className="card p-4 flex items-start gap-3">
      <div className={`p-2.5 rounded-lg border ${colorMap[color]}`}>
        <Icon className="w-4 h-4" />
      </div>
      <div>
        <div className="text-xs text-gray-500 font-medium">{label}</div>
        <div className="text-xl font-bold text-white tabular-nums mt-0.5">{value}</div>
        {sub && <div className="text-xs text-gray-500 mt-0.5">{sub}</div>}
      </div>
    </div>
  )
}

function CategoryBar({ category, count, max }) {
  const pct = max > 0 ? (count / max) * 100 : 0
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs">
        <span className="text-gray-300 truncate max-w-[70%]">{category}</span>
        <span className="text-gray-500 tabular-nums">{count.toLocaleString()}</span>
      </div>
      <div className="h-1.5 bg-gray-800 rounded-full overflow-hidden">
        <div
          className="h-full bg-indigo-500 rounded-full"
          style={{ width: `${Math.max(pct, 2)}%` }}
        />
      </div>
    </div>
  )
}

function WikiStatsCard({ wiki, stats, loading, error }) {
  if (loading) {
    return (
      <div className="card p-6 text-center">
        <RefreshCw className="w-5 h-5 animate-spin text-indigo-400 mx-auto mb-2" />
        <p className="text-sm text-gray-500">Loading stats…</p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="card p-4 flex items-center gap-2 text-red-400 text-sm">
        <AlertCircle className="w-4 h-4 flex-shrink-0" />
        {error}
      </div>
    )
  }

  if (!stats) return null

  const maxCat = stats.top_categories[0]?.count || 1

  return (
    <div className="space-y-4">
      <div>
        <h3 className="text-base font-semibold text-white">{wiki.name}</h3>
        <p className="text-xs text-gray-500 truncate">{wiki.base_url}</p>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <StatCard
          icon={Layers}
          label="Total Chunks"
          value={stats.total_chunks.toLocaleString()}
          color="indigo"
        />
        <StatCard
          icon={FileText}
          label="Total Pages"
          value={stats.total_pages.toLocaleString()}
          color="emerald"
        />
        <StatCard
          icon={Hash}
          label="Avg Chunk Size"
          value={`${stats.avg_chunk_size}`}
          sub="tokens"
          color="yellow"
        />
        <StatCard
          icon={HardDrive}
          label="Storage"
          value={`${stats.collection_size_mb} MB`}
          sub="ChromaDB"
          color="blue"
        />
      </div>

      {stats.last_scraped && (
        <div className="flex items-center gap-2 text-xs text-gray-500">
          <Clock className="w-3.5 h-3.5" />
          Last scraped: {new Date(stats.last_scraped).toLocaleString()}
        </div>
      )}

      {stats.top_categories.length > 0 && (
        <div className="card p-4 space-y-3">
          <div className="flex items-center gap-2">
            <Tag className="w-4 h-4 text-gray-400" />
            <span className="text-sm font-medium text-gray-300">Top Categories</span>
          </div>
          <div className="space-y-2.5">
            {stats.top_categories.map((item) => (
              <CategoryBar
                key={item.category}
                category={item.category}
                count={item.count}
                max={maxCat}
              />
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

export default function StatsPanel({ wikis }) {
  const [selectedWikiId, setSelectedWikiId] = useState('')
  const [statsMap, setStatsMap] = useState({})
  const [loadingMap, setLoadingMap] = useState({})
  const [errorMap, setErrorMap] = useState({})

  const fetchStats = useCallback(async (wikiId) => {
    setLoadingMap((prev) => ({ ...prev, [wikiId]: true }))
    setErrorMap((prev) => ({ ...prev, [wikiId]: '' }))
    try {
      const res = await axios.get(`/api/stats/${wikiId}`)
      setStatsMap((prev) => ({ ...prev, [wikiId]: res.data }))
    } catch (err) {
      setErrorMap((prev) => ({
        ...prev,
        [wikiId]: err.response?.data?.detail || 'Failed to load stats.',
      }))
    } finally {
      setLoadingMap((prev) => ({ ...prev, [wikiId]: false }))
    }
  }, [])

  const handleWikiSelect = (wikiId) => {
    setSelectedWikiId(wikiId)
    if (wikiId && !statsMap[wikiId]) {
      fetchStats(wikiId)
    }
  }

  const selectedWiki = wikis.find((w) => w.id === selectedWikiId)

  // Aggregate totals across all wikis with stats loaded
  const allStats = Object.values(statsMap)
  const totalChunks = allStats.reduce((s, st) => s + st.total_chunks, 0)
  const totalPages = allStats.reduce((s, st) => s + st.total_pages, 0)
  const totalStorageMb = allStats.reduce((s, st) => s + st.collection_size_mb, 0)

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-white">Stats</h2>
        <p className="text-sm text-gray-400 mt-0.5">
          Collection statistics and storage overview
        </p>
      </div>

      {/* Aggregate overview */}
      {wikis.length > 0 && (
        <div className="grid grid-cols-3 gap-3">
          <StatCard
            icon={BarChart3}
            label="Total Wikis"
            value={wikis.length}
            color="indigo"
          />
          <StatCard
            icon={Layers}
            label="Total Chunks"
            value={totalChunks.toLocaleString()}
            sub="across all wikis"
            color="emerald"
          />
          <StatCard
            icon={HardDrive}
            label="Total Storage"
            value={`${totalStorageMb.toFixed(1)} MB`}
            sub="ChromaDB"
            color="blue"
          />
        </div>
      )}

      {/* Wiki selector */}
      <div className="card p-5">
        <div className="flex flex-col sm:flex-row gap-3">
          <div className="flex-1">
            <label className="block text-xs font-medium text-gray-400 mb-1">
              Select Wiki for Detailed Stats
            </label>
            <div className="relative">
              <select
                className="input appearance-none pr-8 cursor-pointer"
                value={selectedWikiId}
                onChange={(e) => handleWikiSelect(e.target.value)}
              >
                <option value="">Choose a wiki…</option>
                {wikis.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name}
                  </option>
                ))}
              </select>
              <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500 pointer-events-none" />
            </div>
          </div>
          {selectedWikiId && (
            <div className="flex items-end">
              <button
                className="btn-ghost"
                onClick={() => fetchStats(selectedWikiId)}
                disabled={loadingMap[selectedWikiId]}
              >
                <RefreshCw
                  className={`w-4 h-4 ${loadingMap[selectedWikiId] ? 'animate-spin' : ''}`}
                />
                Refresh
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Detailed stats */}
      {selectedWiki && (
        <div className="card p-5">
          <WikiStatsCard
            wiki={selectedWiki}
            stats={statsMap[selectedWikiId]}
            loading={loadingMap[selectedWikiId]}
            error={errorMap[selectedWikiId]}
          />
        </div>
      )}

      {wikis.length === 0 && (
        <div className="card text-center py-16 text-gray-500">
          <BarChart3 className="w-10 h-10 mx-auto mb-3 opacity-30" />
          <p className="text-sm">No wikis registered yet.</p>
          <p className="text-xs mt-1">Add and scrape a wiki to see stats here.</p>
        </div>
      )}
    </div>
  )
}
