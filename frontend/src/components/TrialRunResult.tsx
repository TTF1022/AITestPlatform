import { Tag, Typography } from 'antd'
import { ExploreShotThumb } from './ExploreShotThumb'

export type TrialStepResult = {
  phase?: 'login' | 'business' | string
  order?: number
  action?: string
  selector?: string
  status?: string
  duration_ms?: number | null
  error_message?: string
  screenshot_key?: string
  url?: string
}

export type TrialResult = {
  case_id?: string
  status?: string
  step_results?: TrialStepResult[]
}

function statusLabel(status: string) {
  if (status === 'passed') return '通过'
  if (status === 'running') return '执行中'
  if (status === 'failed') return '失败'
  return '出错'
}

function statusColor(status: string) {
  if (status === 'passed') return 'success'
  if (status === 'running') return 'processing'
  return 'error'
}

export function TrialRunResult({
  projectId,
  sessionId,
  trial,
  status,
  caseId,
}: {
  projectId: number
  sessionId: number
  trial?: TrialResult | null
  status?: string | null
  caseId?: string | null
}) {
  if (!trial || !status || (caseId && trial.case_id !== caseId)) return null
  const steps = Array.isArray(trial.step_results) ? trial.step_results : []

  return (
    <section className="ui-agent-trial-result" aria-label="试跑执行明细">
      <div className="ui-agent-trial-result-head">
        <Typography.Text strong>试跑执行明细</Typography.Text>
        <Tag color={statusColor(status)}>{statusLabel(status)}</Tag>
        <Typography.Text type="secondary">{steps.length} 个步骤</Typography.Text>
      </div>
      {steps.length ? (
        <div className="ui-agent-trial-step-list">
          {steps.map((step, index) => {
            const stepStatus = String(step.status || 'error')
            const phase = step.phase === 'login' ? '前置登录' : '业务步骤'
            return (
              <div
                className={`ui-agent-trial-step is-${stepStatus}`}
                key={`${step.phase || 'business'}-${step.order ?? index}-${index}`}
              >
                <div className="ui-agent-trial-step-info">
                  <div className="ui-agent-trial-step-title">
                    <Tag color={statusColor(stepStatus)}>{statusLabel(stepStatus)}</Tag>
                    <Typography.Text strong>
                      {index + 1}. {step.action || 'script'}
                    </Typography.Text>
                    <Typography.Text type="secondary">{phase}</Typography.Text>
                    {typeof step.duration_ms === 'number' && (
                      <Typography.Text type="secondary">{step.duration_ms} ms</Typography.Text>
                    )}
                  </div>
                  {step.selector && (
                    <Typography.Text code className="ui-agent-trial-step-selector">
                      {step.selector}
                    </Typography.Text>
                  )}
                  {step.url && (
                    <Typography.Text
                      type="secondary"
                      className="ui-agent-trial-step-url"
                      ellipsis={{ tooltip: step.url }}
                    >
                      {step.url}
                    </Typography.Text>
                  )}
                  {step.error_message && (
                    <Typography.Paragraph type="danger" className="ui-agent-trial-step-error">
                      {step.error_message}
                    </Typography.Paragraph>
                  )}
                </div>
                {step.screenshot_key && (
                  <ExploreShotThumb
                    projectId={projectId}
                    sessionId={sessionId}
                    storageKey={step.screenshot_key}
                    width={140}
                  />
                )}
              </div>
            )
          })}
        </div>
      ) : (
        <Typography.Text type="secondary">
          {status === 'running' ? '正在等待步骤结果…' : '本次试跑没有可展示的页面步骤。'}
        </Typography.Text>
      )}
    </section>
  )
}
