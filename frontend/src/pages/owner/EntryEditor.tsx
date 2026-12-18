import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { ArrowLeft, Eye } from 'lucide-react'
import { get, post, ApiError } from '../../services/api'
import type { BeneficiariesResponse, Dashboard, EntryDetail, PreviewResult, WritingModeCode } from '../../types/api'
import { Alert, Badge, Button, Card, CardHeader, Field, Input, PageHeader, Select, Textarea } from '../../components/common/ui'
import { ModePicker } from '../../components/diary/ModePicker'
import { DiffView } from '../../components/diary/DiffView'
import { todayISO } from '../../utils/format'

const schema = z.object({
  entry_type: z.enum(['text', 'letter']),
  title: z.string().trim().min(1, 'Give the entry a title').max(200),
  entry_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Choose a date'),
  content: z.string().refine((s) => s.trim().length > 0, 'Write something first').refine((s) => s.length <= 50000, 'Too long'),
  tags: z.string().refine((s) => s.split(',').every((t) => !t.trim() || /^[a-zA-Z0-9][a-zA-Z0-9 _-]{0,39}$/.test(t.trim())), 'Tags use letters, digits, spaces, - and _'),
  recipient: z.string().optional(),
}).refine((v) => v.entry_type !== 'letter' || !!v.recipient, { path: ['recipient'], message: 'Choose who the letter is for' })
type Values = z.infer<typeof schema>

export default function EntryEditor() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const dash = useQuery({ queryKey: ['dashboard'], queryFn: () => get<Dashboard>('/api/owner/dashboard') })
  const bens = useQuery({ queryKey: ['beneficiaries'], queryFn: () => get<BeneficiariesResponse>('/api/beneficiaries') })
  const [mode, setMode] = useState<WritingModeCode | null>(null)
  const effectiveMode: WritingModeCode = mode ?? dash.data?.owner.default_writing_mode ?? 'light_fix'
  const [preview, setPreview] = useState<PreviewResult | null>(null)
  const { register, handleSubmit, watch, getValues, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schema), defaultValues: { entry_type: 'text', entry_date: todayISO(), tags: '', content: '', title: '' },
  })
  const type = watch('entry_type')

  const previewMut = useMutation({
    mutationFn: () => post<PreviewResult>('/api/writing-modes/preview', { content: getValues('content'), mode: effectiveMode }),
    onSuccess: setPreview,
  })
  const save = useMutation({
    mutationFn: (v: Values) => post<EntryDetail>('/api/entries', {
      entry_type: v.entry_type, title: v.title, entry_date: v.entry_date, content: v.content, writing_mode: effectiveMode,
      tags: v.tags.split(',').map((t) => t.trim()).filter(Boolean),
      recipient: v.entry_type === 'letter' ? v.recipient : undefined,
    }),
    onSuccess: (e) => { qc.invalidateQueries(); navigate(`/app/diary/${e.id}`) },
  })

  return (
    <>
      <Link to="/app/diary" className="mb-3 inline-flex items-center gap-1.5 text-[13px] text-muted hover:text-ink"><ArrowLeft className="size-4" /> Diary</Link>
      <PageHeader eyebrow="New entry" title="Write it down" description="Once saved, an entry is sealed into your vault. You can add corrections later; the original is always preserved." />
      <form onSubmit={handleSubmit((v) => save.mutate(v))} noValidate className="grid gap-6 lg:grid-cols-[1.35fr_1fr]">
        <Card className="p-5 flex flex-col gap-4">
          {save.error && <Alert tone="bad">{(save.error as ApiError).message}</Alert>}
          <div className="grid gap-4 sm:grid-cols-[160px_1fr]">
            <Field label="Type" htmlFor="entry_type">
              <Select id="entry_type" {...register('entry_type')}><option value="text">Diary entry</option><option value="letter">Letter</option></Select>
            </Field>
            <Field label="Title" htmlFor="title" error={errors.title?.message}>
              <Input id="title" aria-invalid={!!errors.title} placeholder={type === 'letter' ? 'To my daughter' : 'A quiet Sunday'} {...register('title')} />
            </Field>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Date" htmlFor="entry_date" error={errors.entry_date?.message}>
              <Input id="entry_date" type="date" {...register('entry_date')} />
            </Field>
            {type === 'letter' ? (
              <Field label="Addressed to" htmlFor="recipient" error={errors.recipient?.message} hint="Release rules in your policy decide when they can read it.">
                <Select id="recipient" aria-invalid={!!errors.recipient} {...register('recipient')}>
                  <option value="">Choose a beneficiary…</option>
                  {(bens.data?.beneficiaries ?? []).filter((b) => b.status === 'active').map((b) => <option key={b.handle} value={b.handle}>{b.display_name}</option>)}
                </Select>
              </Field>
            ) : (
              <Field label="Tags" htmlFor="tags" error={errors.tags?.message} hint="Comma separated, e.g. family, travel">
                <Input id="tags" {...register('tags')} />
              </Field>
            )}
          </div>
          {type === 'letter' && (
            <Field label="Tags" htmlFor="tags2" error={errors.tags?.message} hint="Optional, comma separated">
              <Input id="tags2" {...register('tags')} />
            </Field>
          )}
          <Field label={type === 'letter' ? 'Letter' : 'Entry'} htmlFor="content" error={errors.content?.message}>
            <Textarea id="content" rows={12} aria-invalid={!!errors.content} className="font-serif text-[16.5px]" placeholder="Today…" {...register('content')} />
          </Field>
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <Button type="button" variant="secondary" onClick={() => previewMut.mutate()} loading={previewMut.isPending} disabled={!watch('content')?.trim()}>
              <Eye className="size-4" /> Preview processing
            </Button>
            <Button type="submit" loading={save.isPending}>Seal into vault</Button>
          </div>
        </Card>

        <div className="flex flex-col gap-6">
          <Card className="p-5">
            <p className="text-[14px] font-semibold mb-3">Writing mode</p>
            <ModePicker value={effectiveMode} onChange={(m) => { setMode(m); setPreview(null) }} defaultMode={dash.data?.owner.default_writing_mode} />
          </Card>
          <Card>
            <CardHeader title="Original vs processed" description="Your original text is stored unchanged alongside the processed copy." />
            <div className="px-5 pb-5">
              {previewMut.error && <Alert tone="bad">{(previewMut.error as Error).message}</Alert>}
              {!preview ? <p className="text-sm text-muted">Choose “Preview processing” to see exactly what this mode changes.</p> : (
                <div className="space-y-4">
                  <DiffView ops={preview.diff} />
                  {preview.suggestions.length > 0 && (
                    <div>
                      <p className="eyebrow mb-2">Review notes</p>
                      <ul className="space-y-2">{preview.suggestions.map((s, i) => (
                        <li key={i} className="rounded-lg border border-line bg-paper px-3 py-2 text-[13px]"><span className="font-medium">{s.suggestion}</span><span className="block text-muted">{s.explanation}</span></li>
                      ))}</ul>
                    </div>
                  )}
                  <div className="flex flex-wrap gap-1.5 text-[12px]">
                    {preview.names.map((n) => <Badge key={n} tone="wine">{n}</Badge>)}
                    {preview.topics.map((t) => <Badge key={t}>{t}</Badge>)}
                    {!preview.names.length && !preview.topics.length && <span className="text-muted">No names or topics detected.</span>}
                  </div>
                </div>
              )}
            </div>
          </Card>
        </div>
      </form>
    </>
  )
}
