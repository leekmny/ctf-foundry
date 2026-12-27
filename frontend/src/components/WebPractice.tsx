import { useEffect, useState } from 'react'
import { MonitorPlay } from 'lucide-react'
import type { Feedback, Sandbox } from '../types/ctf'
import { api, message } from '../api/client'

interface Props {
  id: string
  route: string
  choose: (s: string) => void
  labels: string[]
  locked: boolean
}
export default function WebPractice({ id, route, choose, labels, locked }: Props) {
  const [open, toggle] = useState(false)
  const [sandbox, show] = useState<Sandbox>()
  const [answer, set] = useState('')
  const [feedback, report] = useState<Feedback>()
  const [busy, wait] = useState(false)
  const [error, fail] = useState('')
  useEffect(() => {
    if (!open || sandbox) return
    const ctrl = new AbortController()
    fail('')
    api
      .sandbox(route, id, ctrl.signal)
      .then((data) => {
        if (!ctrl.signal.aborted) show(data)
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) fail(message(e))
      })
    return () => ctrl.abort()
  }, [open, id, route, sandbox])
  async function check() {
    if (busy || locked || !answer) return
    wait(true)
    fail('')
    report(undefined)
    try {
      const result = await api.check(route, id, answer)
      report(result)
      if (result.correct && labels.includes(result.result)) choose(result.result)
    } catch (e) {
      fail(message(e))
    } finally {
      wait(false)
    }
  }
  return (
    <section className="web">
      <button
        className="sandbox-toggle"
        aria-expanded={open}
        aria-controls="sandbox"
        onClick={() => toggle(!open)}
      >
        <MonitorPlay />
        {open ? 'WEB 실습 닫기' : 'WEB 실습 열기'}
      </button>
      <div id="sandbox" hidden={!open}>
        {error && <p role="alert">{error}</p>}
        {!sandbox && !error && <p role="status">격리 실습을 여는 중입니다.</p>}
        {sandbox && (
          <>
            <h3>{sandbox.title}</h3>
            <fieldset disabled={busy || locked}>
              <legend>{sandbox.prompt}</legend>
              {sandbox.choices.map((c) => (
                <label key={c.id} className="choice">
                  <input
                    type="radio"
                    name="sandbox-answer"
                    value={c.id}
                    checked={c.id === answer}
                    onChange={() => {
                      set(c.id)
                      report(undefined)
                    }}
                  />
                  {c.label}
                </label>
              ))}
            </fieldset>
            <button className="verify" disabled={!answer || busy || locked} onClick={() => void check()}>
              {busy ? '확인 중…' : '실습 확인'}
            </button>
            {feedback && (
              <div className={feedback.correct ? 'correct' : 'incorrect'} role="status">
                <p>{feedback.feedback}</p>
                {feedback.result && (
                  <p>
                    실습 결과 · <strong>{feedback.result}</strong>
                  </p>
                )}
                {feedback.correct && (
                  <p>
                    {labels.includes(feedback.result)
                      ? '결과를 선택했습니다.'
                      : '아래에서 같은 결과를 선택하세요.'}{' '}
                    ‘결과 제출’을 눌러야 완료됩니다.
                  </p>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </section>
  )
}
