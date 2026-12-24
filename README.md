# Meeting Copilot for Windows

Meeting Copilot captures a selected Windows playback device, transcribes the conversation locally, and displays suggested replies. This workspace uses English for the interface and meeting reports. Speech recognition prefers English and Simplified Chinese by default and can identify other languages. Automatic replies follow the detected speech language unless you choose a fixed reply language.

## Start a meeting

Open [Meeting Copilot](http://127.0.0.1:18765/) or start the app from PowerShell 7.

~~~powershell
./start.ps1
~~~

Open **Settings → Meeting audio** to choose an available playback device. The selected device applies until the app restarts. To use the same device on startup, set its name or a unique substring in the `LOOPBACK_DEVICE` entry in `upstream/.env`. **Refresh** updates the device list when you reconnect a headset. Copilot starts with the microphone off. Turn it on to include your voice, then select **Start meeting**.

The transcript shows the participant and your microphone as separate sources. **Auto reply** suggests a response during a pause. **Translate** adds translated lines in the transcript. Use **Draft a reply**, **Review the proposal**, **Summarize**, or the question box to ask explicitly. Reply cards support copying and pinning. A pinned reply keeps the next automatic suggestion in the pending queue until you show it or unpin.

**Meeting context** contains the facts, running summary, knowledge base, and saved meetings. Add Markdown or JSON notes to `upstream/knowledge_base` to ground replies in your material. Use **Settings** for model selection, always-on-top, opacity, the registered keyboard shortcuts, and advanced configuration. On Windows, Copilot tries the same shortcut with Shift when the original combination is already in use.

## Languages

Open **Settings → Languages** and check the languages you expect to hear. English and Chinese (Simplified) are selected by default. Leave **Detect other languages too** enabled to accept clear speech in languages outside the preferred list. Turn it off to restrict recognition to the checked languages.

Choose the **Primary translation language** and a **Reply language**, then select **Save languages**. Automatic replies follow the detected speech language by default. Manual questions normally get a reply in the language you type. When translation is on, speech in the primary language is translated into the next preferred language if one is selected. Other speech is translated into the primary language. Chinese subtitles, translations, and replies use Simplified Chinese characters.

The settings apply to subsequent audio and replies and persist across restarts. The app uses the defaults in the advanced configuration until you save your first change.

## Model connections and local API

By default, faster-whisper runs on the NVIDIA GPU and Gemma 3 4B generates replies through the installed Ollama service. For a remote model, open **Settings → Connect a model API**, enter the OpenAI-compatible base URL, model ID, and provider key, then select **Use this API**. The base URL usually ends in `/v1`. On Windows, **Remember this connection on this PC** saves the connection and encrypts its key for the current Windows account. Use **Provider and model** to switch back to Ollama. The existing Gemini, Claude, OpenAI, and Grok profiles can also be enabled in advanced configuration.

To control Copilot from another program, see [the local API reference](http://127.0.0.1:18765/api/docs) or `API.md`. The service listens on the local loopback address. Speech recognition and capture run locally. Selecting a remote model sends the relevant transcript and context to that provider.

## Run the audio test

Start the app and wait for **Transcription ready**. Select the same output in the app and in the command below. The benchmark sends each recording directly to that device, independently records its loopback, and measures when text and replies appear in Edge. Use `--language zh` for the original Mandarin fixtures.

~~~powershell
$env:PYTHONUTF8 = '1'
./.venv/Scripts/python.exe -u measure.py --language en --device 'CABLE Input (VB-Audio Virtual Cable)'
~~~

The generated audio, measurements, screenshots, and source are in this workspace. The app reuses the installed Ollama service and NVIDIA libraries from the existing PyTorch environment on this PC. See `测量结果.txt` for the original measurements and the English refactor verification.

The upstream base is Masri Systems Meeting Copilot at commit `a4d21eb24fd3cee1e847e611fe39b02919938781`. The upstream source-available license remains in `upstream/LICENSE`.

