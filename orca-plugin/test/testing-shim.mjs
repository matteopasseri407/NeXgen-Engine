// Finto di `orca/testing` per eseguire i test di worker e pannelli in Node senza Orca installato.
import assert from 'node:assert/strict'
import { afterEach, beforeEach, describe, test } from 'node:test'
import { ELEMENT_SYMBOL, Fragment, read, resetAllAtoms, setRuntime } from './orca-shim.mjs'

export { assert, afterEach, beforeEach, describe, test }

export function hostError(code, message = code, retryAfterMs) {
  const err = new Error(message)
  err.code = code
  err.retryable = code === 'rate_limited'
  if (retryAfterMs !== undefined) err.retryAfterMs = retryAfterMs
  return err
}

export function mockHost(options = {}) {
  const calls = []
  const refusals = []
  const storage = { ...(options.storage ?? {}) }
  const settings = { ...(options.settings ?? {}) }
  const secrets = { ...(options.secrets ?? {}) }
  const results = { ...(options.requests ? {} : {}), ...(options.results ?? {}) }
  const requests = { ...(options.requests ?? {}) }

  async function invoke(method, params) {
    calls.push({ method, params })
    if (method === 'plugin.request') {
      const name = params?.name
      if (!(name in requests)) throw hostError('unknown_method', `unknown method: ${name}`)
      const entry = requests[name]
      const output = typeof entry === 'function' ? await entry(params?.input) : entry
      return { output }
    }
    if (method in results) {
      const entry = results[method]
      return typeof entry === 'function' ? await entry(params) : entry
    }
    if (method === 'settings.get') return { settings: { ...settings } }
    if (method === 'settings.set') {
      settings[params.key] = params.value
      return { ok: true }
    }
    if (method === 'storage.get') return { value: params.key in storage ? storage[params.key] : null }
    if (method === 'storage.set') {
      storage[params.key] = params.value
      return { ok: true }
    }
    if (method === 'storage.delete') {
      delete storage[params.key]
      return { ok: true }
    }
    if (method === 'storage.keys') return { keys: Object.keys(storage) }
    if (method === 'secrets.get') return { value: params.key in secrets ? secrets[params.key] : null }
    if (method === 'secrets.set') {
      secrets[params.key] = params.value
      return { ok: true }
    }
    if (method === 'secrets.delete') {
      delete secrets[params.key]
      return { ok: true }
    }
    throw hostError('unknown_method', `unknown method: ${method}`)
  }

  return {
    calls,
    refusals,
    callsOf: (method) => calls.filter((c) => c.method === method).map((c) => c.params),
    respond: (method, result) => {
      results[method] = result
    },
    data: () => ({ storage: { ...storage }, settings: { ...settings }, secrets: { ...secrets } }),
    _invoke: invoke
  }
}

export function defineCheck(scenarios) {
  return scenarios
}

function fold(text) {
  return String(text ?? '').replace(/\s+/g, ' ').trim()
}

function matchesPattern(value, pattern) {
  if (pattern === undefined) return true
  if (value === undefined) return false
  if (pattern instanceof RegExp) return pattern.test(value)
  return fold(value) === fold(pattern)
}

function roleFor(type) {
  if (type === 'Button' || type === 'IconButton') return 'button'
  if (type === 'Switch') return 'switch'
  if (type === 'Checkbox') return 'checkbox'
  if (type === 'Input' || type === 'Textarea') return 'textbox'
  return type.toLowerCase()
}

function renderNode(node, path, elements) {
  if (node === null || node === undefined || typeof node === 'boolean') return ''
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) {
    return node.map((child, idx) => renderNode(child, `${path}.${idx}`, elements)).join(' ')
  }
  if (!node || node.$$typeof !== ELEMENT_SYMBOL) return ''

  if (typeof node.type === 'function') {
    const out = node.type(node.props ?? {})
    return renderNode(out, path, elements)
  }
  if (node.type === Fragment) {
    return renderNode(node.props?.children, path, elements)
  }

  const type = String(node.type)
  const props = node.props ?? {}
  const myPath = `${path}/${type}`
  const ownParts = []
  if (typeof props.title === 'string') ownParts.push(props.title)
  if (typeof props.description === 'string') ownParts.push(props.description)
  if (typeof props.label === 'string') ownParts.push(props.label)
  if (Array.isArray(props.items)) {
    for (const item of props.items) {
      if (item && typeof item === 'object') ownParts.push(`${item.label ?? ''} ${item.value ?? ''}`)
    }
  }
  const childText = renderNode(props.children, myPath, elements)
  const text = fold([ownParts.join(' '), childText].filter(Boolean).join(' '))
  const label = props.label !== undefined ? String(props.label) : props.title !== undefined ? String(props.title) : undefined

  elements.push({
    type,
    key: node.key,
    role: roleFor(type),
    label,
    text,
    props,
    disabled: Boolean(props.disabled),
    path: myPath,
    _childrenText: fold(childText)
  })
  return text
}

