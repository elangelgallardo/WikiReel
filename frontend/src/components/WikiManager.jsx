import { useState, useEffect, useCallback } from 'react'
import axios from 'axios'
import { Plus, Trash2, RefreshCw, Globe, AlertCircle, X } from 'lucide-react'

const STATUS_BADGE = {
  not_scraped: 'badge-gray',
  scraping: 'badge-yellow',
  ready: 'badge-green',
  failed: 'badge-red',
}

const STATUS_LABEL = {
  not_scraped: 'Not Scraped',
  scraping: 'Scraping…',
  ready: 'Ready',
  failed: 'Failed',
}

function ConfirmModal({ wiki, onConfirm, onCancel }) {
  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50">
      <div className="card p-6 w-full max-w-md mx-4">
        <div className="flex items-start gap-3 mb-4">
          <AlertCircle className="w-5 h-5 text-red-400 flex-shrink-0 mt-0.5" />
          <div>
            <h3 className="font-semibold text-white">Delete Wiki</h3>
            <p className="text-sm text-gray-400 mt-1">
              Are you sure you want to delete <span className="text-white font-medium">{wiki.name}</span>?
              This will permanently remove all scraped data, embeddings, and indexes.
            </p>
          </div>
        </div>
        <div className="flex justify-end gap-2">
          <button className="btn-ghost" onClick={onCancel}>
            Cancel
          </button>
          <button className="btn-danger" onClick={onConfirm}>
            <Trash2 className="w-4 h-4" />
            Delete
          </button>
        </div>
      </div>
    </div>
  )
}

