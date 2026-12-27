import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import App from '../App'
import { api, sandboxRoute } from '../api/client'
import type { ChallengeCard, ChallengeTrack } from '../types/ctf'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

const tracks: ChallengeTrack[] = ['WEB', 'FORENSICS', 'REVERSING', 'CRYPTO']
const rows: ChallengeCard[] = tracks.flatMap((track) =>
  Array.from({ length: 5 }, (_, i) => {
    const id = track.slice(0, 3) + '-0' + (i + 1)
    return {
      id,
      title: id + ' 실습',
      track,
      security_domain: '교육용 모의 데이터',
      summary: '자료의 내용을 확인하세요.',
      tier: 'INTRO' as const,
      completed: false,
      guidance_viewed: false,
      artifact_filename: id + '.zip',
      sandbox_route: track === 'WEB' ? '/sandbox/' + id : null,
    }
  }),
)
const ok = (data: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(data), { status, headers })
function portal(status = 200) {
  let seed = 2026
  const done = new Set<string>()
  const exercise = {
    prompt: '확인한 결과를 고르세요.',
    choices: ['검사 전', '검사 후', '변경 중', '미확인'].map((label) => ({ label })),
  }
  const fetcher = vi.fn(async (url: string, init?: RequestInit) => {
    const payload = JSON.parse(String(init?.body ?? '{}'))
    if (url === '/api/health')
      return ok({ status: 'ok', challenges_loaded: 20, sandbox_reachable: true })
    if (url === '/api/challenges')
      return ok({ items: rows.map((r) => ({ ...r, completed: done.has(r.id) })) })
    if (url === '/api/stats/progress')
      return ok({
        total: 20,
        seed,
        completed: done.size,
        by_track: Object.fromEntries(
          tracks.map((track) => [track, rows.filter((r) => r.track === track && done.has(r.id)).length]),
        ),
      })
    if (url === '/api/factory/rebuild') {
      if (seed !== payload.seed) done.clear()
      seed = payload.seed
      return ok({ rebuilt: 20, seed })
    }
    if (url.endsWith('/artifact'))
      return ok({ error: { code: 'ARTIFACT_CHANGED', message: '자료가 변경되었습니다.' } }, 409)
    if (url === '/sandbox/WEB-01')
      return init?.method === 'POST'
        ? ok({ correct: true, feedback: '학습 내용을 확인했습니다.', result: '검사 후' })
        : ok({
            id: 'WEB-01',
            title: '모의 실습',
            prompt: '어떤 상태입니까?',
            choices: [{ id: 'test-choice', label: '선택 확인' }],
          })
    if (url === '/api/submissions' || url.endsWith('/select')) {
      if (status === 429)
        return ok({ error: { code: 'RATE_LIMITED', message: '제출 횟수가 많습니다.' } }, 429, {
          'Retry-After': '15',
        })
      const id = payload.challenge_id ?? url.split('/')[3]
      const accepted = payload.label === '검사 후'
      if (accepted) done.add(id)
      return ok({ accepted, challenge_id: id, message: 'checked' })
    }
    const challenge = rows.find((r) => r.id === url.split('/').at(-1))
    if (challenge) return ok({ challenge, concept_guide: '입력과 결과를 비교하세요.', exercise })
    throw new Error('테스트에 없는 요청')
  })
  vi.stubGlobal('fetch', fetcher)
  return fetcher
}
async function open(id = 'FOR-01') {
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: new RegExp(id + ' 실습') }))
  return screen.findByRole('dialog')
}
it('20개 챌린지와 4개 축에 대한 진행도를 그린다', async () => {
  portal()
  render(<App />)
  expect((await screen.findAllByRole('button', { name: /실습$/ })).length).toBe(20)
  expect(screen.getByRole('img', { name: /트랙별 완료율/ }).tagName.toLowerCase()).toBe('svg')
  expect(screen.getByRole('progressbar').getAttribute('aria-valuemax')).toBe('20')
})
it('트랙 선택과 키보드 전환 시 카드를 다섯 개씩 표시한다', async () => {
  portal()
  render(<App />)
  const tab = await screen.findByRole('tab', { name: /WEB/ })
  fireEvent.click(tab)
  expect(screen.getAllByRole('button', { name: /실습$/ })).toHaveLength(5)
  expect(screen.queryByRole('button', { name: /FOR-01/ })).toBeNull()
  fireEvent.keyDown(tab, { key: 'ArrowRight' })
  expect(screen.getByRole('tab', { name: /FORENSICS/ }).getAttribute('aria-selected')).toBe('true')
  expect(screen.getAllByRole('button', { name: /FOR-.*실습$/ })).toHaveLength(5)
})
it('오답 후 재시도해 정답을 제출하면 진행도도 갱신된다', async () => {
  const request = portal()
  const panel = within(await open())
  expect(await panel.findByText('입력과 결과를 비교하세요.')).toBeTruthy()
  fireEvent.click(panel.getByRole('radio', { name: /검사 전/ }))
  fireEvent.click(panel.getByRole('button', { name: '결과 제출' }))
  expect(await panel.findByText(/다시 확인/)).toBeTruthy()
  fireEvent.click(panel.getByRole('radio', { name: /검사 후/ }))
  fireEvent.click(panel.getByRole('button', { name: '결과 제출' }))
  expect(await panel.findByText(/정답입니다/)).toBeTruthy()
  expect(request).toHaveBeenCalledWith(
    '/api/challenges/FOR-01/select',
    expect.objectContaining({ body: JSON.stringify({ label: '검사 후' }) }),
  )
  await waitFor(() =>
    expect(screen.getByRole('progressbar', { hidden: true }).getAttribute('aria-valuenow')).toBe('1'),
  )
})
it('모의 실습 성공은 선택지만 채우고 제출은 직접 해야 한다', async () => {
  const request = portal()
  const panel = within(await open('WEB-01'))
  fireEvent.click(await panel.findByRole('button', { name: 'WEB 실습 열기' }))
  fireEvent.click(await panel.findByRole('radio', { name: /선택 확인/ }))
  fireEvent.click(panel.getByRole('button', { name: '실습 확인' }))
  expect(await panel.findByText(/학습 내용을 확인했습니다/)).toBeTruthy()
  expect((panel.getByRole('radio', { name: /검사 후/ }) as HTMLInputElement).checked).toBe(true)
  expect(request.mock.calls.some(([url]) => url.endsWith('/select'))).toBe(false)
  fireEvent.click(panel.getByRole('button', { name: '결과 제출' }))
  expect(await panel.findByText(/정답입니다/)).toBeTruthy()
})
it('토큰 형식 검사를 거쳐 직접 제출하고 429를 안내한다', async () => {
  const request = portal(429)
  const panel = within(await open())
  fireEvent.click(await panel.findByRole('button', { name: '토큰 입력' }))
  const input = panel.getByLabelText('검증 토큰')
  fireEvent.change(input, { target: { value: '잘못된 토큰' } })
  const submit = panel.getByRole('button', { name: '토큰 제출' })
  expect(submit.hasAttribute('disabled')).toBe(true)
  const token = 'ctf{' + 'e'.repeat(32) + '}'
  fireEvent.change(input, { target: { value: token } })
  fireEvent.click(submit)
  expect(await panel.findByText(/15초/)).toBeTruthy()
  expect(submit.hasAttribute('disabled')).toBe(true)
  expect(request).toHaveBeenCalledWith(
    '/api/submissions',
    expect.objectContaining({ body: JSON.stringify({ challenge_id: 'FOR-01', token }) }),
  )
})
it('시드 변경 시 초기화 범위를 알리고 확인 전에는 요청하지 않는다', async () => {
  const request = portal()
  render(<App />)
  const input = await screen.findByLabelText('빌드 시드')
  fireEvent.change(input, { target: { value: '2027' } })
  fireEvent.click(screen.getByRole('button', { name: '시드 리빌드' }))
  expect(screen.getByText(/제출 기록.*초기화/)).toBeTruthy()
  expect(request.mock.calls.some(([url]) => url.endsWith('/rebuild'))).toBe(false)
  fireEvent.click(screen.getByRole('button', { name: '초기화 후 리빌드' }))
  await waitFor(() =>
    expect(request).toHaveBeenCalledWith(
      '/api/factory/rebuild',
      expect.objectContaining({ body: '{"seed":2027}' }),
    ),
  )
})
it('로컬 실습 외의 주소는 요청하지 않는다', async () => {
  const request = portal()
  for (const url of [
    'https://example.com',
    '//example.com/a',
    '/sandbox/../api/health',
    '/sandbox/WEB-01?other',
    '/sandbox/WEB-08',
  ]) {
    await expect(api.sandbox(url, 'WEB-01')).rejects.toThrow()
  }
  expect(request.mock.calls.length).toBe(0)
})
it('포털에서 직접 열면 고정 루프백 주소만 사용하고 Vite는 프록시를 통한다', () => {
  expect(sandboxRoute('/sandbox/WEB-01', 'WEB-01', '8107')).toBe('http://127.0.0.1:8108/sandbox/WEB-01')
  expect(sandboxRoute('/sandbox/WEB-01', 'WEB-01', '5106')).toBe('/sandbox/WEB-01')
  expect(() => sandboxRoute('/sandbox/WEB-02', 'WEB-01', '8107')).toThrow()
})
it('변조된 ZIP에 대한 오류가 나도 문제를 다시 볼 수 있다', async () => {
  const request = portal()
  const panel = within(await open('REV-03'))
  fireEvent.click(await panel.findByRole('button', { name: 'ZIP 다운로드' }))
  expect(await panel.findByText('자료가 변경되었습니다.')).toBeTruthy()
  expect(request).toHaveBeenCalledWith(
    '/api/challenges/REV-03/artifact',
    expect.objectContaining({ redirect: 'error' }),
  )
  expect(panel.getByRole('button', { name: 'ZIP 다운로드' }).hasAttribute('disabled')).toBe(false)
})
it('중복 정답을 한 번만 집계하고 같은 시드로 자료를 다시 만들어도 진도를 표시한다', async () => {
  portal()
  const panel = within(await open())
  fireEvent.click(await panel.findByRole('radio', { name: /검사 후/ }))
  for (let i = 0; i < 2; i++) {
    fireEvent.click(panel.getByRole('button', { name: '결과 제출' }))
    expect(await panel.findByText(/정답입니다/)).toBeTruthy()
  }
  fireEvent.click(panel.getByRole('button', { name: '상세 닫기' }))
  expect(screen.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('1')
  expect(screen.getByRole('img', { name: /포렌식 20%/ })).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: '시드 리빌드' }))
  expect(await screen.findByText(/20개 자료를 다시 만들었습니다/)).toBeTruthy()
  expect(screen.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('1')
})
it('시드 상한을 넘기거나 음수를 입력할 때 리빌드를 차단한다', async () => {
  const request = portal()
  render(<App />)
  const input = await screen.findByLabelText('빌드 시드')
  for (const value of ['2147483648', '-1', '1.5', '']) {
    fireEvent.change(input, { target: { value } })
    expect(screen.getByRole('button', { name: '시드 리빌드' }).hasAttribute('disabled')).toBe(true)
  }
  expect(request.mock.calls.some(([url]) => url.endsWith('/rebuild'))).toBe(false)
})
