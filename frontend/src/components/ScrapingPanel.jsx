import { useState, useEffect, useRef, useCallback } from 'react'
import axios from 'axios'
import {
  Play,
  Square,
  RefreshCw,
  Terminal,
  ChevronDown,
  AlertCircle,
  CheckCircle2,
  Clock,
  XCircle,
} from 'lucide-react'

const JOB_STATUS_BADGE = {
  running: 'badge-yellow',
  completed: 'badge-green',
  failed: 'badge-red',
  stopped: 'badge-gray',
  pending: 'badge-blue',
}

const JOB_STATUS_ICON = {
  running: RefreshCw,
  completed: CheckCircle2,
  failed: XCircle,
  stopped: Square,
  pending: Clock,
}

function ProgressBar({ scraped, total }) {
  const pct = total > 0 ? Math.round((scraped / total) * 100) : 0
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs text-gray-400">
        <span>{scraped.toLocaleString()} / {total.toLocaleString()} pages</span>
        <span>{pct}%</span>
      </div>
      <div className="h-2 bg-gray-800 rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-300 ${
            pct < 100 ? 'progress-shimmer' : 'bg-emerald-500'
          }`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  )
}

export default function ScrapingPanel({ wikis, onWikisChange }) {
  const [selectedWikiId, setSelectedWikiId] = useState('')
  const [jobStatus, setJobStatus] = useState(null)
  const [jobs, setJobs] = useState([])
  const [logs, setLogs] = useState([])
  const [isRunning, setIsRunning] = useState(false)
  const [error, setError] = useState('')
  const [loadingAction, setLoadingAction] = useState(false)

  const wsRef = useRef(null)
  const logEndRef = useRef(null)
  const logsRef = useRef([])

  const scrollToBottom = () => {
    logEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [logs])

  const fetchJobs = useCallback(async () => {
    try {
      const res = await axios.get('/api/scrape/jobs')
      setJobs(res.data)
    } catch (err) {
      console.error('Failed to fetch jobs', err)
    }
  }, [])

  useEffect(() => {
    fetchJobs()
  }, [fetchJobs])

  // Refresh wikis list
  const refreshWikis = useCallback(async () => {
    try {
      const res = await axios.get('/api/wikis')
      onWikisChange(res.data)
    } catch {}
  }, [onWikisChange])

  const connectWS = useCallback(
    (wikiId) => {
      if (wsRef.current) {
        wsRef.current.close()
      }

      const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
      const host = window.location.host
      const ws = new WebSocket(`${protocol}://${host}/ws/scrape/${wikiId}`)
      wsRef.current = ws

      ws.onmessage = (event) => {
        const msg = JSON.parse(event.data)

        if (msg.type === 'progress') {
          setJobStatus({
            total: msg.total,
            scraped: msg.scraped,
            failed: msg.failed,
            current_page: msg.current_page,
            status: msg.status,
          })
          const entry = `[${new Date().toLocaleTimeString()}] ${msg.current_page} (${msg.scraped}/${msg.total})`
          logsRef.current = [...logsRef.current.slice(-499), entry]
          setLogs([...logsRef.current])

          if (msg.status === 'completed' || msg.status === 'stopped') {
            setIsRunning(false)
            fetchJobs()
            refreshWikis()
          }
        } else if (msg.type === 'page') {
          const entry = `[${new Date().toLocaleTimeString()}] ✓ ${msg.title} — ${msg.chunks} chunk(s)`
          logsRef.current = [...logsRef.current.slice(-499), entry]
          setLogs([...logsRef.current])
        } else if (msg.type === 'completed') {
          setIsRunning(false)
          fetchJobs()
          refreshWikis()
        } else if (msg.type === 'error') {
          const entry = `[${new Date().toLocaleTimeString()}] ERROR: ${msg.message}`
          logsRef.current = [...logsRef.current.slice(-499), entry]
          setLogs([...logsRef.current])
          setIsRunning(false)
          fetchJobs()
        }
      }

      ws.onerror = () => {
        const entry = `[${new Date().toLocaleTimeString()}] WebSocket connection error`
        logsRef.current = [...logsRef.current.slice(-499), entry]
        setLogs([...logsRef.current])
      }

      // Keep-alive ping
      const pingInterval = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send('ping')
        }
      }, 30000)

      ws.onclose = () => clearInterval(pingInterval)
    },
    [fetchJobs, refreshWikis]
  )

  useEffect(() => {
    if (selectedWikiId) {
      connectWS(selectedWikiId)
      setLogs([])
      logsRef.current = []
      setJobStatus(null)
    }
    return () => {
      wsRef.current?.close()
    }
  }, [selectedWikiId, connectWS])

  const handleStart = async () => {
    if (!selectedWikiId) return
    setError('')
    setLoadingAction(true)
    setLogs([])
    logsRef.current = []
    try {
      await axios.post(`/api/scrape/${selectedWikiId}/start`)
      setIsRunning(true)
      fetchJobs()
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to start scraping.')
    } finally {
      setLoadingAction(false)
    }
  }

  const handleStop = async () => {
    if (!selectedWikiId) return
    setLoadingAction(true)
    try {
      await axios.post(`/api/scrape/${selectedWikiId}/stop`)
      setIsRunning(false)
      fetchJobs()
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to stop scraping.')
    } finally {
      setLoadingAction(false)
    }
  }

  const selectedWiki = wikis.find((w) => w.id === selectedWikiId)

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-white">Scraping Panel</h2>
        <p className="text-sm text-gray-400 mt-0.5">
          Start and monitor wiki scraping jobs with real-time progress
        </p>
      </div>

      {/* Controls */}
      <div className="card p-5 space-y-4">
        <div className="flex flex-col sm:flex-row gap-3">
          {/* Wiki selector */}
          <div className="flex-1">
            <label className="block text-xs font-medium text-gray-400 mb-1">
              Select Wiki
            </label>
            <div className="relative">
              <select
                className="input appearance-none pr-8 cursor-pointer"
                value={selectedWikiId}
                onChange={(e) => setSelectedWikiId(e.target.value)}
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

          {/* Action buttons */}
          <div className="flex items-end gap-2">
            <button
              className="btn-primary"
              onClick={handleStart}
              disabled={!selectedWikiId || isRunning || loadingAction}
            >
              {loadingAction && !isRunning ? (
                <RefreshCw className="w-4 h-4 animate-spin" />
              ) : (
                <Play className="w-4 h-4" />
              )}
              Start Scraping
            </button>
            <button
              className="btn-danger"
              onClick={handleStop}
              disabled={!isRunning || loadingAction}
            >
              <Square className="w-4 h-4" />
              Stop
            </button>
          </div>
        </div>

        {error && (
          <div className="flex items-center gap-2 text-red-400 text-sm bg-red-900/20 border border-red-800 rounded-lg px-3 py-2">
            <AlertCircle className="w-4 h-4 flex-shrink-0" />
            {error}
          </div>
        )}

        {/* Progress */}
        {jobStatus && (
          <div className="space-y-3 pt-2 border-t border-gray-800">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-gray-300">
                {isRunning ? 'Scraping in progress…' : `Scrape ${jobStatus.status}`}
              </span>
              <span className="text-xs text-gray-500">
                {jobStatus.failed > 0 && (
                  <span className="text-red-400">{jobStatus.failed} failed</span>
                )}
              </span>
            </div>
            <ProgressBar scraped={jobStatus.scraped} total={jobStatus.total} />
            {jobStatus.current_page && (
              <p className="text-xs text-gray-500 truncate">
                Current: {jobStatus.current_page}
              </p>
            )}
          </div>
        )}
      </div>

      {/* Terminal log */}
      {selectedWikiId && (
        <div className="card overflow-hidden">
          <div className="flex items-center gap-2 px-4 py-3 border-b border-gray-800 bg-gray-900/50">
            <Terminal className="w-4 h-4 text-emerald-400" />
            <span className="text-sm font-medium text-gray-300">
              Live Scrape Log
            </span>
            {isRunning && (
              <span className="flex items-center gap-1 text-xs text-emerald-400 ml-auto">
                <span className="w-2 h-2 bg-emerald-400 rounded-full animate-pulse" />
                Live
              </span>
            )}
          </div>
          <div
            className="terminal bg-gray-950 h-64 overflow-y-auto p-4 font-mono text-xs"
          >
            {logs.length === 0 ? (
              <span className="text-gray-600">Waiting for scrape to start…</span>
            ) : (
              logs.map((line, i) => (
                <div
                  key={i}
                  className={`leading-relaxed ${
                    line.includes('ERROR')
                      ? 'text-red-400'
                      : line.includes('✓')
                      ? 'text-emerald-400'
                      : 'text-gray-400'
                  }`}
                >
                  {line}
                </div>
              ))
            )}
            <div ref={logEndRef} />
          </div>
        </div>
      )}

      {/* Job history */}
      <div className="card overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3 border-b border-gray-800">
          <h3 className="text-sm font-medium text-gray-300">Job History</h3>
          <button
            className="text-gray-500 hover:text-gray-300 transition-colors"
            onClick={fetchJobs}
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
        {jobs.length === 0 ? (
          <div className="text-center py-10 text-gray-600 text-sm">
            No jobs yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-800 text-left">
                  <th className="px-4 py-3 text-xs font-medium text-gray-400 uppercase">Wiki</th>
                  <th className="px-4 py-3 text-xs font-medium text-gray-400 uppercase">Status</th>
                  <th className="px-4 py-3 text-xs font-medium text-gray-400 uppercase">Pages</th>
                  <th className="px-4 py-3 text-xs font-medium text-gray-400 uppercase">Started</th>
                  <th className="px-4 py-3 text-xs font-medium text-gray-400 uppercase">Completed</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800">
                {jobs.map((job) => {
                  const StatusIcon = JOB_STATUS_ICON[job.status] || Clock
                  return (
                    <tr key={job.id} className="hover:bg-gray-800/40">
                      <td className="px-4 py-3 font-medium text-white">{job.wiki_name}</td>
                      <td className="px-4 py-3">
                        <span className={`${JOB_STATUS_BADGE[job.status] || 'badge-gray'} flex items-center gap-1 w-fit`}>
                          <StatusIcon
                            className={`w-3 h-3 ${job.status === 'running' ? 'animate-spin' : ''}`}
                          />
                          {job.status}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-gray-300 tabular-nums">
                        {job.scraped_pages} / {job.total_pages}
                        {job.failed_pages > 0 && (
                          <span className="text-red-400 ml-1">({job.failed_pages} failed)</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-gray-400 text-xs">
                        {job.started_at ? new Date(job.started_at).toLocaleString() : '—'}
                      </td>
                      <td className="px-4 py-3 text-gray-400 text-xs">
                        {job.completed_at ? new Date(job.completed_at).toLocaleString() : '—'}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
