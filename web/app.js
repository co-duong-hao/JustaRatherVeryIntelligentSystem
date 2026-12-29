import { activity } from './orb.js'
const $ = (s) => document.querySelector(s)
const icon = (n) => '<svg aria-hidden="true"><use href="icons.svg#' + n + '"/></svg>'
for (const el of document.querySelectorAll('[data-icon]')) {
  el.innerHTML = icon(el.dataset.icon)
  if (el.title) el.setAttribute('aria-label', el.title)
}
const box = $('textarea'),
  dialog = $('dialog'),
  interrupt = $('#interrupt'),
  content = $('#content'),
  log = $('#messages')
const el = (tag, cls = '', value = '') => {
  const e = document.createElement(tag)
  e.className = cls
  e.textContent = value
  return e
}
const btn = (name, title, fn) => {
  const b = el('button')
  b.innerHTML = icon(name)
  b.title = title
  b.setAttribute('aria-label', title)
  b.onclick = fn
  return b
}
let toastTimer
function toast(msg) {
  clearTimeout(toastTimer)
  $('#toast').hidden = false
  $('#toast').textContent = msg
  toastTimer = setTimeout(() => ($('#toast').hidden = true), 4000)
}
async function request(path, body, method) {
  const raw = body instanceof Blob
  const res = await fetch('/api/' + path, {
    method: method || (body ? 'POST' : 'GET'),
    headers: { 'X-Jarvis': '1', 'Content-Type': raw ? body.type : 'application/json' },
    body: raw ? body : JSON.stringify(body),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Request failed.')
  }
  return res
}
const api = async (...args) => (await request(...args)).json()
const dateAt = (seconds) =>
  new Date(seconds * 1000).toLocaleString('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  })
let session = crypto.randomUUID(),
  busy = false,
  state = {},
  autoRead = localStorage.read === 'yes',
  native = {}
let recorder,
  stream,
  micContext,
  captureTimer,
  processing = false
let audio,
  playId = 0,
  mode = 'idle',
  opening = false
function showVoiceSettings() {
  if (!$('#voiceState')) return
  $('#voiceState').textContent = native.label || 'Checking'
  $('#device').textContent = native.enabled ? native.mic || 'Starting' : 'Off'
  $('#sessionTimeout').hidden = !native.keepListening
}
function display() {
  const listening = recorder?.state === 'recording'
  const desktopMode = {
    listening: 'listen',
    decode: 'decode',
    working: 'wait',
    speaking: 'talk',
    idle: 'wake',
    followup: 'followup',
  }[native.phase]
  mode = busy
    ? 'wait'
    : processing
      ? 'decode'
      : audio
        ? 'talk'
        : listening
          ? 'listen'
          : desktopMode || 'idle'
  activity.mode = mode
  $('#state span').textContent = {
    idle: 'Standing by',
    listen: 'Listening',
    decode: 'Transcribing',
    wait: 'Thinking',
    talk: 'Speaking',
    wake: 'Hands-free ready',
    followup: native.keepListening ? 'Listening continuously' : 'Listening for more',
  }[mode]
  const handsFree = native.enabled && !stream && !audio && !processing && !busy
  const hints = {
    wake: 'Say “Hey Jarvis” once, then talk naturally.',
    followup: 'Ask another question or say “Go to sleep”.',
    talk: 'Just start talking to interrupt me.',
    listen: 'Pause briefly when you finish speaking.',
    decode: 'I’m transcribing your request.',
    wait: 'I’m working on your request.',
  }
  $('#hint').textContent =
    (handsFree && hints[mode]) ||
    (listening ? 'Pause to send your message.' : 'How may I help you today?')
  const micAction = listening ? 'Finish voice message' : 'Record one voice message'
  $('#core').setAttribute('aria-label', micAction)
  $('#mic').title = micAction + ' (Alt + M)'
  $('#mic').setAttribute('aria-label', $('#mic').title)
  $('#mic').classList.toggle('active', !!listening)
  $('#mic').innerHTML = icon(listening ? 'mic-off' : 'mic')
  $('#send').disabled = busy || processing
  $('#endConversation').hidden = !native.conversation
  interrupt.hidden = !native.conversation || native.phase !== 'speaking' || !!audio || !!stream
  showVoiceSettings()
  $('#wake').classList.toggle('active', !!native.enabled)
  $('#wake').setAttribute('aria-pressed', !!native.enabled)
  $('#wake').title =
    (native.label || 'Background assistant') +
    ' • ' +
    (native.enabled ? 'Disable background microphone' : 'Enable background microphone')
  $('#wake span').textContent = native.phase === 'error' ? 'Microphone error' : 'Hey Jarvis'
  $('#sound').innerHTML = icon(audio ? 'square' : autoRead ? 'volume-2' : 'volume-x')
  $('#sound').title = audio
    ? 'Stop reading'
    : autoRead
      ? 'Disable automatic reading'
      : 'Enable automatic reading'
  $('#sound').setAttribute('aria-label', $('#sound').title)
}
function tick() {
  const d = new Date(),
    h = d.getHours()
  $('#time').textContent = d.toLocaleTimeString('en-GB', { hour12: false })
  const date = d.toLocaleDateString('en-GB', {
    weekday: 'long',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  })
  $('#date').textContent = date[0].toUpperCase() + date.slice(1)
  $('h1').innerHTML =
    'Good ' + (h < 12 ? 'morning' : h < 18 ? 'afternoon' : 'evening') + ', <em>sir.</em>'
}
async function health() {
  state = await api('status').catch(() => ({ mode: 'lost' }))
  $('#online').classList.toggle('ready', state.mode === 'ready')
  $('#online span').textContent = {
    ready: 'Online',
    missing: 'Missing model',
    offline: 'Ollama offline',
    lost: 'Disconnected',
  }[state.mode]
}
for (const [name, i] of [
  ['CPU', 'cpu'],
  ['RAM', 'memory-stick'],
  ['GPU', 'gpu'],
]) {
  const meter = el('div', 'meter')
  meter.id = name
  meter.innerHTML =
    '<div class="metric"><i>' +
    icon(i) +
    '</i>' +
    name +
    '<b>—</b></div><div class="bar"><div></div></div>'
  $('.meters').append(meter)
}
async function stats() {
  if (document.hidden) return
  const a = await api('stats').catch(() => ({}))
  for (const name of ['CPU', 'RAM', 'GPU']) {
    const val = a[name.toLowerCase()]
    $('#' + name + ' b').textContent = val == null ? '—' : Math.round(val) + '%'
    $('#' + name + ' .bar div').style.width = (val || 0) + '%'
  }
  $('#disk b').textContent = a.disk == null ? '—' : a.disk + ' GB'
  $('.live').hidden = a.cpu == null
}
function showModal(title, html = '') {
  $('dialog h2').textContent = title
  content.innerHTML = html
  if (!dialog.open) dialog.showModal()
}
$('#close').onclick = () => dialog.close()
dialog.onclick = (e) => {
  if (e.target === dialog) {
    const b = dialog.getBoundingClientRect()
    if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom)
      dialog.close()
  }
}
function showItems(list) {
  for (const due of [true, false]) {
    const parent = $(due ? '#reminders' : '#notes')
    parent.replaceChildren()
    for (const obj of list.filter((x) => !!x.due === due)) {
      const row = el('div', 'item'),
        text = el('div')
      if (due) text.append(el('small', '', (obj.notified ? 'Notified · ' : '') + dateAt(obj.due)))
      text.append(el('span', '', obj.body))
      row.append(
        text,
        btn(due ? 'check' : 'trash-2', due ? 'Complete' : 'Delete note', async () => {
          if (!due && !confirm('Delete this note?')) return
          showItems(await api('items/' + obj.id, undefined, 'DELETE'))
        }),
      )
      parent.append(row)
    }
    if (!parent.childElementCount) {
      const empty = el('div', 'empty'),
        add = el('button', '', due ? '+ Add reminder' : '+ Add note')
      empty.innerHTML =
        '<i>' + icon(due ? 'clock-3' : 'sticky-note') + '</i>' + (due ? 'No reminders' : 'No notes')
      add.onclick = () => editor(due)
      empty.append(add)
      parent.append(empty)
    }
  }
}
function editor(due) {
  showModal(
    due ? 'Add reminder' : 'New note',
    '<form><label>Message<textarea rows="3" maxlength="4000" required placeholder="' +
      (due ? 'Team meeting' : 'Something to remember…') +
      '"></textarea></label>' +
      (due ? '<label>Date and time<input type="datetime-local" required></label>' : '') +
      '<div role="alert"></div><button class="primary">Save</button></form>',
  )
  if (due) {
    const d = new Date(Date.now() + 30 * 60000)
    $('#content input').value = new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
  }
  $('#content textarea').focus()
  $('#content form').onsubmit = async (e) => {
    e.preventDefault()
    try {
      showItems(
        await api('items', {
          body: $('#content textarea').value.trim(),
          due: due ? new Date($('#content input').value).getTime() / 1000 : null,
        }),
      )
      dialog.close()
    } catch (err) {
      $('#content [role=alert]').textContent = err.message
    }
  }
}
$('#addReminder').onclick = () => editor(true)
$('#addNote').onclick = () => editor(false)
function render(target, str) {
  target.replaceChildren()
  for (const part of str.split(/(https?:\/\/[^\s<>"）]+|\*\*[^*]+\*\*)/g)) {
    if (/^https?:\/\//.test(part)) {
      const a = el('a', '', part)
      a.href = part
      a.rel = 'noopener noreferrer'
      a.target = '_blank'
      target.append(a)
    } else if (part.startsWith('**')) target.append(el('strong', '', part.slice(2, -2)))
    else target.append(part)
  }
}
function labelAnswer(msg, kind) {
  if (kind)
    msg.previousElementSibling.append(
      el('small', '', kind === 'chat' ? 'AI · Chat only' : 'Direct command'),
    )
}
function pair(q, a = '') {
  $('article').classList.add('chat')
  const user = el('div', 'bubble user', q),
    reply = el('div', 'bubble'),
    by = el('div', 'byline'),
    msg = el('div')
  by.innerHTML = '<img src="mark.svg" alt="">J.A.R.V.I.S.'
  by.append(
    btn('volume-2', 'Read aloud', () => speak(msg.textContent)),
    btn('copy', 'Copy', async () => {
      await navigator.clipboard.writeText(msg.textContent)
      toast('Copied')
    }),
  )
  render(msg, a || '…')
  reply.append(by, msg)
  log.append(user, reply)
  log.scrollTop = log.scrollHeight
  return msg
}
function reset(id = crypto.randomUUID()) {
  if (busy) return false
  stopSound()
  session = id
  log.replaceChildren()
  $('article').classList.remove('chat')
  box.value = ''
  box.oninput()
  return true
}
$('#new').onclick = () => {
  if (reset()) box.focus()
}
async function history() {
  if (busy) return toast('Please wait for the current response.')
  const list = await api('history')
  showModal('Chat history', list.length ? '' : 'No conversations yet.')
  for (const item of list) {
    const row = el('div', 'entry'),
      open = el('button', 'open', item.title)
    open.prepend(el('small', '', dateAt(item.created)))
    open.onclick = async () => {
      if (!reset(item.session)) return
      for (const t of await api('history/' + session)) labelAnswer(pair(t.question, t.answer), t.kind)
      dialog.close()
      log.scrollTop = log.scrollHeight
    }
    row.append(
      open,
      btn('trash-2', 'Delete chat', async () => {
        if (!confirm('Delete this conversation?')) return
        await api('history/' + item.session, undefined, 'DELETE')
        if (session === item.session) reset()
        history()
      }),
    )
    content.append(row)
  }
}
$('#history').onclick = history
async function ask(text, spoken = false) {
  text = text.trim()
  if (!text || busy) return
  if (recorder?.state === 'recording') endMic()
  stopSound()
  busy = true
  display()
  box.value = ''
  box.oninput()
  const msg = pair(text)
  try {
    const res = await request('chat', { session, text })
    labelAnswer(msg, res.headers.get('X-Response-Kind'))
    let answer = ''
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 100
      answer += value
      msg.textContent = answer
      if (atBottom) log.scrollTop = log.scrollHeight
    }
    render(msg, answer)
    if (autoRead || spoken) speak(answer)
    showItems(await api('items'))
  } catch (err) {
    if (msg.textContent === '…') msg.textContent = err.message
  } finally {
    busy = false
    display()
  }
}
box.oninput = () => {
  box.style.height = 'auto'
  box.style.height = box.scrollHeight + 'px'
}
box.onkeydown = (e) => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    ask(box.value)
  }
}
$('#compose').onsubmit = (e) => {
  e.preventDefault()
  ask(box.value)
}
for (const button of document.querySelectorAll('[data-cmd]')) {
  button.onclick = () => {
    if (busy) return
    const text = button.dataset.cmd
    if (!text.endsWith(' ')) return ask(text)
    box.value = text
    box.focus()
    box.oninput()
    toast(
      text === 'Open '
        ? 'Try “Open YouTube” or “Open Notepad”'
        : text === 'Weather in '
          ? 'Enter a city, such as London'
          : 'Enter a web search',
    )
  }
}

function stopSound() {
  ++playId
  if (audio) {
    audio.pause()
    if (audio.src) URL.revokeObjectURL(audio.src)
    audio = null
  }
  display()
}
async function speak(text) {
  stopSound()
  if (!text || !state.tts) return toast('Piper voice is unavailable.')
  const id = playId
  reserve()
  audio = new Audio()
  display()
  try {
    const wav = await (await request('speak', { body: text.slice(0, 900) })).blob()
    if (id !== playId) return
    audio.src = URL.createObjectURL(wav)
    audio.onended = () => {
      if (id === playId) stopSound()
    }
    audio.onerror = () => {
      if (id === playId) stopSound()
    }
    await audio.play()
  } catch {
    if (id === playId) {
      stopSound()
      toast('Playback failed. Try the speaker icon beside the response.')
    }
  }
}
$('#sound').onclick = () => {
  if (audio) return stopSound()
  autoRead = !autoRead
  localStorage.read = autoRead ? 'yes' : 'no'
  display()
  toast(autoRead ? 'Reading typed replies aloud' : 'Automatic reading off')
}
function release() {
  clearInterval(captureTimer)
  stream?.getTracks().forEach((t) => t.stop())
  stream = null
  micContext?.close()
  micContext = null
  activity.level = 0
}
let captureId = 0
function endMic() {
  captureId++
  opening = false
  if (recorder?.state === 'recording') recorder.stop()
  release()
  display()
}
async function decode(blob, id) {
  processing = true
  display()
  try {
    const { text } = await api('listen', blob)
    if (id !== captureId) return
    if (!text) {
      toast('Please say that again.')
      return
    }
    await ask(text, true)
  } catch (e) {
    toast(e.message)
    endMic()
  } finally {
    processing = false
    display()
  }
}
async function startMic() {
  if (processing || opening || busy) return
  if (!state.stt) {
    await health()
    if (!state.stt) return toast('Whisper unavailable. Check Settings.')
  }
  stopSound()
  opening = true
  const id = ++captureId
  try {
    await reserve()
    const input = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    })
    if (id !== captureId) {
      input.getTracks().forEach((t) => t.stop())
      return
    }
    stream = input
    micContext = new AudioContext()
    const analyser = micContext.createAnalyser()
    analyser.fftSize = 2048
    micContext.createMediaStreamSource(stream).connect(analyser)
    const samples = new Float32Array(analyser.fftSize)
    let start = 0,
      lastVoice = 0,
      voiced = 0
    function record() {
      const chunks = []
      recorder = new MediaRecorder(input)
      recorder.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data)
      }
      recorder.onstop = () => {
        if (id !== captureId) return
        recorder = null
        release()
        if (voiced >= 2 && chunks.length) decode(new Blob(chunks, { type: chunks[0].type }), id)
        else toast('No speech detected.')
        display()
      }
      recorder.start()
      start = lastVoice = performance.now()
      voiced = 0
      display()
    }
    record()
    captureTimer = setInterval(() => {
      if (processing || busy || audio) return
      analyser.getFloatTimeDomainData(samples)
      const rms = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length)
      activity.level = Math.min(1, rms * 10)
      const now = performance.now()
      if (recorder?.state !== 'recording') return
      if (rms > 0.018) {
        voiced++
        lastVoice = now
      }
      if ((voiced >= 2 && now - lastVoice > 1000) || now - start > (voiced >= 2 ? 26000 : 7000))
        recorder.stop()
    }, 65)
    display()
  } catch {
    endMic()
    toast('Check microphone permissions in Windows and your browser.')
  } finally {
    opening = false
  }
}
function toggleMic() {
  if (opening) return endMic()
  if (recorder?.state === 'recording') return recorder.stop()
  startMic()
}
$('#core').onclick = $('#mic').onclick = toggleMic
let lastVoiceState = ''
async function refreshVoice() {
  if (document.hidden) return
  const info = await api('voice').catch(() => ({
    phase: 'error',
    label: 'Background assistant unavailable',
  }))
  const key = [info.phase, info.enabled, info.conversation, info.keepListening, info.mic].join('-')
  native = info
  if (lastVoiceState !== key) {
    lastVoiceState = key
    display()
  }
}
async function reserve() {
  if (native.enabled) await api('voice/web', {}).catch(() => {})
}
setInterval(() => {
  if (audio || stream) reserve()
}, 1800)
$('#endConversation').onclick = async () => {
  try {
    native = await api('voice/end', {})
    display()
  } catch (e) {
    toast(e.message)
  }
}
async function interruptReply() {
  if (interrupt.hidden || interrupt.disabled) return
  interrupt.disabled = true
  try {
    native = await api('voice/interrupt', {})
    display()
  } catch (e) {
    toast(e.message)
  } finally {
    interrupt.disabled = false
  }
}
interrupt.onclick = interruptReply
$('#wake').onclick = async () => {
  try {
    native = await api('voice', { enabled: !native.enabled })
    display()
    toast(native.enabled ? 'Try “Hey Jarvis, what time is it?”' : 'Background microphone off')
  } catch (e) {
    toast(e.message)
  }
}
window.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && !dialog.open && !e.repeat && !e.isComposing && !e.defaultPrevented) {
    if (!interrupt.hidden && !opening && !processing && !stream && !audio) {
      e.preventDefault()
      return interruptReply()
    }
    endMic()
    stopSound()
  }
  if (e.altKey && e.code === 'KeyM' && !e.repeat && !dialog.open) {
    e.preventDefault()
    toggleMic()
  }
})
window.addEventListener('pagehide', endMic)
$('#help').onclick = () =>
  showModal(
    'Using J.A.R.V.I.S.',
    '<p>Say <b>Hey Jarvis, tell me about Mars.</b> Then talk naturally. Even while Jarvis is speaking, you can ask <b>How big is it?</b> without repeating the name, clicking or waiting for a tone.</p>' +
      '<p>If you give a computer command while Jarvis is speaking, repeat it once Jarvis stops. You can also use <b>Stop</b> or <b>Esc</b> to end the reply and keep the conversation open.</p>' +
      '<p>Say <b>Keep listening</b> to remove the silence timeout for this conversation. Say <b>Go to sleep</b> to return to standby or <b>Turn off the microphone</b> to disable background listening.</p>' +
      '<p>Jarvis cannot identify who is speaking. Other voices and speaker echoes can interfere. Try headphones if needed.</p>' +
      '<b>Windows voice commands</b><ul><li>Open Chrome • Switch windows • Open a new tab</li><li>Set volume to forty percent • Increase brightness</li><li>Show grid • Select cell 25 • Click</li><li>Move mouse right 20 • Scroll down</li><li>Type hello • Copy • Paste • Take a screenshot</li></ul>' +
      '<p>Check the pointer before clicking. Windows asks for confirmation before typing, pasting, closing a window, pressing Enter or shutting down.</p>' +
      '<b>Chat and quick commands</b><ul><li>Take a note, buy coffee</li><li>Remind me to stretch in twenty minutes</li><li>Remind me to call home at 3 PM</li><li>Open Notepad • Weather in London • Search for OpenJarvis</li></ul>' +
      '<p>Enter sends a message. Shift + Enter adds a line. The orb, mic and Alt + M start a single voice message. Esc cancels browser audio. Browser audio ends the background conversation.</p>' +
      '<p>Speech runs locally. Weather and web searches send the location or search terms online. Keep the computer awake for reminders.</p>',
  )
