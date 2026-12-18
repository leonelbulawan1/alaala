import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { get, post } from '../../services/api'
import type { Dashboard, PreviewResult, WritingModeCode } from '../../types/api'
import { Alert, Badge, Button, Card, CardHeader, Field, PageHeader, Textarea } from '../../components/common/ui'
import { ModePicker } from '../../components/diary/ModePicker'
import { DiffView } from '../../components/diary/DiffView'

const SAMPLE = 'today i went to teh market with Maria.it was very very busy!! i beleive prices went up again'

export default function WritingModes() {
  const dash = useQuery({ queryKey: ['dashboard'], queryFn: () => get<Dashboard>('/api/owner/dashboard') })
  const [text, setText] = useState(SAMPLE)
  const [mode, setMode] = useState<WritingModeCode>('light_fix')
  const run = useMutation({ mutationFn: () => post<PreviewResult>('/api/writing-modes/preview', { content: text, mode }) })

  return (
    <>
      <PageHeader eyebrow="Writing modes" title="How your words are kept"
        description="Each mode is a separate class behind one interface. Whatever you choose, your original text is stored exactly as typed." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5 flex flex-col gap-4">
          <ModePicker value={mode} onChange={(m) => { setMode(m); run.reset() }} defaultMode={dash.data?.owner.default_writing_mode} />
          <Field label="Try it with any text" htmlFor="sample">
            <Textarea id="sample" rows={7} value={text} onChange={(e) => { setText(e.target.value); run.reset() }} className="font-serif text-[16px]" />
          </Field>
          <div className="flex justify-end"><Button onClick={() => run.mutate()} loading={run.isPending} disabled={!text.trim()}>Process</Button></div>
          <p className="text-[12.5px] text-muted">The default mode comes from your legacy policy (<code className="font-mono">default writing mode: …</code>) or Settings.</p>
        </Card>
        <Card>
          <CardHeader title="Result" description="Removed text is struck through; added text is highlighted." />
          <div className="px-5 pb-5 space-y-4">
            {run.error && <Alert tone="bad">{(run.error as Error).message}</Alert>}
            {!run.data ? <p className="text-sm text-muted">Process the text to compare the original and the result.</p> : (
              <>
                <div className="flex flex-wrap gap-2 text-[12px]">
                  <Badge tone={run.data.changed ? 'wine' : 'ok'}>{run.data.changed ? 'Changed' : 'Identical to original'}</Badge>
                  {Object.entries(run.data.diff_summary).map(([k, v]) => v ? <Badge key={k}>{v} {k}</Badge> : null)}
                </div>
                <div><p className="eyebrow mb-2">Changes</p><DiffView ops={run.data.diff} /></div>
                <div><p className="eyebrow mb-2">Result</p><p className="prose-diary text-[15.5px] rounded-lg bg-paper border border-line p-3">{run.data.processed}</p></div>
                {run.data.suggestions.length > 0 && (
                  <div><p className="eyebrow mb-2">Explanations</p>
                    <ul className="space-y-2">{run.data.suggestions.map((s, i) => (
                      <li key={i} className="rounded-lg border border-line px-3 py-2 text-[13px]"><span className="font-medium">{s.suggestion}</span><span className="block text-muted">{s.explanation}</span></li>
                    ))}</ul>
                  </div>
                )}
              </>
            )}
          </div>
        </Card>
      </div>
    </>
  )
}
