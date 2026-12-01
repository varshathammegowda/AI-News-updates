import { useCallback, useEffect, useMemo, useState } from 'react'
import './App.css'

const API = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api').replace(/\/$/, '')
const formatDate = (value) => value ? new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(new Date(value)) : 'Recently'

async function getJson(path, options) {
  const response = await fetch(`${API}${path}`, options)
  if (!response.ok) throw new Error(`Request failed (${response.status})`)
  return response.json()
}

function Icon({ name, size = 18 }) {
  const paths = {
    spark: <><path d="m12 3 1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2L12 3Z"/><path d="m19 14 1.1 2.9L23 18l-2.9 1.1L19 22l-1.1-2.9L15 18l2.9-1.1L19 14Z"/></>,
    search: <><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></>,
    arrow: <><path d="M7 17 17 7M7 7h10v10"/></>,
    trend: <><path d="m3 17 6-6 4 4 8-9"/><path d="M15 6h6v6"/></>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    sliders: <><path d="M4 7h9m4 0h3M4 17h3m4 0h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/></>,
    refresh: <><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.5 9A7 7 0 0 1 18 6l2 2M4 16l2 2a7 7 0 0 0 12.5-3"/></>,
    globe: <><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18 14 14 0 0 1 0-18Z"/></>,
  }
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>
}

function Score({ value, reason = '' }) {
  const score = Number(value || 0)
  return <span title={reason || 'Transparent impact score based on impact, novelty, source, and technical relevance'} className={`score ${score >= 8 ? 'score-high' : score >= 6 ? 'score-mid' : ''}`}><Icon name="spark" size={13} /> {score ? score.toFixed(score % 1 ? 1 : 0) : '—'} <small>/10</small></span>
}

function ArticleCard({ article, featured = false }) {
  return <article className={`article-card ${featured ? 'featured-card' : ''}`}>
    <div className="article-meta"><span className="category-pill">{article.category || 'AI News'}</span><span>{article.source}</span><span className="meta-dot">·</span><time dateTime={article.published_at || article.collected_at}>{formatDate(article.published_at || article.collected_at)}</time></div>
    <h3><a href={article.url} target="_blank" rel="noreferrer">{article.title}<span className="title-arrow"><Icon name="arrow" size={16} /></span></a></h3>
    <p className="article-summary">{article.summary || article.description || 'Open the source for the full story.'}</p>
    {article.why_it_matters && <p className="why-line"><b>Why it matters</b><span>{article.why_it_matters}</span></p>}
    <div className="article-footer"><Score value={article.importance_score} reason={article.importance_reason} />{article.duplicate_of_id && <span className="related-label">Related coverage</span>}{article.entities?.length > 0 && <span className="entity-line">{article.entities.slice(0, 3).join(' · ')}</span>}<a className="source-link" href={article.url} target="_blank" rel="noreferrer">Read source <Icon name="arrow" size={13} /></a></div>
  </article>
}