function AddWikiForm({ onAdd, onCancel }) {
  const [name, setName] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const validateUrl = (url) => {
    try {
      const u = new URL(url)
      return u.hostname.includes('fandom.com') || u.hostname.includes('wikia.com') || true
    } catch {
      return false
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')

    if (!name.trim()) {
      setError('Wiki name is required.')
      return
    }
    if (!validateUrl(baseUrl)) {
      setError('Please enter a valid URL (e.g. https://leagueoflegends.fandom.com/wiki/)')
      return
    }

    setLoading(true)
    try {
      const res = await axios.post('/api/wikis', { name: name.trim(), base_url: baseUrl.trim() })
      onAdd(res.data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to add wiki.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="card p-5">
      <div className="flex items-center justify-between mb-4">
        <h3 className="font-semibold text-white flex items-center gap-2">
          <Plus className="w-4 h-4 text-indigo-400" />
          Add New Wiki
        </h3>
        <button onClick={onCancel} className="text-gray-500 hover:text-gray-300 transition-colors">
          <X className="w-4 h-4" />
        </button>
      </div>

      <form onSubmit={handleSubmit} className="space-y-3">
        <div>
          <label className="block text-xs font-medium text-gray-400 mb-1">Wiki Name</label>
          <input
            className="input"
            placeholder="e.g. League of Legends"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-400 mb-1">Fandom Base URL</label>
          <input
            className="input"
            placeholder="https://leagueoflegends.fandom.com/wiki/"
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
          />
          <p className="text-xs text-gray-500 mt-1">
            Must be a Fandom/Wikia wiki URL ending in /wiki/
          </p>
        </div>

        {error && (
          <div className="flex items-center gap-2 text-red-400 text-sm bg-red-900/20 border border-red-800 rounded-lg px-3 py-2">
            <AlertCircle className="w-4 h-4 flex-shrink-0" />
            {error}
          </div>
        )}

        <div className="flex justify-end gap-2 pt-1">
          <button type="button" className="btn-ghost" onClick={onCancel}>
            Cancel
          </button>
          <button type="submit" className="btn-primary" disabled={loading}>
            {loading ? (
              <RefreshCw className="w-4 h-4 animate-spin" />
            ) : (
              <Plus className="w-4 h-4" />
            )}
            Add Wiki
          </button>
        </div>
      </form>
    </div>
  )
}

export default function WikiManager({ wikis, onWikisChange }) {
  const [showForm, setShowForm] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const fetchWikis = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const res = await axios.get('/api/wikis')
      onWikisChange(res.data)
    } catch (err) {
      setError('Failed to load wikis.')
    } finally {
      setLoading(false)
    }
  }, [onWikisChange])

  useEffect(() => {
    fetchWikis()
  }, [fetchWikis])

  const handleAdd = (wiki) => {
    onWikisChange([...wikis, wiki])
    setShowForm(false)
  }

  const handleDelete = async () => {
    if (!deleteTarget) return
    try {
      await axios.delete(`/api/wikis/${deleteTarget.id}`)
      onWikisChange(wikis.filter((w) => w.id !== deleteTarget.id))
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to delete wiki.')
    } finally {
      setDeleteTarget(null)
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold text-white">Wiki Manager</h2>
          <p className="text-sm text-gray-400 mt-0.5">
            Register and manage Fandom wikis for RAG ingestion
          </p>
        </div>
        <div className="flex gap-2">
          <button className="btn-ghost" onClick={fetchWikis} disabled={loading}>
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          <button
            className="btn-primary"
            onClick={() => setShowForm(true)}
            disabled={showForm}
          >
            <Plus className="w-4 h-4" />
            Add Wiki
          </button>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 text-red-400 text-sm bg-red-900/20 border border-red-800 rounded-lg px-4 py-3">
          <AlertCircle className="w-4 h-4 flex-shrink-0" />
          {error}
        </div>
      )}

      {/* Add form */}
      {showForm && (
        <AddWikiForm onAdd={handleAdd} onCancel={() => setShowForm(false)} />
      )}

      {/* Table */}
      <div className="card overflow-hidden">
        {wikis.length === 0 ? (
          <div className="text-center py-16 text-gray-500">
            <Globe className="w-10 h-10 mx-auto mb-3 opacity-30" />
            <p className="text-sm">No wikis registered yet.</p>
            <p className="text-xs mt-1">Click "Add Wiki" to get started.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-800 text-left">
                  <th className="px-4 py-3 text-xs font-medium text-gray-400 uppercase tracking-wider">
                    Wiki
                  </th>
                  <th className="px-4 py-3 text-xs font-medium text-gray-400 uppercase tracking-wider">
                    Status
                  </th>
                  <th className="px-4 py-3 text-xs font-medium text-gray-400 uppercase tracking-wider">
                    Chunks
                  </th>
                  <th className="px-4 py-3 text-xs font-medium text-gray-400 uppercase tracking-wider">
                    Pages
                  </th>
                  <th className="px-4 py-3 text-xs font-medium text-gray-400 uppercase tracking-wider">
                    Added
                  </th>
                  <th className="px-4 py-3"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800">
                {wikis.map((wiki) => (
                  <tr key={wiki.id} className="hover:bg-gray-800/40 transition-colors">
                    <td className="px-4 py-3">
                      <div>
                        <div className="font-medium text-white">{wiki.name}</div>
                        <a
                          href={wiki.base_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-xs text-indigo-400 hover:text-indigo-300 truncate max-w-xs block"
                        >
                          {wiki.base_url}
                        </a>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span className={STATUS_BADGE[wiki.status] || 'badge-gray'}>
                        {STATUS_LABEL[wiki.status] || wiki.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-gray-300 tabular-nums">
                      {wiki.chunk_count.toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-gray-300 tabular-nums">
                      {wiki.page_count.toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-gray-400 text-xs">
                      {new Date(wiki.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-4 py-3">
                      <button
                        className="text-gray-600 hover:text-red-400 transition-colors p-1 rounded"
                        onClick={() => setDeleteTarget(wiki)}
                        title="Delete wiki"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Delete confirmation modal */}
      {deleteTarget && (
        <ConfirmModal
          wiki={deleteTarget}
          onConfirm={handleDelete}
          onCancel={() => setDeleteTarget(null)}
        />
      )}
    </div>
  )
}
