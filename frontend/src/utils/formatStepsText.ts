import { STEPS_EXPECTED_PLACEHOLDER } from '../constants/testcase'

export type StepLike = { order: number; action: string; expected?: string | null }

export function formatStepsText(steps: StepLike[] | undefined | null): string {
  const sorted = [...(steps ?? [])].sort((a, b) => a.order - b.order)
  if (sorted.length === 0) return ''
  const withAction = sorted.filter((s) => (s.action || '').trim())
  if (withAction.length === 0) return ''
  if (
    withAction.length === 1 &&
    (!withAction[0].expected?.trim() || withAction[0].expected?.trim() === STEPS_EXPECTED_PLACEHOLDER)
  ) {
    return withAction[0].action.trim()
  }
  return withAction
    .map((s, i) => {
      const n = i + 1
      const action = (s.action || '').trim()
      const expected = (s.expected || '').trim()
      if (expected && expected !== STEPS_EXPECTED_PLACEHOLDER) {
        return `${n}. ${action}\n   期望：${expected}`
      }
      return `${n}. ${action}`
    })
    .join('\n\n')
}