function queryMatches(el, query) {
  if (query.type !== undefined && el.type !== query.type) return false
  if (query.role !== undefined && el.role !== query.role) return false
  if (query.testId !== undefined && el.key !== query.testId) return false
  if (query.label !== undefined && !matchesPattern(el.label, query.label)) return false
  if (query.text !== undefined) {
    const ok = matchesPattern(el.text, query.text) || matchesPattern(el._childrenText, query.text)
    if (!ok) return false
  }
  return true
}

export async function mount(target, options = {}) {
  resetAllAtoms()
  const host = options.host ?? mockHost()
  const Component = typeof target === 'function' ? target : target.default
  const setup = typeof target === 'function' ? undefined : target.setup
  const postListeners = new Map()
  const eventListeners = new Map()
  const subscriptions = []
  const ac = new AbortController()
  const inFlight = new Set()
  let elements = []
  let renderQueued = false

  function renderNow() {
    renderQueued = false
    elements = []
    if (Component) renderNode({ $$typeof: ELEMENT_SYMBOL, type: Component, props: {} }, '', elements)
  }

  const runtime = {
    locale: options.locale ?? 'en-US',
    theme: options.theme ?? 'dark',
    scheduleRender() {
      renderQueued = true
    },
    request(name, input) {
      const p = host._invoke('plugin.request', { name, input }).then((res) => res.output)
      const tracked = p.catch(() => undefined).finally(() => inFlight.delete(tracked))
      inFlight.add(tracked)
      return p
    },
    hostCall(method, params) {
      const p = host._invoke(method, params)
      const tracked = p.catch(() => undefined).finally(() => inFlight.delete(tracked))
      inFlight.add(tracked)
      return p
    },
    onPost(event, handler) {
      const set = postListeners.get(event) ?? new Set()
      set.add(handler)
      postListeners.set(event, set)
      return { dispose: () => set.delete(handler) }
    },
    onEvent(event, handler) {
      const set = eventListeners.get(event) ?? new Set()
      set.add(handler)
      eventListeners.set(event, set)
      return { dispose: () => set.delete(handler) }
    }
  }

  setRuntime(runtime)

  async function settled() {
    for (let i = 0; i < 20; i++) {
      await Promise.resolve()
      if (inFlight.size > 0) {
        await Promise.allSettled([...inFlight])
        continue
      }
      await new Promise((r) => setTimeout(r, 0))
      if (renderQueued) renderNow()
      if (inFlight.size === 0 && !renderQueued) break
    }
    renderNow()
  }

  if (setup) {
    setup({
      subscriptions,
      signal: ac.signal,
      visible: { __orcaDerived: () => options.visible ?? true },
      panel: { id: options.panelId ?? 'panel' }
    })
  }
  renderNow()
  await settled()

  const findAll = (query) => elements.filter((el) => queryMatches(el, query))
  const find = (query) => {
    const matches = findAll(query)
    return matches.length > 0 ? matches[matches.length - 1] : null
  }
  const mustFind = (targetOrQuery) => {
    if (targetOrQuery && typeof targetOrQuery.path === 'string') return targetOrQuery
    const hit = find(targetOrQuery)
    if (!hit) throw new Error(`Element not found: ${JSON.stringify(targetOrQuery)}`)
    return hit
  }

  return {
    host,
    errors: [],
    warnings: [],
    refusals: host.refusals,
    persisted: { plugin: {}, workspace: {}, storage: host.data().storage },
    find,
    findAll,
    summary: () => elements.map((el) => `${el.type}:${el.text}`),
    tree: () => null,
    async press(t) {
      const el = mustFind(t)
      if (el.disabled) throw new Error(`Element is disabled: ${el.path}`)
      await el.props.onPress?.()
      await settled()
    },
    async toggle(t) {
      const el = mustFind(t)
      if (el.disabled) throw new Error(`Element is disabled: ${el.path}`)
      await el.props.onChange?.(!el.props.checked)
      await settled()
    },
    async type(t, text, opts = {}) {
      const el = mustFind(t)
      if (el.disabled) throw new Error(`Element is disabled: ${el.path}`)
      const prev = String(el.props.value ?? el.props.defaultValue ?? '')
      const next = opts.replace ? text : prev + text
      await el.props.onChange?.(next)
      if (opts.submit) await el.props.onSubmit?.(next)
      await settled()
    },
    async select(t, value) {
      const el = mustFind(t)
      await el.props.onChange?.(value)
      await settled()
    },
    valueOf(t) {
      const el = mustFind(t)
      if (el.type === 'Switch' || el.type === 'Checkbox') return Boolean(el.props.checked)
      return el.props.value ?? el.props.defaultValue ?? ''
    },
    async post(event, payload) {
      for (const fn of postListeners.get(event) ?? []) await fn(payload)
      await settled()
    },
    async emit(event, payload) {
      for (const fn of eventListeners.get(event) ?? []) await fn(payload)
      await settled()
    },
    rerender: async () => renderNow(),
    settled,
    async unmount() {
      ac.abort()
      for (const s of subscriptions) s.dispose?.()
      setRuntime(null)
    }
  }
}

