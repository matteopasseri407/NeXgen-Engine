// Finto leggero del modulo `orca` (componenti, atomi, env, plugin) per eseguire i test in Node senza Orca.
const state = globalThis.__orcaShimState ?? {
  atoms: new Map(),
  nextAtomId: 1,
  runtime: null
}
globalThis.__orcaShimState = state

export const ELEMENT_SYMBOL = Symbol.for('orca.element')
export const Fragment = Symbol.for('orca.Fragment')

export function jsx(type, props, key) {
  const merged = key !== undefined ? { ...props, key: String(key) } : { ...props }
  return { $$typeof: ELEMENT_SYMBOL, type, key: merged.key !== undefined ? String(merged.key) : undefined, props: merged }
}
export const jsxs = jsx
export const jsxDEV = jsx
export function h(type, props, ...children) {
  return jsx(type, { ...(props ?? {}), children: children.length <= 1 ? children[0] : children })
}

export function atom(keyOrInitial, maybeInitial) {
  const hasKey = arguments.length >= 2 && typeof keyOrInitial === 'string'
  const id = hasKey ? `key:${keyOrInitial}` : `anon:${state.nextAtomId++}`
  const initial = hasKey ? maybeInitial : keyOrInitial
  if (!state.atoms.has(id)) {
    state.atoms.set(id, { initial, value: initial })
  }
  return { __orcaAtomId: id }
}

export function derived(compute) {
  return { __orcaDerived: compute }
}

export function read(target) {
  if (target && typeof target.__orcaDerived === 'function') return target.__orcaDerived()
  const entry = state.atoms.get(target?.__orcaAtomId)
  return entry ? entry.value : undefined
}

export function set(target, value) {
  const entry = state.atoms.get(target?.__orcaAtomId)
  if (!entry) return
  entry.value = value
  state.runtime?.scheduleRender?.()
}

export function update(target, updater) {
  set(target, updater(read(target)))
}

export function resetAllAtoms() {
  for (const entry of state.atoms.values()) {
    entry.value = entry.initial
  }
}

export function setRuntime(rt) {
  state.runtime = rt
}

export const env = {
  get locale() {
    return state.runtime?.locale ?? 'en-US'
  },
  get theme() {
    return { colorScheme: state.runtime?.theme ?? 'dark' }
  },
  client: 'desktop'
}

export const api = { major: 1, minor: 10 }
export const ui = { catalog: 4, has: () => true }

export const plugin = {
  request(name, input, _options) {
    if (!state.runtime) return Promise.reject(new Error('no mounted runtime'))
    return state.runtime.request(name, input)
  },
  on(event, handler) {
    if (!state.runtime) return { dispose() {} }
    return state.runtime.onPost(event, handler)
  }
}

export function on(event, handler) {
  if (!state.runtime) return { dispose() {} }
  return state.runtime.onEvent(event, handler)
}

export const host = {
  call(method, params) {
    if (!state.runtime) return Promise.reject(new Error('no mounted runtime'))
    return state.runtime.hostCall(method, params)
  },
  has: () => true
}

export const storage = {
  get: (key) => host.call('storage.get', { key }).then((r) => r.value),
  set: (key, value) => host.call('storage.set', { key, value }).then(() => undefined),
  delete: (key) => host.call('storage.delete', { key }).then(() => undefined),
  keys: () => host.call('storage.keys').then((r) => r.keys),
  onDidChange: () => ({ dispose() {} })
}

export const settings = {
  get: (key) => host.call('settings.get').then((r) => (key ? r.settings?.[key] : r.settings)),
  set: (key, value) => host.call('settings.set', { key, value }).then(() => undefined),
  onDidChange: () => ({ dispose() {} })
}

export const secrets = {
  get: (key) => host.call('secrets.get', { key }).then((r) => r.value),
  set: (key, value) => host.call('secrets.set', { key, value }).then(() => undefined),
  delete: (key) => host.call('secrets.delete', { key }).then(() => undefined)
}

export function mount() {}

export const Stack = 'Stack'
export const Row = 'Row'
export const Text = 'Text'
export const Heading = 'Heading'
export const Button = 'Button'
export const IconButton = 'IconButton'
export const Badge = 'Badge'
export const Card = 'Card'
export const List = 'List'
export const ListItem = 'ListItem'
export const Input = 'Input'
export const Switch = 'Switch'
export const Select = 'Select'
export const Separator = 'Separator'
export const Progress = 'Progress'
export const Spinner = 'Spinner'
export const EmptyState = 'EmptyState'
export const Link = 'Link'
export const Code = 'Code'
export const Textarea = 'Textarea'
export const Checkbox = 'Checkbox'
export const RadioGroup = 'RadioGroup'
export const Slider = 'Slider'
export const Field = 'Field'
export const Tabs = 'Tabs'
export const Tab = 'Tab'
export const Collapsible = 'Collapsible'
export const Toolbar = 'Toolbar'
export const Grid = 'Grid'
export const Table = 'Table'
export const Tree = 'Tree'
export const Markdown = 'Markdown'
export const CodeView = 'CodeView'
export const Image = 'Image'
export const KeyValue = 'KeyValue'
export const Callout = 'Callout'
export const Skeleton = 'Skeleton'
export const RelativeTime = 'RelativeTime'
export const Box = 'Box'
