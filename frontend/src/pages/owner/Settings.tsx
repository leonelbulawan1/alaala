import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bot, Lock, UserRound } from 'lucide-react'
import { get, patch } from '../../services/api'
import type { Dashboard, Health, WritingModeCode } from '../../types/api'
import { Alert, Badge, Button, Card, CardHeader, Field, Input, PageHeader, Select, Spinner } from '../../components/common/ui'
import { ModePicker } from '../../components/diary/ModePicker'
import { ChangePassword } from '../../components/common/ChangePassword'

export default function Settings() {
  const qc = useQueryClient()
  const dash = useQuery({ queryKey: ['dashboard'], queryFn: () => get<Dashboard>('/api/owner/dashboard') })
  const health = useQuery({ queryKey: ['health'], queryFn: () => get<Health>('/api/health') })
  const [name, setName] = useState('')
  const [pronoun, setPronoun] = useState('he')
  const [mode, setMode] = useState<WritingModeCode>('light_fix')
  useEffect(() => {
    if (dash.data) { setName(dash.data.owner.display_name); setPronoun(dash.data.owner.pronoun); setMode(dash.data.owner.default_writing_mode) }
  }, [dash.data])
  const save = useMutation({ mutationFn: () => patch('/api/owner/settings', { display_name: name, pronoun, default_writing_mode: mode }), onSuccess: () => qc.invalidateQueries() })

  if (dash.isLoading) return <Spinner />
  const frozen = dash.data?.owner.status === 'deceased'

  return (
    <>
      <PageHeader eyebrow="Settings" title="Account & preferences" />
      <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <Card>
          <CardHeader title="Profile & writing" icon={<UserRound className="size-[18px]" />} />
          <div className="px-5 pb-5 flex flex-col gap-4">
            {frozen && <Alert tone="warn">The vault is frozen; settings can no longer change.</Alert>}
            {save.isSuccess && <Alert tone="ok">Saved.</Alert>}
            {save.error && <Alert tone="bad">{(save.error as Error).message}</Alert>}
            <div className="grid gap-4 sm:grid-cols-[1fr_140px]">
              <Field label="Display name" htmlFor="s_name"><Input id="s_name" value={name} onChange={(e) => setName(e.target.value)} disabled={frozen} /></Field>
              <Field label="Pronoun" htmlFor="s_pr" hint="Used by summaries."><Select id="s_pr" value={pronoun} onChange={(e) => setPronoun(e.target.value)} disabled={frozen}><option>he</option><option>she</option><option>they</option></Select></Field>
            </div>
            <div><p className="text-[13px] font-medium mb-2">Default writing mode</p><ModePicker value={mode} onChange={setMode} /></div>
            <p className="text-[12.5px] text-muted">A <code className="font-mono">default writing mode</code> statement in your legacy policy sets this too when the policy is activated.</p>
            <div className="flex justify-end"><Button onClick={() => save.mutate()} loading={save.isPending} disabled={frozen}>Save changes</Button></div>
          </div>
        </Card>
        <div className="flex flex-col gap-6">
          <ChangePassword />
          <Card>
            <CardHeader title="AI configuration" icon={<Bot className="size-[18px]" />} description="Configured on the server through environment variables. Keys never reach the browser." />
            <div className="px-5 pb-5 text-[13.5px] space-y-2">
              {health.data ? (<>
                <div className="flex justify-between"><span className="text-muted">Provider</span><span className="font-mono">{health.data.ai_provider}</span></div>
                {health.data.ai_is_mock
                  ? <Alert tone="warn">Development mode: a deterministic rule-based assistant is answering. It is not a language model.</Alert>
                  : <Alert tone="ok">A real AI model answers beneficiaries’ questions, using only entries your policy permits.</Alert>}
              </>) : <Spinner />}
            </div>
          </Card>
          <Card>
            <CardHeader title="Security" icon={<Lock className="size-[18px]" />} />
            <ul className="px-5 pb-5 text-[13.5px] space-y-2.5">
              <li className="flex justify-between gap-2"><span className="text-muted">Passwords</span><span>bcrypt (cost 12)</span></li>
              <li className="flex justify-between gap-2"><span className="text-muted">Sessions</span><span>Signed token, cleared when the tab closes</span></li>
              <li className="flex justify-between gap-2"><span className="text-muted">Authorization</span>{health.data && <Badge tone={health.data.prolog.available ? 'ok' : 'bad'}>{health.data.prolog.available ? 'Prolog enforced' : 'Fail closed'}</Badge>}</li>
            </ul>
          </Card>
        </div>
      </div>
    </>
  )
}