$('#settings').onclick = $('#online').onclick = async () => {
  await health()
  await refreshVoice()
  showModal(
    'Settings',
    '<div class="setting">Qwen3 4B · Ollama<b>' +
      $('#online span').textContent +
      '</b></div>' +
      '<div class="setting">English · Whisper<b>' +
      (state.stt ? 'Ready' : 'Missing') +
      '</b></div>' +
      '<div class="setting">Jarvis · British English · Piper<b>' +
      (state.tts ? 'Ready' : 'Missing') +
      '</b></div>' +
      '<div class="setting">Hey Jarvis<b id="voiceState"></b></div><div class="setting">Background microphone<b id="device"></b></div>' +
      '<div class="setting">Start at sign-in<b>' +
      (native.startup ? 'On' : 'Off') +
      '</b></div>' +
      '<label class="setting">Return to standby after<select id="timeout"><option value="30">30 seconds</option><option value="60">1 minute</option><option value="120">2 minutes</option><option value="300">5 minutes</option><option value="0">Never</option></select></label>' +
      '<p id="sessionTimeout" role="status" hidden>Silence timeout off for this conversation.</p>' +
      '<p>Jarvis returns to standby after a minute of silence by default. Choose <b>Never</b> for all conversations, or say <b>Keep listening</b> for this one. Say <b>Go to sleep</b> to finish.</p>' +
      '<label class="setting">Read typed replies aloud<input type="checkbox" id="auto"></label>' +
      '<p>Spoken questions receive spoken replies. Right-click the J in the system tray to manage startup and background listening.</p>' +
      '<p>History and notes stay on this computer. Recent notes provide context for the assistant.</p>' +
      (state.mode !== 'ready' || !state.stt || !state.tts
        ? '<p>Check Ollama and run Setup.cmd to install missing models.</p>'
        : '') +
      '<button class="primary" id="demo">Preview voice</button>',
  )
  showVoiceSettings()
  const timeout = $('#timeout')
  timeout.value = String(native.timeout ?? 60)
  timeout.onchange = async () => {
    timeout.disabled = true
    try {
      native = await api('voice/timeout', { timeout: Number(timeout.value) })
      display()
    } catch (e) {
      timeout.value = String(native.timeout ?? 60)
      toast(e.message)
    } finally {
      timeout.disabled = false
    }
  }
  $('#auto').checked = autoRead
  $('#auto').onchange = (e) => {
    autoRead = e.target.checked
    localStorage.read = autoRead ? 'yes' : 'no'
    display()
  }
  $('#demo').onclick = () => {
    dialog.close()
    speak('Good day, sir. Jarvis at your service. What shall we work on today?')
  }
}
tick()
display()
health()
stats()
api('items').then(showItems)
refreshVoice()
setInterval(refreshVoice, 1200)
setInterval(tick, 1000)
setInterval(health, 15000)
setInterval(stats, 3500)
let lastItems = ''
setInterval(() => {
  if (!document.hidden)
    api('items')
      .then((list) => {
        const next = JSON.stringify(list)
        if (next !== lastItems) {
          showItems(list)
          lastItems = next
        }
      })
      .catch(() => {})
}, 5500)
