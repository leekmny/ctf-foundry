import type {
  ChallengeCard,
  Detail,
  Feedback,
  Progress,
  Sandbox,
  SubmissionRequest,
  SubmissionResponse,
} from '../types/ctf'

export class PortalError extends Error {
  constructor(
    reason: string,
    readonly retryAfter = 0,
  ) {
    super(reason)
  }
}
export const message = (e: unknown) => (e instanceof Error ? e.message : '잠시 후 다시 시도하세요.')
const base = (id: string) => '/api/challenges/' + encodeURIComponent(id)
async function request(path: string, signal?: AbortSignal, body?: unknown) {
  const timeout = AbortSignal.timeout(30000)
  const res = await fetch(path, {
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    credentials: 'same-origin',
    redirect: 'error',
    cache: 'no-store',
    ...(body !== undefined
      ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
      : {}),
  }).catch(() => {
    throw new PortalError(
      timeout.aborted
        ? '응답 시간이 초과되었습니다.'
        : path.includes('/sandbox/')
          ? '격리 실습 서버에 연결할 수 없습니다.'
          : '학습 서버에 연결할 수 없습니다.',
    )
  })
  if (!res.ok) {
    const err = await res.json().catch(() => null)
    const retry = res.status === 429 ? Math.max(1, Number(res.headers.get('Retry-After')) || 60) : 0
    const reason = err?.error?.message ?? err?.detail
    throw new PortalError(
      typeof reason === 'string' ? reason : '요청을 처리할 수 없습니다. HTTP ' + res.status,
      retry,
    )
  }
  return res
}
async function json<T>(path: string, signal?: AbortSignal, body?: unknown): Promise<T> {
  const res = await request(path, signal, body)
  return res.json().catch(() => {
    throw new PortalError('응답 형식을 확인하세요.')
  })
}
export function sandboxRoute(route: string, id: string, port = window.location.port) {
  if (!/^WEB-0[1-5]$/.test(id) || route !== '/sandbox/' + id)
    throw new PortalError('등록된 WEB 실습 경로가 아닙니다.')
  return port === '8107' ? 'http://127.0.0.1:8108' + route : route
}
export const api = {
  challenges: (s: AbortSignal) => json<{ items: ChallengeCard[] }>('/api/challenges', s),
  progress: (s: AbortSignal) => json<Progress>('/api/stats/progress', s),
  health: (s: AbortSignal) => json<{ sandbox_reachable: boolean }>('/api/health', s),
  detail: (id: string, s: AbortSignal) => json<Detail>(base(id), s),
  rebuild: (seed: number) =>
    json<{ seed: number; rebuilt: number }>('/api/factory/rebuild', undefined, { seed }),
  select: (id: string, label: string) =>
    json<SubmissionResponse>(base(id) + '/select', undefined, { label }),
  submit: (payload: SubmissionRequest) =>
    json<SubmissionResponse>('/api/submissions', undefined, payload),
  sandbox: async (route: string, id: string, s?: AbortSignal) =>
    json<Sandbox>(sandboxRoute(route, id), s),
  check: async (route: string, id: string, choice_id: string) =>
    json<Feedback>(sandboxRoute(route, id), undefined, { choice_id }),
  download: async (id: string, filename: string) => {
    const res = await request(base(id) + '/artifact')
    if (res.headers.get('Content-Type')?.split(';')[0] !== 'application/zip')
      throw new PortalError('ZIP 자료를 받을 수 없습니다.')
    const href = URL.createObjectURL(await res.blob())
    const a = document.createElement('a')
    a.href = href
    a.download = /^[A-Za-z0-9_.-]+\.zip$/i.test(filename) ? filename : id + '.zip'
    a.click()
    window.setTimeout(() => URL.revokeObjectURL(href), 30000)
  },
}