function App() {
  const [articles, setArticles] = useState([])
  const [trending, setTrending] = useState([])
  const [categories, setCategories] = useState([])
  const [sources, setSources] = useState([])
  const [stats, setStats] = useState(null)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [source, setSource] = useState('')
  const [minImportance, setMinImportance] = useState('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [page, setPage] = useState(1)
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [query, setQuery] = useState('')
  const [searchNode, setSearchNode] = useState(null)

  useEffect(() => {
    const timer = window.setTimeout(() => { setQuery(search.trim()); setPage(1) }, 250)
    return () => window.clearTimeout(timer)
  }, [search])

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    const params = new URLSearchParams({ page: String(page), limit: '12', include_duplicates: 'true', relevant_only: 'true' })
    if (query) params.set('search', query)
    if (category) params.set('category', category)
    if (source) params.set('source', source)
    if (minImportance) params.set('min_importance', minImportance)
    if (fromDate) params.set('from_date', fromDate)
    if (toDate) params.set('to_date', toDate)
    try {
      const [news, top, cats, srcs, summary] = await Promise.all([
        getJson(`/news?${params}`), getJson('/news/trending?limit=5'), getJson('/categories'), getJson('/sources'), getJson('/stats'),
      ])
      setArticles(news.items || []); setTotal(news.total || 0); setTrending(top || []); setCategories(cats || []); setSources(srcs || []); setStats(summary)
    } catch (err) { setError(err.message || 'Could not reach the news service.') }
    finally { setLoading(false) }
  }, [page, query, category, source, minImportance, fromDate, toDate])

  useEffect(() => {
    let active = true
    Promise.resolve().then(() => { if (active) load() })
    return () => { active = false }
  }, [load])
  useEffect(() => {
    const onShortcut = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        searchNode?.focus()
      }
    }
    window.addEventListener('keydown', onShortcut)
    return () => window.removeEventListener('keydown', onShortcut)
  }, [searchNode])

  const featured = useMemo(() => articles.find((item) => Number(item.importance_score) >= 8) || articles[0], [articles])
  const rest = useMemo(() => articles.filter((item) => item.id !== featured?.id), [articles, featured])

  async function refreshFeeds() {
    setRefreshing(true)
    try { await getJson('/news/fetch', { method: 'POST' }); await load() }
    catch (err) { setError(`Feed refresh failed: ${err.message}`) }
    finally { setRefreshing(false) }
  }

  function chooseCategory(value) { setCategory(value); setPage(1) }

  return <div className="app-shell">
    <header className="topbar">
      <a className="brand" href="#top" aria-label="Signal home"><span className="brand-mark"><Icon name="spark" size={19} /></span><span>signal<span className="brand-period">.</span></span><span className="brand-caption">AI INTELLIGENCE</span></a>
      <div className="topbar-right"><span className="live-indicator"><i /> Source monitoring</span><button className="refresh-button" onClick={refreshFeeds} disabled={refreshing}><Icon name="refresh" size={16} />{refreshing ? 'Refreshing…' : 'Refresh feeds'}</button></div>
    </header>

    <main id="top" className="page-wrap">
      <section className="intro-row"><div><div className="eyebrow"><span>THE AI BRIEFING</span><span className="eyebrow-line" /></div><h1>Stay ahead of <em>what’s next.</em></h1><p className="intro-copy">The developments shaping artificial intelligence, curated into one clear signal.</p></div><div className="date-stamp"><Icon name="clock" size={15} /> Refresh to check for updates</div></section>

      <section className="metric-strip" aria-label="News statistics"><div><span className="metric-value">{stats?.total_articles ?? '—'}</span><span className="metric-label">STORIES TRACKED</span></div><div><span className="metric-value">{stats?.important_articles ?? '—'}</span><span className="metric-label">HIGH IMPACT</span></div><div><span className="metric-value">{stats?.duplicate_stories ?? '—'}</span><span className="metric-label">RELATED STORIES GROUPED</span></div><div className="metric-footnote"><span className="signal-dot" /> Sources monitored continuously</div></section>

      <div className="content-layout">
        <aside className="sidebar">
          <div className="sidebar-heading"><span>EXPLORE</span><Icon name="sliders" size={15} /></div>
          <button className={`nav-item ${!category ? 'active' : ''}`} onClick={() => chooseCategory('')}><span className="nav-symbol all-symbol">✳</span>All stories<span className="nav-count">{stats?.total_articles ?? ''}</span></button>
          <div className="side-label">CATEGORIES</div>
          <div className="category-list">{categories.filter((item) => item.count > 0).map((item) => <button key={item.name} className={`nav-item ${category === item.name ? 'active' : ''}`} onClick={() => chooseCategory(item.name)}><span className="nav-symbol">{item.name === 'Research' ? '◈' : item.name === 'AI Agents' ? '⌘' : item.name === 'Robotics' ? '◉' : '◌'}</span><span className="nav-text">{item.name}</span><span className="nav-count">{item.count}</span></button>)}</div>
          <div className="side-divider" />
          <div className="filter-heading"><span>REFINE</span><span className="filter-icon"><Icon name="sliders" size={14} /></span></div>
          <label className="filter-label">SOURCE<select value={source} onChange={(e) => { setSource(e.target.value); setPage(1) }}><option value="">All sources</option>{sources.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}</select></label>
          <label className="filter-label">DATE FROM<input type="date" value={fromDate} onChange={(e) => { setFromDate(e.target.value); setPage(1) }} /></label>
          <label className="filter-label">DATE TO<input type="date" value={toDate} onChange={(e) => { setToDate(e.target.value); setPage(1) }} /></label>
          <label className="filter-label">MINIMUM IMPORTANCE<select value={minImportance} onChange={(e) => { setMinImportance(e.target.value); setPage(1) }}><option value="">Any score</option><option value="6">6+ · Notable</option><option value="8">8+ · High impact</option><option value="9">9+ · Major</option></select></label>
          <div className="sidebar-note"><Icon name="globe" size={16} /><span>Signal filters the noise so the important shifts stand out.</span></div>
        </aside>

        <section className="feed-column">
          <div className="feed-toolbar"><div><div className="section-kicker">YOUR DAILY BRIEF</div><h2>{category || 'Latest intelligence'}</h2></div><label className="search-box"><Icon name="search" size={17} /><input ref={setSearchNode} aria-label="Search articles" placeholder="Search the signal…" value={search} onChange={(e) => setSearch(e.target.value)} /><kbd>⌘ K</kbd></label></div>
          {error && <div className="state-panel error-panel"><strong>We couldn’t load the briefing.</strong><span>{error}. Check that the API is running, then try again.</span><button onClick={load}>Try again</button></div>}
          {!error && loading && <div className="state-panel"><span className="spinner" /><strong>Gathering the latest signal…</strong></div>}
          {!error && !loading && articles.length === 0 && <div className="state-panel empty-panel"><span className="empty-spark"><Icon name="spark" size={23} /></span><strong>No stories match these filters.</strong><span>Try a different search or clear a filter to see more.</span><button onClick={() => { setSearch(''); setCategory(''); setSource(''); setFromDate(''); setToDate(''); setMinImportance('') }}>Clear filters</button></div>}
          {!error && !loading && featured && <><div className="feed-label"><span><i className="accent-dot" /> TOP SIGNAL</span><span>{total} {total === 1 ? 'STORY' : 'STORIES'}</span></div><ArticleCard article={featured} featured />{rest.length > 0 && <div className="story-list">{rest.map((article) => <ArticleCard key={article.id} article={article} />)}</div>}
            {total > 12 && <div className="pagination"><button disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>← Newer</button><span>Page {page} of {Math.ceil(total / 12)}</span><button disabled={page * 12 >= total} onClick={() => setPage((p) => p + 1)}>Older →</button></div>}
          </>}
        </section>

        <aside className="trending-column"><div className="trending-head"><div><div className="section-kicker">THE BIG PICTURE</div><h2><Icon name="trend" size={18} /> Trending</h2></div><span className="trend-badge">TOP 5</span></div><p className="trending-subtitle">Stories with the strongest industry impact.</p><div className="trending-list">{trending.map((item, index) => <a className="trend-item" href={item.url} target="_blank" rel="noreferrer" key={item.id}><span className="trend-rank">0{index + 1}</span><span className="trend-content"><span className="trend-category">{item.category}</span><strong>{item.title}</strong><span className="trend-source">{item.source} <span>·</span> {formatDate(item.published_at || item.collected_at)}</span></span><Score value={item.importance_score} /></a>)}{!loading && trending.length === 0 && <div className="trending-empty">Your top stories will appear here when articles are available.</div>}</div><div className="trend-foot"><span className="trend-foot-icon"><Icon name="spark" size={15} /></span><span>Ranked by impact, technical depth, and relevance.</span></div></aside>
      </div>
      <footer className="page-footer"><span>signal<span className="brand-period">.</span> <span className="footer-muted">A clearer view of AI.</span></span><span>Independent intelligence · Built for the curious</span></footer>
    </main>
  </div>
}

export default App
