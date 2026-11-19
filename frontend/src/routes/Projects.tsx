import { App, Button, Form, Input, Modal, Pagination, Popconfirm, Space, Spin } from 'antd'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { useEffect, useRef, useState } from 'react'
import { apiFetch, apiJson, ApiError } from '../api/client'

type Project = {
  id: number
  name: string
  description: string | null
  my_role?: string
}

type PageRes<T> = { items: T[]; total: number; page: number; page_size: number }

type CreateForm = {
  name: string
  description?: string
}

function listUrl(page: number, pageSize: number, search: string) {
  const sp = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  })
  if (search.trim()) sp.set('search', search.trim())
  return `/api/v1/projects/?${sp.toString()}`
}

function errText(ex: unknown): string {
  if (ex instanceof ApiError && typeof ex.body === 'object' && ex.body !== null) {
    const b = ex.body as { message?: string }
    return b.message ?? `请求失败 (${ex.status})`
  }
  if (ex instanceof Error && ex.message) return ex.message
  return '请求失败'
}

export default function Projects() {
  const { message } = App.useApp()
  const qc = useQueryClient()
  const [createOpen, setCreateOpen] = useState(false)
  const [createForm] = Form.useForm<CreateForm>()
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [searchInput, setSearchInput] = useState('')
  const [searchDebounced, setSearchDebounced] = useState('')
  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const t = window.setTimeout(() => {
      setSearchDebounced(searchInput)
      setPage(1)
    }, 400)
    return () => window.clearTimeout(t)
  }, [searchInput])

  const list = useQuery({
    queryKey: ['projects', page, pageSize, searchDebounced],
    queryFn: () => apiJson<PageRes<Project>>(listUrl(page, pageSize, searchDebounced)),
  })

  const create = useMutation({
    mutationFn: (values: CreateForm) =>
      apiJson<Project>('/api/v1/projects/', {
        method: 'POST',
        body: JSON.stringify({
          name: values.name.trim(),
          description: values.description?.trim() || null,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['projects'] })
      setCreateOpen(false)
      createForm.resetFields()
      message.success('项目已创建')
    },
    onError: (e) => message.error(errText(e)),
  })

  const deleteProject = useMutation({
    mutationFn: async (projectId: number) => {
      const res = await apiFetch(`/api/v1/projects/${projectId}`, { method: 'DELETE' })
      if (!res.ok) {
        let body: unknown = null
        try {
          body = await res.json()
        } catch {
          body = { message: '删除失败' }
        }
        throw new ApiError(res.status, body)
      }
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['projects'] })
      message.success('项目已删除')
    },
    onError: (e) => {
      message.error(errText(e))
    },
  })

  if (list.error) {
    return <p className="error">加载失败</p>
  }

  const data = list.data
  const rows = data?.items ?? []
  const total = data?.total ?? 0
  const hasSearch = searchDebounced.trim().length > 0

  return (
    <div className="list-page">
      <div className="list-page-toolbar">
        <Space wrap style={{ width: '100%', justifyContent: 'space-between' }}>
          <div>
            <h1 style={{ marginBottom: 4 }}>项目管理</h1>
            <p className="muted" style={{ marginBottom: 0 }}>
              创建或进入项目后，可在左侧使用需求、用例、知识库与 AI 功能。
            </p>
          </div>
          <Space wrap>
            <Input.Search
              allowClear
              placeholder="搜索项目名称或描述"
              style={{ width: 260 }}
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
            <Button type="primary" onClick={() => setCreateOpen(true)}>
              新建项目
            </Button>
          </Space>
        </Space>
      </div>

      <div className="list-page-body is-projects">
        <div className="list-page-scroll" ref={scrollRef}>
          <Spin spinning={list.isLoading}>
            <h2 style={{ marginTop: 0 }}>全部项目</h2>
            {rows.length === 0 && !list.isLoading ? (
              <p className="muted">
                {hasSearch
                  ? '未找到匹配的项目，试试其他关键词。'
                  : '暂无项目，点击「新建项目」开始。'}
              </p>
            ) : (
              <div className="project-grid" style={{ marginTop: 0 }}>
                {rows.map((p) => (
                  <article key={p.id} className="project-card">
                    <h3>{p.name}</h3>
                    {p.description && <p className="muted">{p.description}</p>}
                    {!p.description && <p className="muted">无描述</p>}
                    <div className="project-card-actions">
                      <Space wrap>
                        <Link to={`/projects/${p.id}/dashboard`} className="btn primary">
                          进入项目
                        </Link>
                        {p.my_role === 'admin' && (
                          <Popconfirm
                            title={`确定删除项目「${p.name}」？`}
                            description="将永久删除需求、用例、知识库等全部数据，不可恢复。"
                            onConfirm={() => deleteProject.mutate(p.id)}
                            okButtonProps={{ danger: true, loading: deleteProject.isPending }}
                          >
                            <Button danger>删除</Button>
                          </Popconfirm>
                        )}
                      </Space>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </Spin>
        </div>
        {total > 0 && (
          <div className="list-card-pagination">
            <Pagination
              current={page}
              pageSize={pageSize}
              total={total}
              showSizeChanger
              showTotal={(t) => `共 ${t} 个项目`}
              pageSizeOptions={[10, 20, 50, 100]}
              onChange={(p, s) => {
                setPage(p)
                setPageSize(s)
                scrollRef.current?.scrollTo(0, 0)
              }}
            />
          </div>
        )}
      </div>

      <Modal
        title="新建项目"
        open={createOpen}
        onCancel={() => {
          setCreateOpen(false)
          createForm.resetFields()
        }}
        onOk={() =>
          void createForm.validateFields().then((values) => create.mutate(values))
        }
        confirmLoading={create.isPending}
        okText="创建"
        destroyOnHidden
      >
        <Form form={createForm} layout="vertical">
          <Form.Item
            name="name"
            label="名称"
            rules={[
              { required: true, message: '请输入项目名称' },
              { whitespace: true, message: '请输入项目名称' },
            ]}
          >
            <Input placeholder="例如：移动端 2.0" maxLength={255} />
          </Form.Item>
          <Form.Item name="description" label="描述">
            <Input.TextArea rows={3} placeholder="一句话说明项目范围（可选）" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}