export async function mountWorker(module, options = {}) {
  const host = options.host ?? mockHost()
  const handlers = new Map()
  const commands = new Map()
  const eventHandlers = new Map()
  const logs = []
  const posts = []

  const workerApi = {
    api: { major: 1, minor: 10 },
    grantedCapabilities: options.capabilities ?? [],
    log: (msg) => logs.push(String(msg)),
    host: {
      call: (method, params) => host._invoke(method, params),
      has: () => true
    },
    settings: {
      get: (key) => host._invoke('settings.get').then((r) => (key ? r.settings?.[key] : r.settings)),
      set: (key, value) => host._invoke('settings.set', { key, value }).then(() => undefined),
      onDidChange: () => ({ dispose() {} })
    },
    storage: {
      get: (key) => host._invoke('storage.get', { key }).then((r) => r.value),
      set: (key, value) => host._invoke('storage.set', { key, value }).then(() => undefined),
      delete: (key) => host._invoke('storage.delete', { key }).then(() => undefined),
      keys: () => host._invoke('storage.keys').then((r) => r.keys),
      onDidChange: () => ({ dispose() {} })
    },
    secrets: {
      get: (key) => host._invoke('secrets.get', { key }).then((r) => r.value),
      set: (key, value) => host._invoke('secrets.set', { key, value }).then(() => undefined),
      delete: (key) => host._invoke('secrets.delete', { key }).then(() => undefined)
    },
    panels: {
      handle(name, fn) {
        handlers.set(name, fn)
        return { dispose: () => handlers.delete(name) }
      },
      post(event, payload, opts) {
        posts.push({ event, payload, ...(opts?.panel ? { panel: opts.panel } : {}) })
      }
    },
    commands: {
      register(id, fn) {
        commands.set(id, fn)
        return { dispose: () => commands.delete(id) }
      }
    },
    events: {
      on(event, fn) {
        const set = eventHandlers.get(event) ?? new Set()
        set.add(fn)
        eventHandlers.set(event, set)
        return { dispose: () => set.delete(fn) }
      }
    },
    hooks: {
      on: () => ({ dispose() {} })
    }
  }

  await module.default?.(workerApi)

  return {
    host,
    logs,
    refusals: host.refusals,
    posts,
    async request(name, input, caller) {
      const handler = handlers.get(name)
      if (!handler) throw hostError('unknown_method', `unknown method: ${name}`)
      const ac = new AbortController()
      return handler(input, {
        panel: { id: caller?.panel ?? 'p1', surface: 'panel', contributionId: caller?.panel ?? 'p1' },
        signal: ac.signal
      })
    },
    async emit(event, payload) {
      for (const fn of eventHandlers.get(event) ?? []) await fn(payload)
    },
    async command(id, args) {
      const fn = commands.get(id)
      if (!fn) throw hostError('unknown_command', id)
      return fn(args, { signal: new AbortController().signal })
    },
    async deactivate() {
      await module.deactivate?.()
      handlers.clear()
    }
  }
}
