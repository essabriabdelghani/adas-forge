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
  const identify = async () => {
    await label('Reviewer name').fill('Disposable reviewer')
    await label('Reviewer access token').fill(process.env.TEST_REVIEW_TOKEN)
  }
  async function play(mode) {
    const video = page.locator('video[aria-label="' + mode + ' video"]')
    await video.evaluate(v => { v.muted = true; return v.play() })
    await page.waitForFunction(() => document.querySelector('video').currentTime > .25)
    await video.evaluate(v => v.pause())
  }
  try {
    await page.goto(url)
    await nav(/Traceability/)
    await label('Open a run').selectOption(rid)
    await page.getByText('Download history JSON').waitFor()
    await nav(/Review/)
    await button('Improve').click()
    const text = label(/REQ-\d+ text/).first()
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
    const change = original + ' (reviewed wording)'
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
    await identify()
    await button(/Approve revision/).click()
    await page.getByText(/approved by Disposable reviewer/).waitFor()
    assert.deepEqual(decisions.slice(1).map(d => d.decision), ['edit', 'reject', 'approve'])
    console.log('Chrome', browser.version(), 'cancel, validation, authorization, duplicate guard, save, reload, reject, approve passed')
    await nav(/Video replay/)
    const file = page.locator('input[type=file]')
    await file.setInputFiles({ name: 'bad.mp4', mimeType: 'video/mp4', buffer: Buffer.from('invalid') })
    await button(/Analyse the video/).click()
    await page.getByText(/container does not match/).waitFor()
    for (const clip of clips) {
      await file.setInputFiles(clip)
      await label(/Camera field of view/).fill('120')
      const uploaded = page.waitForResponse(r => r.url() === url + '/api/video' && r.request().method() === 'POST')
      await button(/Analyse the video/).click()
      const { video_id } = await (await uploaded).json()
      assert(video_id)
      const download = page.getByRole('link', { name: 'Download processed MP4' })
      await download.waitFor({ timeout: 160000 })
      const result = await (await page.request.get(url + '/api/video/' + video_id)).json()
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
      assert.deepEqual(errors, [])
      console.log('Original and processed playback, overlay, download verified', {
        frames: result.frames.length, detections: result.validation.detections, tracks: result.tracks.length,
        requests: result.validation.requests, onsets: result.validation.braking_onsets_s,
        simulatedCases: result.events.filter(e => e.simulation).length, bytes: result.processing.output.bytes,
      })
    }
  } catch (error) {
    console.error('Page errors:', errors, 'Alerts:', await page.getByRole('alert').allTextContents())
    throw error
  } finally {
    await browser.close()
  }
}
main().catch(error => { console.error(error); process.exitCode = 1 })
