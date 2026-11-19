import { apiFetch, ApiError } from '../api/client'

export async function downloadExport(
  path: string,
  init: RequestInit,
  fallbackName: string,
): Promise<void> {
  const res = await apiFetch(path, init)
  if (!res.ok) {
    const text = await res.text()
    let data: unknown = text
    try {
      data = text ? JSON.parse(text) : null
    } catch {
      /* keep text */
    }
    throw new ApiError(res.status, data)
  }
  const blob = await res.blob()
  const cd = res.headers.get('Content-Disposition') || ''
  const m = /filename="?([^";]+)"?/i.exec(cd)
  const filename = m?.[1] || fallbackName
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}