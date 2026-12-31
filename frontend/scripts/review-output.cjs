// Run through check_review_output.py against a disposable database.
const assert = require('node:assert/strict')
const { createHash } = require('node:crypto')
const { readFileSync } = require('node:fs')
const { chromium } = require('playwright-core')
const [url, rid, ...clips] = process.argv.slice(2)
assert.match(url, /^http:\/\/127\.0\.0\.1:\d+$/)

async function main() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 } })
  const errors = [], decisions = []
  const review = url + '/api/runs/' + rid + '/review'
  page.on('pageerror', e => errors.push(e.message))
  page.on('request', req => { if (req.url() === review) decisions.push(req.postDataJSON()) })
  page.setDefaultTimeout(60000)
  const button = name => page.getByRole('button', { name })
  const nav = name => page.getByRole('navigation', { name: 'Workflow' }).getByRole('button', { name }).click()
  const label = name => page.getByLabel(name)
  const player = 'video[aria-label$=" video"]' // the evidence player, not the AEB comparison above it
  const identify = async () => {
    await label('Reviewer name').fill('Disposable reviewer')
    await label('Reviewer access token').fill(process.env.TEST_REVIEW_TOKEN)
  }
  async function play(mode) {
    const video = page.locator('video[aria-label="' + mode + ' video"]')
    await video.evaluate(v => { v.muted = true; return v.play() })
    await page.waitForFunction(s => document.querySelector(s).currentTime > .25, player)
    await video.evaluate(v => v.pause())
  }
  async function checkAebVideo(id, evidence) {
    const api = url + '/api/video/' + id
    const state = async () => (await page.request.get(api + '/aeb')).json()
    const outcome = page.getByText(/Collision avoided in the model/)
    // The checkbox starts this job. A clear jolt is used directly, otherwise the page suggests moments.
    const asked = page.getByText(/No single impact stands out/)
    await outcome.or(asked).waitFor({ timeout: 120000 })
    const suggested = await asked.isVisible()
    if (suggested) {
      const { candidates } = await state()
      await button(candidates[0].toFixed(2) + ' s').click()
      await page.waitForFunction(t => Math.abs(document.querySelector('video').currentTime - t) < .05, candidates[0])
      await button('Build the video with AEB').click()
      await outcome.waitFor({ timeout: 120000 })
    }
    const { status, result } = await state()
    assert.equal(status, 'done')
    assert.equal(result.contact_source, suggested ? 'reviewer' : 'camera_jolt')
    assert(!result.collided && result.remaining_gap_m > 0 && result.last_source_s < result.contact_s)
    await button(/Play both from/).click()
    await page.waitForFunction(from => ['Original for comparison', 'Video with AEB applied'].every(name =>
      document.querySelector('video[aria-label="' + name + '"]').currentTime > from + .25), Math.max(0, result.contact_s - 4))
    if (process.env.SCREENSHOT_DIR) await page.screenshot({ path: process.env.SCREENSHOT_DIR + '/' + id + '.png', fullPage: true })
    await page.locator('video').evaluateAll(all => all.forEach(v => v.pause()))
    const waiting = page.waitForEvent('download')
    await page.getByRole('link', { name: 'Download the AEB video' }).click()
    const bytes = readFileSync(await (await waiting).path())
    assert.equal(createHash('sha256').update(bytes).digest('hex'), result.output.sha256)
    assert(evidence.equals(await (await page.request.get(api + '/evidence')).body())) // the analysis stays frozen
    console.log('AEB video verified', { suggested, contact: result.contact_s, basis: result.closing_basis,
      outcome: result.outcome, left: result.remaining_gap_m, camera: result.camera_request_s })
  }
  try {
    await page.goto(url)
    await nav(/Traceability/)
    await label('Open a run').selectOption(rid)
    await page.getByText('Download history JSON').waitFor()
    await nav(/Review/)
    await button('Improve').click()
    const text = label(/REQ-\d+ text/).first()
    assert(await text.evaluate(e => e === document.activeElement), 'Editing starts in the first requirement')
    await button('ASIL').first().focus()
    await page.getByRole('tooltip').filter({ hasText: 'Automotive Safety Integrity Level' }).first().waitFor()
    const original = await text.inputValue()
    await text.fill('Discard this local change')
    await button('Cancel edits').click()
    await button('Improve').click()
    assert.equal(await text.inputValue(), original)
    await identify()
    const save = button(/Save improvements/)
    assert(await save.isDisabled())
    await text.fill(' ')
    assert(await save.isDisabled())
    const change = original.replace('80 m ', '85 m ')
    assert.notEqual(change, original)
    await text.fill(change)
    await label('Review comment').fill('Retain traceable wording')
    await label('Remember as a rule').check()
    await label('Reviewer access token').fill('wrong')
    await save.click()
    await page.getByText(/valid reviewer access token/).first().waitFor()
    assert.equal(await text.inputValue(), change)
    await identify()
    await save.evaluate(b => { b.click(); b.click() })
    await page.getByText(/Improvements saved as revision/).waitFor()
    assert.equal(decisions.length, 2) // one forbidden and one accepted
    assert.equal(decisions[1].decision, 'edit')
    assert.equal(decisions[1].requirements[0].text, change)
    await page.reload()
    await page.getByText(change, { exact: true }).first().waitFor()
    await identify()
    await label('Review comment').fill('Regenerate this draft for the test')
    await button(/Reject and send/).click()
    await page.getByText(/Improvements saved as revision/).waitFor({ state: 'detached' })
    await button('Improve manually').waitFor()
    console.log('Chrome', browser.version(), 'cancel, validation, authorization, duplicate guard, save, reload and reject passed')
    if (!clips.length) {
      const base = url + '/api/runs/' + rid
      assert.equal((await page.request.get(base + '/export/trace')).status(), 409)
      await identify()
      await button(/Approve revision/).click()
      await page.getByText(/approved by Disposable reviewer/).waitFor()
      const snapshot = await (await page.request.get(base)).json()
      assert.equal(snapshot.status, 'completed')
      assert.equal(snapshot.verification.links.length, 12)
      for (const kind of ['trace', 'sysml']) {
        const response = await page.request.get(base + '/export/' + kind)
        assert(response.ok())
        const data = await response.text()
        assert.equal((data.match(/individual evidence - model test verified/g) || []).length, 3)
        assert.equal((data.match(/individual evidence - untested/g) || []).length, 3)
      }
      await nav(/Exports/)
      await page.getByRole('radio', { name: /Mermaid requirement diagram/ }).click()
      await page.locator('svg[id^="mmd-"]').first().waitFor()
      assert.deepEqual(errors, [])
      console.log('Review, verification, gated exports and Mermaid preview passed without media.')
      return
    }
    await nav(/Video replay/)
    const file = page.locator('input[type=file]')
    await file.setInputFiles({ name: 'bad.mp4', mimeType: 'video/mp4', buffer: Buffer.from('invalid') })
    await button(/Analyse the video/).click()
    await page.getByText(/container does not match/).waitFor()
    let previous, eligible
    for (const clip of clips) {
      if (previous) {
        await button(/Analyse the video/).waitFor()
        await file.setInputFiles({ name: 'empty.mp4', mimeType: 'video/mp4', buffer: Buffer.alloc(0) })
        await button(/Analyse the video/).click()
        await page.getByText(/Empty video/).waitFor()
        assert.equal(await label('Saved analyses').inputValue(), previous)
        assert(await page.getByRole('link', { name: 'Download processed MP4' }).isVisible())
      }
      // First clip: drop status reads until the page stops polling, then resume with the button.
      // Next clip: drop one read, and the page recovers on its own. Other responses come from the real application.
      const manual = clip === clips[0], statusUrl = /\/api\/video\/[a-f0-9]{32}$/
      let dropped = 0
      await page.route(statusUrl, route => { dropped++; return route.abort() }, manual ? {} : { times: 1 })
      await file.setInputFiles(clip)
      await label(/Camera field of view/).fill('120')
      await label(/This video shows a collision/).check()
      const uploaded = page.waitForResponse(r => r.url() === url + '/api/video' && r.request().method() === 'POST')
      await button(/Analyse the video/).click()
      const { video_id } = await (await uploaded).json()
      assert(video_id)
      previous = video_id
      await page.waitForFunction(id => sessionStorage.getItem('adas.video') === id, video_id)
      if (manual) {
        await page.getByText(/Polling paused/).waitFor()
        await page.unroute(statusUrl)
        await button('Retry status').click()
      }
      const download = page.getByRole('link', { name: 'Download processed MP4' })
      await page.locator('a[href*="' + video_id + '/processed"]').waitFor({ timeout: 160000 })
      assert.equal(await button('Retry status').count(), 0)
      assert.equal(dropped, manual ? 4 : 1)
      const result = await (await page.request.get(url + '/api/video/' + video_id)).json()
      const evidenceDownload = page.waitForEvent('download')
      await page.getByRole('link', { name: 'Download evidence' }).click()
      const raw = readFileSync(await (await evidenceDownload).path())
      assert.deepEqual(JSON.parse(raw), result)
      const history = await (await page.request.get(url + '/api/runs/' + rid + '/history')).json()
      const entry = history.video_manifest.entries.find(e => e.video_id === video_id)
      assert.equal(createHash('sha256').update(raw).digest('hex'), entry.artifacts.analysis.sha256)
      assert.equal(result.status, 'done')
      assert.equal(result.model_info.name, 'yolox_tiny')
      assert(result.validation.detections > 0 && result.tracks.length > 0)
      assert.equal(result.processing.output.frames, result.frames.length)
      assert.deepEqual(result.validation.braking_onsets_s, result.frames.filter((f, i, a) =>
        f.state === 'braking' && a[i - 1]?.state !== 'braking').map(f => f.t))
      await play('processed')
      const waiting = page.waitForEvent('download')
      await download.click()
      const saved = await waiting
      assert.equal(createHash('sha256').update(readFileSync(await saved.path())).digest('hex'), result.processing.output.sha256)
      await button('Original video').click()
      await play('original')
      await button('Interactive overlay').click()
      await page.locator('canvas').first().waitFor()
      await page.waitForFunction(() => {
        const c = document.querySelector('video + canvas')
        return c && c.width && c.getContext('2d').getImageData(0, 0, c.width, c.height).data.some(x => x)
      })
      await checkAebVideo(video_id, raw)
      const event = result.events.find(e => e.simulation && e.requirements.length)
      if (event) {
        eligible = { event, result }
        console.log('Eligible observation', JSON.stringify({ id: event.id, kind: event.kind, frame: event.anchor_frame,
          time: event.anchor_s, track: event.track_id, interval: [event.start_s, event.end_s],
          params: result.params, eventCount: result.events.length, input: event.simulation.simulation.scenario,
          outcome: event.simulation.simulation.outcome, predicted: event.simulation.predicted_braking_s,
          replay: event.simulation.replay_braking_s, output: result.processing.output }))
      }
      assert.deepEqual(errors, [])
      console.log('Original and processed playback, overlay, download verified', {
        frames: result.frames.length, detections: result.validation.detections, tracks: result.tracks.length,
        requests: result.validation.requests, onsets: result.validation.braking_onsets_s,
        simulatedCases: result.events.filter(e => e.simulation).length, bytes: result.processing.output.bytes,
      })
    }
    assert(eligible && eligible.result.id === previous)
    const { event, result } = eligible
    const link = event.requirements[0]
    const selection = { video_id: result.id, event_id: event.id, requirement_uid: link.uid, requirement_version: link.version }
    await page.locator('summary').filter({ hasText: event.id }).first().click()
    await button(new RegExp('Seek to frame ' + event.anchor_frame)).click()
    await page.waitForFunction(([s, t]) => Math.abs(document.querySelector(s).currentTime - t) < .02, [player, event.anchor_s])
    await button('Review event ' + event.id).click()
    await label('Associated requirement').selectOption(link.uid)
    await identify()
    assert(await button(/Reject and send/).isDisabled())
    await label('Review comment').fill('Explain the limits of this track before approval.')
    await button('Request changes').click()
    await page.locator('li').filter({ hasText: 'Explain the limits of this track before approval.' }).first().waitFor()
    await button('Add note to editable draft').click()
    const rationale = label(link.req_id + ' rationale')
    assert(await button('Detach evidence').isDisabled())
    assert(await label('Associated requirement').isDisabled())
    assert(await label('Risk event').isDisabled())
    assert(await button('Remove ' + link.req_id).isDisabled())
    const note = await rationale.inputValue()
    assert(note.includes(result.id) && note.includes(event.evidence))
    const revised = note + ' Confirm the estimate against independent telemetry.'
    await rationale.fill(revised)
    await identify()
    await nav(/Traceability/)
    await nav(/Review/)
    assert.equal(await rationale.inputValue(), revised)
    await page.reload()
    assert.equal(await rationale.inputValue(), revised)
    // The fieldset disables its descendants without setting each button's disabled property.
    await label('Associated requirement').waitFor()
    assert(await button('Detach evidence').isDisabled())
    assert(await label('Associated requirement').isDisabled())
    assert(await label('Risk event').isDisabled())
    assert(await button('Remove ' + link.req_id).isDisabled())
    assert.equal(await label('Reviewer access token').inputValue(), '')
    assert.equal(await label('Associated requirement').inputValue(), link.uid)
    assert.equal(await label('Risk event').inputValue(), event.id)
    await identify()
    await label('Review comment').fill('Documented the track and its uncertainty.')
    await save.click()
    await page.getByText(/Improvements saved as revision/).waitFor()
    await page.getByText(/This edit cites event/).waitFor()
    await identify()
    await button(/Approve revision/).click()
    await page.getByText(/approved by Disposable reviewer/).waitFor()
    assert.deepEqual(decisions.slice(1).map(d => d.decision), ['edit', 'reject', 'request_changes', 'edit', 'approve'])
    assert.deepEqual(decisions[3].video, selection)
    assert.deepEqual(decisions[4].video, selection)
    assert.equal(decisions[5].video, undefined)
    await page.reload()
    await page.getByText(/approved by Disposable reviewer/).waitFor()
    await nav(/Traceability/)
    const exported = page.waitForEvent('download')
    await button('Download history JSON').click()
    const history = JSON.parse(readFileSync(await (await exported).path(), 'utf8'))
    const input = history.revisions.at(-2), final = history.revisions.at(-1)
    const edit = input.reviews.at(-1)
    assert.equal(final.reviews[0].outcome, 'approved')
    assert.equal(final.provenance.review_id, edit.id)
    assert.deepEqual(edit.video_evidence.event, event)
    assert.equal(final.requirements.find(r => r.uid === link.uid).rationale, revised)
    assert(final.evidence.some(e => e.stage === 'validation'))
    assert(final.evidence.some(e => e.stage === 'verification'))
    const artifacts = history.video_manifest.entries.find(e => e.video_id === result.id).artifacts
    assert.deepEqual(artifacts, edit.video_evidence.artifacts)
    for (const item of Object.values(artifacts)) {
      const res = await page.request.get(url + item.url)
      assert(res.ok())
      assert.equal(createHash('sha256').update(await res.body()).digest('hex'), item.sha256)
    }
    await page.locator('summary').filter({ hasText: 'Revision ' + input.revision + ' ·' }).click()
    await page.getByText('Recorded event ' + event.id, { exact: false }).first().waitFor()
    await button('Open replay').first().click()
    await page.locator('a[href*="' + result.id + '/processed"]').waitFor()
    await play('processed')
    assert.deepEqual(errors, [])
    console.log('Evidence selection, change request, draft, approval, portable hashes and historical playback passed',
      { run: rid, revision: input.revision, approved: final.revision, event: event.id, requirement: link.req_id })
  } catch (error) {
    console.error('Page errors:', errors, 'Alerts:', await page.getByRole('alert').allTextContents())
    throw error
  } finally {
    await browser.close()
  }
}
main().catch(error => { console.error(error); process.exitCode = 1 })
