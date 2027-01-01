import { call, loadCatalog, readResponse, waitForStudio } from './client.js'
import { snapshot } from './view.js'
import { Art } from './art.js'
import { circuitSnapshot } from './box-graph.js'

import { surveyImage } from './survey.js'
let catalog, art

async function readScene(options) {
  if (options.campaign) {
    const response = await fetch('/api/campaign/' + encodeURIComponent(options.campaign))
    return readResponse(response)
  }
  if ((options.key && options.module) || ((options.key || options.module) && (options.operations || options.mode === 'palette')))
    throw Error('请单独预览蓝图库文件或组合')
  const trace = options.mode === 'trace' ? { ids: options.ids, pin: options.pin } : undefined
  if (options.key) return call('peek', { key: options.key, trace })
  if (options.module) return call('module_get', { name: options.module, scene: true, trace })
  return call('scene', {
    trace,
    operations: options.operations,
    main: options.main,
    revision: options.revision,
    session: options.session,
  })
}

window.renderBlueprint = async (options = {}) => {
  await waitForStudio()
  const scene = await readScene(options)
  if (options.mode === 'thumbnail')
    options.mode = !scene.counts.Item && !scene.counts.Structure ? 'rooms' : 'clean'
  if (options.revision !== undefined && options.revision !== scene.revision)
    throw Error('蓝图版本已变更，请更新状态')
  if (!catalog || catalog.revision !== scene.catalogRevision) {
    catalog = await loadCatalog()
    art = new Art()
  }
  let result
  if (options.mode === 'survey') result = await surveyImage(scene, catalog, options.report, art)
  else if (options.mode === 'circuit') result = await circuitSnapshot(scene, catalog, options, art)
  else result = await snapshot(scene, catalog, options, art)
  return { ...result, result: scene.result, name: scene.meta.name, kind: scene.kind, scope: scene.scope ?? -1 }
}
