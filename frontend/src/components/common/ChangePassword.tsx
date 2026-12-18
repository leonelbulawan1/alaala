import { useMutation } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { KeyRound } from 'lucide-react'
import { post } from '../../services/api'
import { useAuth } from '../../hooks/useAuth'
import type { Role } from '../../types/api'
import { Alert, Button, Card, CardHeader, Field, Input } from './ui'

const schema = z.object({
  current_password: z.string().min(1, 'Enter your current password'),
  new_password: z.string().min(10, 'Use at least 10 characters')
    .refine((p) => /[^a-zA-Z]/.test(p), 'Include a number or symbol'),
  confirm: z.string(),
}).refine((v) => v.new_password === v.confirm, { path: ['confirm'], message: 'Passwords do not match' })
type Values = z.infer<typeof schema>

export function ChangePassword() {
  const { adoptToken } = useAuth()
  const { register, handleSubmit, reset, formState: { errors } } = useForm<Values>({ resolver: zodResolver(schema) })
  const m = useMutation({
    mutationFn: (v: Values) => post<{ access_token: string; role: Role; display_name: string }>('/api/auth/change-password',
      { current_password: v.current_password, new_password: v.new_password }),
    onSuccess: (t) => { adoptToken(t); reset() },
  })
  return (
    <Card>
      <CardHeader title="Change password" icon={<KeyRound className="size-[18px]" />} description="Signs out every other device." />
      <form onSubmit={handleSubmit((v) => m.mutate(v))} noValidate className="px-5 pb-5 flex flex-col gap-3">
        {m.isSuccess && <Alert tone="ok">Password changed.</Alert>}
        {m.error && <Alert tone="bad">{(m.error as Error).message}</Alert>}
        <Field label="Current password" htmlFor="cp_cur" error={errors.current_password?.message}>
          <Input id="cp_cur" type="password" autoComplete="current-password" {...register('current_password')} />
        </Field>
        <Field label="New password" htmlFor="cp_new" error={errors.new_password?.message}>
          <Input id="cp_new" type="password" autoComplete="new-password" {...register('new_password')} />
        </Field>
        <Field label="Confirm new password" htmlFor="cp_conf" error={errors.confirm?.message}>
          <Input id="cp_conf" type="password" autoComplete="new-password" {...register('confirm')} />
        </Field>
        <Button type="submit" variant="secondary" loading={m.isPending}>Update password</Button>
      </form>
    </Card>
  )
}
