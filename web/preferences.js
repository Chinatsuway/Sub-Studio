import { call, guard } from './client.js'

export async function initPreferences(app) {
  let confirmed = await call('settings')
  const pending = []
  const listeners = new Set()
  let tail = Promise.resolve()

  function apply() {
    const settings = {}
    let changed = false
    for (const [group, values] of Object.entries(confirmed.settings)) {
      const next = { ...values }
      for (const edits of pending) {
        const patch = edits?.[group]
        if (!patch) continue
        for (const key of Object.keys(values)) if (Object.hasOwn(patch, key)) next[key] = patch[key]
      }
      const previous = app.preferences?.[group]
      if (previous && Object.keys(next).every((k) => next[k] === previous[k])) settings[group] = previous
      else {
        settings[group] = Object.freeze(next)
        changed = true
      }
    }
    if (!changed) return
    app.preferences = Object.freeze(settings)
    for (const listener of listeners) listener(app.preferences)
    if (app.scene) app.draw()
  }

  app.preferenceDefaults = confirmed.settingsDefaults
  apply()
  app.onPreferencesChanged = (listener) => {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }
  app.updatePreferences = (patch) => {
    const changes = structuredClone(patch)
    const stamp = guard(app.scene ?? confirmed)
    pending.push(changes)
    apply()
    const write = async () => {
      try {
        confirmed = await call('settings', { ...stamp, changes })
        return confirmed.settings
      } finally {
        pending.shift()
        apply()
      }
    }
    tail = tail.then(write, write)
    return tail
  }
  app.syncPreferences = async (state) => {
    if (
      pending.length ||
      (confirmed.session === state.session && confirmed.settingsRevision >= state.settingsRevision)
    )
      return
    const current = confirmed
    const next = await call('settings')
    if (confirmed !== current || pending.length) return
    confirmed = next
    apply()
  }
}
