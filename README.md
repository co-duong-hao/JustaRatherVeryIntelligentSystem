# J.A.R.V.I.S. for Windows

An English-speaking personal assistant that runs locally. The dashboard, Windows controls and voice integration are implemented in this project. Conversation uses `OllamaEngine.stream` and message types from [OpenJarvis](https://github.com/open-jarvis/OpenJarvis/tree/dfb05ada8108f03825737678cd9640b4a8fdbe85), connecting to Qwen3 4B Instruct through Ollama.

## Get started

1. When the **J** system tray icon is waiting for the wake phrase, say **“Hey Jarvis, tell me about Mars.”** If Jarvis is not running, double-click **JARVIS.cmd** to start it. The background microphone stays active when the [dashboard](http://127.0.0.1:8765/) is closed.
2. Continue in English, for example **“How big is it?”** You can speak while Jarvis is answering. Say the wake phrase once at the beginning of a conversation, then speak without pressing a button or waiting for a tone. Pause for about a second at the end of each request.
3. By default, Jarvis returns to standby after 60 seconds of silence. Say **“Keep listening”** to remove the timeout for the current conversation. To change the saved setting, open **Settings → Return to standby after** and choose 30 seconds, 1 minute, 2 minutes, 5 minutes or **Never**.
4. Say **“Go to sleep”**, **“End conversation”** or **“Goodbye”** to finish. You can also select **End chat** on the dashboard or **End conversation** in the system tray. The next wake phrase starts a new conversation. Locking the screen, changing the microphone, or playing or recording audio through the dashboard also ends the background session.

## Interrupting Jarvis

For ordinary questions, simply ask the next question. Jarvis stops speaking and keeps the conversation context. If you say a **computer control command** while Jarvis is speaking, repeat it after the assistant stops. For example, if you say “Open Chrome” during a reply, say “Open Chrome” again once the speaker is quiet. This reduces the chance of a speaker echo triggering a command.

You can also select **Stop** or press **Esc** while the dashboard is focused, or choose **Stop speaking** from the J system tray icon. Stopping speech does not undo Windows actions already performed.

Jarvis does not authenticate the speaker. Other people's voices or sound from speakers may interrupt it or trigger commands. Use headphones if you hear echo. Turn off the background microphone when you need privacy or leave the computer.

## Send one message in the browser

Select the glowing core, the microphone button or **Alt + M** to speak one message. Allow the page to use the microphone when prompted. Pause for a second or select the microphone again to send. **Esc** cancels recording or stops playback. To type a message, press **Enter** to send and **Shift + Enter** for a new line. The history icon at the top lets you reopen or delete conversations.

Each background voice request can last up to approximately 22 seconds. Jarvis reads up to 520 characters in a background session and 900 characters in the browser. Select **Settings → Preview voice** to hear the voice.

## Background operation and Windows startup

This installation has been configured to start when the current Windows account signs in. Closing the browser tab leaves the background microphone active. Select the **^** arrow in the system tray to find the **J** icon. Double-click it to open the dashboard or right-click it for these options.

- **Listen for Hey Jarvis** turns the background microphone on or off. You can also use the dashboard switch or say “Hey Jarvis” followed by “Turn off the microphone”. The choice persists across restarts. When the microphone is off, use the mouse to turn it back on.
- **Start at sign-in** manages the Windows Startup shortcut for the current account. If you move the project folder, turn this option off first and enable it again after installing at the new path. Check it with `.venv\Scripts\python.exe startup.py` and add `--enable` or `--disable` to change it.
- **Quit J.A.R.V.I.S.** or **Stop.cmd** stops the server and microphone while leaving Ollama and the startup preference unchanged. Reminders that became due while the computer was asleep, shut down or the assistant was closed appear when the program runs again.

The assistant uses the default Windows microphone while the screen is unlocked. Check the device name in the dashboard Settings. If it cannot hear you, check the input device and desktop app microphone permissions in Windows, then re-enable the background microphone.

## Control Windows with your voice

Give one command per turn. If you speak a computer control command while Jarvis is talking, wait for it to stop and repeat the command.

| Task | Commands |
| --- | --- |
| Applications | Open Chrome · Open Edge · Open Notepad · Open settings · Open Downloads · Open Jarvis |
| Windows | Switch windows · Minimise window · Maximise window · Snap left · Snap right · Show desktop |
| Browser | Open a new tab · Next tab · Previous tab · Go back · Refresh · Reopen closed tab |
| Sound and display | Set volume to forty percent · Increase volume · Mute · Unmute · Lower brightness · Take a screenshot |
| Music playback | Pause music · Play music · Next track · Previous track |
| Pointer | Show grid · Select cell 25 · Move mouse right 20 · Move mouse to screen 2 · Hide grid |
| Interaction | Click · Right click · Double click · Scroll down · Scroll up |
| Editing | Type hello · Select all · Copy · Paste · Save file · Undo |
| System | Lock computer · Shut down computer · Restart computer |

The grid has 60 cells per screen and hides automatically after 45 seconds. Selecting a cell only moves the pointer. Check its position and then say “Click”. Keyboard shortcuts depend on the active application. Clicking may immediately activate the item under the pointer. Typing, pasting, cutting, deleting, pressing Enter, closing a window or tab, locking, shutting down and restarting require confirmation on the computer. The confirmation dialog defaults to No.

You can also open an application whose name exactly matches a Start menu shortcut pointing to an executable. Applications running as administrator, security screens and programs with their own keyboard shortcuts may not accept commands. Arbitrary code is not executed.

## Try these requests

| Type or say | Result |
| --- | --- |
| Help me learn Python in a week | Chat with the local AI |
| Take a note, buy coffee | Save information between sessions |
| Read my notes | Read saved notes |
| Remind me to stretch in twenty minutes | Set a timer and show a Windows dialog |
| Remind me to call home at 8 AM tomorrow | Schedule a reminder using the Windows clock |
| Show my reminders | List reminders |
| System status | Read CPU, RAM, free disk space and uptime |
| Open Notepad | Open an installed application |
| Weather in London | Look up the location and daily forecast from [Open-Meteo](https://open-meteo.com/) |
| Search for OpenJarvis Stanford | Return web excerpts and links |

Use the **+** button in Reminders to select a date and time. A command containing only a time refers to the next occurrence of that time. The check mark removes a reminder from the list. Notes can be deleted with the trash icon.

The quick-open list includes Calculator, Notepad, Explorer, VS Code when installed, YouTube, Google, Gmail, GitHub, Spotify and Facebook. Only commands recognized from direct input perform actions. AI-generated responses are not converted into operating system commands. Check the reminders panel after setting a reminder by voice.

## Data and connectivity

- The server listens only on `127.0.0.1:8765`. Ollama uses `127.0.0.1:11434`. No API key is needed. Do not forward these ports to the network.
- Once models are downloaded, conversation, speech, notes, reminders and system monitoring run locally. Web search sends queries to a search service. Weather lookup sends the location name and city coordinates to Open-Meteo. Opening a website uses the browser's network connection.
- History, notes and reminders are stored unencrypted in `data/jarvis.sqlite`. Anyone with access to the Windows account or local programs can read them. Deleting a chat does not delete notes. Deleted notes may still appear in older conversations.
- Audio is processed in RAM. openWakeWord detects the wake phrase on the CPU and Whisper transcribes the request that follows. Windows commands handled directly in `desktop.py` are not saved in conversation history. Requests sent to chat, notes, search and reminders are saved as messages. The AI uses up to eight recent turns in the conversation and a portion of recent notes. Verify important information.
- This integration does not enable a shell agent, email account access, smart home control or automatic transactions.

## Install on Windows

Install [Git](https://git-scm.com/), [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com/). Keep the `upstream` directory or clone the project with its submodule. Run **Setup.cmd** to create a Python 3.12 environment, install the pinned dependencies in `requirements.txt`, and download the voice and models. Large downloads can resume after interruption. Run Setup again when the connection is stable. A fresh installation needs approximately 4–5 GB of free space.

- [openWakeWord by David Scripka](https://github.com/dscripka/openWakeWord) uses the Hey Jarvis v0.1 model and two feature extraction models from v0.5.1. The pretrained models use [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) and are intended for non-commercial use.
- The conversation model is [Qwen3 4B Instruct](https://ollama.com/library/qwen3:4b-instruct), managed by Ollama. It uses a 4096-token context and up to 900 response tokens.
- Speech recognition uses [faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small) on CPU with INT8. Speech synthesis uses the community [Piper en_GB-jarvis-high](https://huggingface.co/vishalrao8/piper-jarvis-high), a British English J.A.R.V.I.S.-inspired voice. Both model weights are checked against SHA-256 hashes during installation.
- OpenJarvis retains its license in `upstream/LICENSE`. Lucide icons and the Manrope and Space Grotesk fonts use the licenses in `web/`. The dashboard does not require a CDN or Node at runtime.
- If the dashboard does not open, check `data/server.log` and port 8765. If a model is missing, run `ollama list` and `ollama pull qwen3:4b-instruct` or run Setup again. The first question or spoken response may be slow while models load.

## Tests

Run these commands in PowerShell from the project directory. The environment variables enable tests with the actual local models. Omit the first two lines to run tests that do not require the models. Test data stays in a temporary directory. Tests do not send audio externally or enable the microphone.

```powershell
$env:JARVIS_LIVE = '1'
$env:JARVIS_VOICE = '1'
.\.venv\Scripts\python.exe -X utf8 -m unittest -v
```
