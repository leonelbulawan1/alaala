export type Role = 'owner' | 'beneficiary' | 'admin'
export type Level = 'existence' | 'summary' | 'verbatim'
export type WritingModeCode = 'verbatim' | 'light_fix' | 'review'

export interface Session {
  token: string
  role: Role
  displayName: string
}

export interface ApiErrorBody {
  error: { code: string; message: string; location?: { line: number | null; column: number | null }; fields?: { field: string; message: string }[] }
}

export interface DiffOp { kind: 'equal' | 'insert' | 'delete' | 'replace'; before: string; after: string }
export interface Suggestion { excerpt: string; suggestion: string; explanation: string }

export interface EntrySummary {
  id: string
  sequence: number
  entry_type: 'text' | 'letter'
  title: string
  entry_date: string
  recipient: string | null
  tags: string[]
  names: string[]
  topics: string[]
  writing_mode: WritingModeCode
  supersedes_id: string | null
  created_at: string
  entry_hash: string
  previous_hash: string
  excerpt?: string
}

export interface EntryDetail extends EntrySummary {
  original_content: string
  processed_content: string
  diff: DiffOp[]
  suggestions: Suggestion[]
  history: (EntrySummary & { original_content: string })[]
  is_current: boolean
  integrity_ok: boolean
}

export interface WritingMode { code: WritingModeCode; label: string; description: string }

export interface PreviewResult {
  mode: WritingModeCode
  original: string
  processed: string
  changed: boolean
  diff: DiffOp[]
  suggestions: Suggestion[]
  names: string[]
  topics: string[]
  diff_summary: Record<string, number>
}

export interface Dashboard {
  owner: { display_name: string; handle: string; status: 'alive' | 'deceased'; pronoun: string; default_writing_mode: WritingModeCode }
  stats: { entries: number; versions: number; letters: number; beneficiaries: number; by_mode: Record<string, number> }
  recent_entries: EntrySummary[]
  beneficiaries: { handle: string; display_name: string; status: string; relationship: string }[]
  policy: { active_version: number | null; frozen: boolean; updated_at: string | null }
  integrity: { valid: boolean; record_count: number; last_verified_at: string | null }
  checkin: CheckIn | null
  today: string
}

export interface CheckIn {
  status: 'ok' | 'due_soon' | 'overdue' | 'never' | 'not_required'
  days_since: number; interval: number; last_check_in: string | null; due_on: string | null
}

export interface LexToken { type: string; value: string; line: number; column: number }

export interface BeneficiaryRow {
  id: string
  handle: string
  display_name: string
  relationship: string
  status: 'active' | 'revoked'
  has_login: boolean
  login_email: string | null
  protocol: { grants: string[]; denials: string[] } | null
  releases: { title: string; release_date: string }[]
  custody_successor: boolean
  invite: { email: string; expires_at: string; delivery: InviteDelivery; expired: boolean } | null
}

export type InviteDelivery = 'sent' | 'not_configured' | 'failed'
export interface InviteResult { link: string; delivery: InviteDelivery; email: string; expires_at: string }

export interface BeneficiariesResponse {
  beneficiaries: BeneficiaryRow[]
  email_configured: boolean
  trustee: { handle: string; display_name: string; contact: string; unavailable_since: string | null } | null
  custody_rule: { successor: string; days: number } | null
}

export interface PolicyStatement {
  type: 'protocol' | 'release' | 'custody' | 'default_writing_mode' | 'checkin'
  beneficiary?: string
  rules?: string[]
  title?: string
  release_date?: string
  meaning?: string
  successor?: string
  days?: number
  mode?: string
}

export interface PolicyPreview {
  valid: true
  statements: PolicyStatement[]
  ast: unknown
  prolog_facts: string
  warnings: string[]
  diagnostics?: Diagnostic[]
  tokens?: LexToken[]
  source_hash: string
}

export interface Diagnostic { code: string; severity: 'warning' | 'info'; line: number; message: string }

export type AccessLevel = 'existence' | 'summary' | 'verbatim'

export interface AccessMatrix {
  on: string
  today: string
  beneficiaries: { handle: string; name: string; relationship: string }[]
  entries: { id: string; title: string; entry_date: string; entry_type: string }[]
  cells: Record<string, Record<string, AccessLevel>>
  milestones: { date: string; label: string }[]
  policy_version: number | null
}

export interface ImpactChange {
  beneficiary: string; name: string; entry_id: string; title: string; entry_date: string
  before: AccessLevel | 'none'; after: AccessLevel | 'none'; direction: 'gained' | 'lost'
}

export interface PolicyImpact { on: string; changes: ImpactChange[]; gained: number; lost: number; diagnostics: Diagnostic[] }

export interface PolicyVersion {
  version: number
  status: 'active' | 'superseded'
  frozen: boolean
  source_hash: string
  created_at: string
  source?: string
  compiled_facts?: string
  statements?: PolicyStatement[]
}

export interface PoliciesResponse { active: PolicyVersion | null; versions: PolicyVersion[]; frozen: boolean }

export interface ChainReport {
  valid: boolean
  record_count: number
  verified_count: number
  tampered_sequences: number[]
  broken_link_sequences: number[]
  head_hash: string
  head_matches_vault: boolean
}

export interface VaultStatus {
  report: ChainReport
  vault: { head_hash: string | null; entry_count: number; last_verified_at: string | null; last_verification_ok: boolean | null }
  chain: { sequence: number; hash_ok: boolean; link_ok: boolean }[]
  policy: { version: number | null; frozen: boolean }
  owner_status: string
  prolog: { available: boolean; executable: string | null; version: string | null; message: string }
}

export interface SecurityEvent { id: number; event_type: string; outcome: string; detail: Record<string, unknown>; created_at: string }

export interface Citation { ref: string; date: string; title: string; entry_type: string; level: string }
export interface Quote { ref: string; date: string; title: string; entry_type: string; content: string }

export interface AssistantAnswer {
  answer: string
  kind: 'existence' | 'summary' | 'verbatim' | 'no_record' | 'unverified' | 'error' | 'withdrawn'
  grounded: boolean
  citations: Citation[]
  quotes: Quote[]
  provider: { provider?: string; model?: string; is_real_model?: boolean; fallback?: boolean }
}

export interface PortalOverview {
  beneficiary: { display_name: string; handle: string }
  owner: { display_name: string; status: string; pronoun: string }
  access: Record<Level, number>
  is_custodian: boolean
  today: string
  ai: { provider: string }
}

export interface Memory {
  id: string
  entry_type: 'text' | 'letter'
  level: Level
  date: string
  title?: string
  summary?: string
  content?: string
  recipient?: string
}

export interface Health {
  status: 'ok' | 'degraded'
  prolog: { available: boolean; version: string | null; message: string }
  authorization: string
  ai_provider: string
  ai_is_mock: boolean
  simulation_enabled: boolean
  env: string
}
