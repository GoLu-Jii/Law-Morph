import { useEffect, useState } from 'react'
import './App.css'

const api = '/api/v1'

async function read(path, options) {
  const response = await fetch(api + path, options)
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the request and try again.')
  return data
}

function useResource(path) {
  const [result, setResult] = useState({})
  useEffect(() => {
    if (!path) return
    let active = true
    read(path).then(data => { if (active) setResult({ path, data }) })
      .catch(error => { if (active) setResult({ path, error: error.message }) })
    return () => { active = false }
  }, [path])
  return result.path === path ? result : {}
}

function Reader({ params }) {
  const { data, error } = useResource('/sections/' + params.get('section'))
  if (error) return <p role="alert">{error}</p>
  if (!data) return <p>Loading provision…</p>
  const start = Number(params.get('start'))
  const end = Number(params.get('end'))
  const chars = Array.from(data.text)
  const highlight = Number.isInteger(start) && Number.isInteger(end) && start >= 0 && end > start && end <= chars.length
  const location = data.source_spans.find(([a, b]) => a <= start && start < b)?.[2] ?? data.first_location
  const source = api + '/documents/' + data.document_id + '/source'
  const label = data.kind === 'Schedule' ? data.number : data.kind + ' ' + data.number
  return <article>
    <p>{data.document_title} · {data.edition}</p>
    <h1>{label}</h1><h2>{data.heading}</h2>
    {data.warning && <p className="notice">{data.warning}</p>}
    <p className="statute">{highlight
      ? <>{chars.slice(0, start).join('')}<mark>{chars.slice(start, end).join('')}</mark>{chars.slice(end).join('')}</>
      : data.text}</p>
    <a href={source + (data.format === 'pdf' ? '#page=' + location : '')}>
      {data.format === 'pdf' ? 'Open original PDF · page ' + location : 'Download original HTML · block ' + location}
    </a>
  </article>
}

function Research() {
  const { data: documents = [], error } = useResource('/documents')
  const [selected, setSelected] = useState('')
  const docId = selected || String(documents[0]?.id ?? '')
  const document = documents.find(item => String(item.id) === docId)
  const tree = useResource(docId ? '/documents/' + docId + '/sections' : '')
  const [question, setQuestion] = useState('What is the short title under section 1?')
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setResult(null)
    try {
      setResult(await read('/research/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, document_id: Number(docId) }) }))
    } catch (err) { setResult({ error: err.message }) }
    finally { setBusy(false) }
  }
  return <>
    <h1>Research library</h1>
    {error && <p role="alert">{error}</p>}
    <form onSubmit={submit}>
      <label htmlFor="document">Source document</label>
      <select id="document" value={docId} disabled={busy} onChange={e => { setSelected(e.target.value); setResult(null) }}>
        {documents.map(doc => <option key={doc.id} value={doc.id}>{doc.title}</option>)}
      </select>
      <label htmlFor="question">Research question</label>
      <textarea id="question" required minLength={3} maxLength={1000} value={question} disabled={busy}
        onChange={e => { setQuestion(e.target.value); setResult(null) }} />
      <button disabled={busy || !docId || question.trim().length < 3}>{busy ? 'Reading provisions…' : 'Find cited answer'}</button>
    </form>
    <div aria-live="polite">{result && <section>
      <h2>{result.error ? 'Answer unavailable' : 'Research result'}</h2>
      <p className="statute">{result.error || result.answer}</p>
      {!!result.closest?.length && <h3>Closest provisions</h3>}
      {(result.citations?.length ? result.citations : result.closest || []).map(c =>
        <p key={c.start + '-' + c.section_id}><a href={c.reader_url} target="_blank" rel="noreferrer">{c.label}</a></p>)}
    </section>}</div>
    {document && <details key={docId}><summary>Browse provisions</summary>
      <p>{document.edition}</p>
      {document.warnings.map(w => <p className="notice" key={w}>{w}</p>)}
      {tree.error && <p role="alert">{tree.error}</p>}
      <ul>{tree.data?.map(s => <li key={s.id}><a href={'/?section=' + s.id}>
        {s.kind === 'Schedule' ? s.heading : s.kind + ' ' + s.number + ' · ' + s.heading}</a></li>)}</ul>
    </details>}
  </>
}

export default function App() {
  const params = new URLSearchParams(window.location.search)
  return <><header><a href="/">Law-Morph</a></header>
    <main>{params.has('section') ? <Reader params={params} /> : <Research />}</main></>
}
