import { useState } from 'react'
import WikiManager from './components/WikiManager'
import ScrapingPanel from './components/ScrapingPanel'
import SearchPanel from './components/SearchPanel'
import StatsPanel from './components/StatsPanel'
import { BookOpen, Download, Search, BarChart3, Wifi } from 'lucide-react'

const TABS = [
  { id: 'wikis', label: 'Wiki Manager', icon: BookOpen },
  { id: 'scraping', label: 'Scraping', icon: Download },
  { id: 'search', label: 'Search Tester', icon: Search },
  { id: 'stats', label: 'Stats', icon: BarChart3 },
]

export default function App() {
  const [activeTab, setActiveTab] = useState('wikis')
  const [wikis, setWikis] = useState([])

  const refreshWikis = (updated) => {
    if (updated) setWikis(updated)
  }

  return (
    <div className="min-h-screen flex flex-col">
      {/* Header */}
      <header className="border-b border-gray-800 bg-gray-900/50 backdrop-blur-sm sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16">
            <div className="flex items-center gap-3">
              <div className="w-8 h-8 rounded-lg bg-indigo-600 flex items-center justify-center">
                <Wifi className="w-4 h-4 text-white" />
              </div>
              <div>
                <h1 className="text-base font-semibold text-white leading-none">
                  WikiReel
                </h1>
                <p className="text-xs text-gray-500 leading-none mt-0.5">
                  RAG Ingestion Service
                </p>
              </div>
            </div>
            <nav className="flex gap-1">
              {TABS.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  onClick={() => setActiveTab(id)}
                  className={`flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-all ${
                    activeTab === id
                      ? 'bg-indigo-600 text-white'
                      : 'text-gray-400 hover:text-gray-200 hover:bg-gray-800'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span className="hidden sm:inline">{label}</span>
                </button>
              ))}
            </nav>
          </div>
        </div>
      </header>

      {/* Main content */}
      <main className="flex-1 max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-8">
        {activeTab === 'wikis' && (
          <WikiManager wikis={wikis} onWikisChange={setWikis} />
        )}
        {activeTab === 'scraping' && (
          <ScrapingPanel wikis={wikis} onWikisChange={setWikis} />
        )}
        {activeTab === 'search' && <SearchPanel wikis={wikis} />}
        {activeTab === 'stats' && <StatsPanel wikis={wikis} />}
      </main>
    </div>
  )
}
