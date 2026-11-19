import { AppstoreOutlined, NodeIndexOutlined, TableOutlined } from '@ant-design/icons'
import { Segmented } from 'antd'
import { useState } from 'react'

export type DraftViewMode = 'table' | 'grid' | 'mindmap'

const STORAGE_KEY = 'list-view:ai-generate-drafts'

function readStored(): DraftViewMode {
  try {
    const v = localStorage.getItem(STORAGE_KEY)
    if (v === 'grid' || v === 'table' || v === 'mindmap') return v
  } catch {
    /* ignore */
  }
  return 'grid'
}

export function useDraftViewMode(): [DraftViewMode, (mode: DraftViewMode) => void] {
  const [mode, setModeState] = useState<DraftViewMode>(() => readStored())

  const setMode = (next: DraftViewMode) => {
    setModeState(next)
    try {
      localStorage.setItem(STORAGE_KEY, next)
    } catch {
      /* ignore */
    }
  }

  return [mode, setMode]
}

type Props = {
  value: DraftViewMode
  onChange: (mode: DraftViewMode) => void
}

export default function DraftViewToggle({ value, onChange }: Props) {
  return (
    <Segmented<DraftViewMode>
      value={value}
      onChange={onChange}
      options={[
        { value: 'table', icon: <TableOutlined />, label: '表格' },
        { value: 'grid', icon: <AppstoreOutlined />, label: '宫格' },
        { value: 'mindmap', icon: <NodeIndexOutlined />, label: '脑图' },
      ]}
    />
  )
}