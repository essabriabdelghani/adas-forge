import { useEffect, useState } from 'react'

let renders = 0  // Mermaid needs a page-unique element ID, not a random one

export function MermaidPreview({ source }: { source: string }) {
  const [svg, setSvg] = useState('')
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => {
    let cancelled = false
    void (async () => {
      try {
        const mermaid = (await import('mermaid')).default
        mermaid.initialize({ startOnLoad: false, theme: 'neutral', securityLevel: 'strict', suppressErrorRendering: true })
        const { svg } = await mermaid.render(`mmd-${++renders}`, source)
        if (!cancelled) { setSvg(svg); setErr(null) }
      } catch (e) { if (!cancelled) setErr((e as Error).message) }
    })()
    return () => { cancelled = true }
  }, [source])
  if (err) return <p className="p-4 text-sm text-fail">Mermaid cannot render this diagram: {err}</p>
  return <div className="h-full overflow-auto p-3 [&_svg]:mx-auto [&_svg]:max-w-full" dangerouslySetInnerHTML={{ __html: svg }} />
}
