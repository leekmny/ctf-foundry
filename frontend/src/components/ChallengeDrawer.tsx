import { useEffect, useRef, useState } from 'react'
import { Check, Download, Eye, EyeOff, X } from 'lucide-react'
import { api, message, PortalError } from '../api/client'
import type { ChallengeCard, Detail } from '../types/ctf'
import { trackInfo, tiers } from '../tracks'
import WebPractice from './WebPractice'

interface Props {
  card: ChallengeCard
  close: () => void
  opened: () => void
  solved: () => void
  cooldown: number
  limit: (seconds: number) => void
}
export default function ChallengeDrawer({ card, close, opened, solved, cooldown, limit }: Props) {
  const ref = useRef<HTMLDialogElement>(null)
  const [detail, show] = useState<Detail>()
  const [error, fail] = useState('')
  const [version, retry] = useState(0)
  const [downloadError, notice] = useState('')
  const [downloading, getting] = useState(false)
  const [manual, mode] = useState(false)
  const [reveal, display] = useState(false)
  const [label, select] = useState('')
  const [token, edit] = useState('')
  const [submitting, wait] = useState(false)
  const [feedback, report] = useState<{ correct: boolean; text: string }>()
  const { id, title, track, summary, artifact_filename, sandbox_route, tier } = card
  const Icon = trackInfo[track].icon
  const viewed = useRef(opened)
  viewed.current = opened
  useEffect(() => {
    const el = ref.current!
    const before = document.activeElement
    if (el.showModal) el.showModal()
    else el.setAttribute('open', '')
    return () => {
      el.close?.()
      if (before instanceof HTMLElement) before.focus({ preventScroll: true })
    }
  }, [])
  useEffect(() => {
    const ctrl = new AbortController()
    fail('')
    api
      .detail(id, ctrl.signal)
      .then((data) => {
        if (ctrl.signal.aborted) return
        show(data)
        viewed.current()
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) fail(message(e))
      })
    return () => ctrl.abort()
  }, [id, version])
  async function download() {
    if (!artifact_filename || downloading) return
    getting(true)
    notice('')
    try {
      await api.download(id, artifact_filename)
    } catch (e) {
      notice(message(e))
    } finally {
      getting(false)
    }
  }
  function choose(s: string) {
    select(s)
    mode(false)
    report(undefined)
  }
  const validToken = /^ctf\{[a-f0-9]{32}\}$/.test(token.trim())
  const canSubmit = !submitting && !cooldown && (manual ? validToken : !!label)
  async function submit() {
    if (!canSubmit) return
    wait(true)
    report(undefined)
    try {
      const result = manual
        ? await api.submit({ challenge_id: id, token: token.trim() })
        : await api.select(id, label)
      if (result.accepted) {
        solved()
        edit('')
        display(false)
      }
      report({
        correct: result.accepted,
        text: result.accepted
          ? '정답입니다. 학습 진도에 반영했습니다.'
          : '정답과 다릅니다. 자료를 다시 확인하세요.',
      })
    } catch (e) {
      if (e instanceof PortalError && e.retryAfter) limit(e.retryAfter)
      else report({ correct: false, text: message(e) })
    } finally {
      wait(false)
    }
  }
  return (
    <dialog
      ref={ref}
      className={'drawer ' + track}
      aria-labelledby="challenge-title"
      onCancel={(e) => {
        e.preventDefault()
        if (!submitting) close()
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget && !submitting) close()
      }}
    >
      <div className="drawer-head">
        <Icon />
        <code>{id}</code>
        <span>{tiers[tier]}</span>
        {card.completed && (
          <span className="done">
            <Check />
            완료
          </span>
        )}
        <button className="icon" aria-label="상세 닫기" onClick={close} disabled={submitting}>
          <X />
        </button>
      </div>
      <div className="drawer-body">
        <h2 id="challenge-title">{title}</h2>
        <p className="domain">{card.security_domain}</p>
        <p>{summary}</p>
        {error ? (
          <div role="alert">
            {error} <button onClick={() => retry((v) => v + 1)}>다시 시도</button>
          </div>
        ) : !detail ? (
          <p role="status">문제를 불러오는 중입니다.</p>
        ) : (
          <>
            <section className="guide">
              <h3>개념 가이드</h3>
              <p>{detail.concept_guide}</p>
            </section>
            <section className="exercise">
              <h3>실습 문제</h3>
              <p>{detail.exercise.prompt}</p>
              {artifact_filename && (
                <>
                  <button className="zip" onClick={() => void download()} disabled={downloading}>
                    <Download />
                    {downloading ? '자료 받는 중…' : 'ZIP 다운로드'}
                  </button>
                  <p className="hint">
                    압축을 풀고 <code>exercise.json</code>과 함께 제공된 자료를 분석하세요.
                    {sandbox_route ? ' ZIP 없이 WEB 실습으로도 풀 수 있습니다.' : ''}
                  </p>
                  {downloadError && <p role="alert">{downloadError}</p>}
                </>
              )}
            </section>
            {track === 'WEB' && sandbox_route && (
              <WebPractice
                id={id}
                route={sandbox_route}
                choose={choose}
                labels={detail.exercise.choices.map((c) => c.label)}
                locked={submitting}
              />
            )}
            <form
              className="submit"
              onSubmit={(e) => {
                e.preventDefault()
                void submit()
              }}
            >
              <div className="modes">
                <button
                  type="button"
                  disabled={submitting}
                  aria-pressed={!manual}
                  onClick={() => {
                    mode(false)
                    report(undefined)
                  }}
                >
                  결과 선택
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  aria-pressed={manual}
                  onClick={() => {
                    mode(true)
                    report(undefined)
                  }}
                >
                  토큰 입력
                </button>
              </div>
              {manual ? (
                <div className="token">
                  <label htmlFor="token">검증 토큰</label>
                  <div>
                    <input
                      id="token"
                      type={reveal ? 'text' : 'password'}
                      maxLength={256}
                      spellCheck={false}
                      autoComplete="off"
                      autoCapitalize="off"
                      aria-describedby="format"
                      disabled={submitting}
                      value={token}
                      onChange={(e) => {
                        edit(e.target.value)
                        report(undefined)
                      }}
                    />
                    <button
                      type="button"
                      className="icon"
                      aria-label={reveal ? '토큰 숨기기' : '토큰 보기'}
                      onClick={() => display(!reveal)}
                    >
                      {reveal ? <EyeOff /> : <Eye />}
                    </button>
                  </div>
                  <p id="format" className="hint">
                    exercise.json에서 결과 옆 토큰을 복사하세요. ctf 뒤의 중괄호 안에는 소문자 16진수
                    32자리가 들어갑니다.
                  </p>
                  {token && !validToken && <p role="alert">토큰 형식을 확인하세요.</p>}
                </div>
              ) : (
                <fieldset disabled={submitting}>
                  <legend>분석 결과와 일치하는 항목을 고르세요.</legend>
                  {detail.exercise.choices.map((c) => (
                    <label key={c.label} className="choice">
                      <input
                        type="radio"
                        name="result"
                        checked={label === c.label}
                        onChange={() => choose(c.label)}
                        value={c.label}
                      />
                      {c.label}
                    </label>
                  ))}
                </fieldset>
              )}
              {cooldown > 0 && (
                <p role="alert">제출 횟수가 많습니다. {cooldown}초 후 다시 제출하세요.</p>
              )}
              {feedback && (
                <p role="status" className={feedback.correct ? 'correct' : 'incorrect'}>
                  {feedback.text}
                </p>
              )}
              <button className="primary" disabled={!canSubmit}>
                {submitting ? '제출 중…' : manual ? '토큰 제출' : '결과 제출'}
              </button>
            </form>
          </>
        )}
      </div>
    </dialog>
  )
}
