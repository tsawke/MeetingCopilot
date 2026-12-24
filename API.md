# Meeting Copilot API

The local Application Programming Interface (API) is served at `http://127.0.0.1:18765/api/v1`. The interactive reference is at [API documentation](http://127.0.0.1:18765/api/docs). The machine-readable schema is at [OpenAPI](http://127.0.0.1:18765/api/openapi.json).

Set `COPILOT_API_TOKEN` in `upstream/.env` and restart to require a bearer token for programmatic requests. Use the same token in the `Authorization` header. This setting applies to the HTTP endpoints below. The bundled UI uses its separate same-origin WebSocket connection.

| Method and route | Purpose |
|---|---|
| `GET /state` | Read the active session and current transcription, model, mode, and context state. |
| `GET /languages` | Read preferred languages, reply format, recognition options, and supported language codes. |
| `PUT /languages` | Save preferences with `{"preferred":["en","zh"],"detect_others":true,"reply":"auto"}`. Put the primary translation language first. |
| `GET /audio` | List available Windows playback devices and the selected output. |
| `PUT /audio` | Select a playback device for subsequent meetings. Send `{"selected":"exact device name"}`, or an empty string for the Windows default. |
| `PATCH /meeting` | Start or stop capture. Send `{"active":true,"microphone":false}` to start with the microphone off. |
| `GET /transcript?after=0` | Fetch recognized segments with speaker, language, timing, and ID. Subsequent requests can pass the last segment ID. |
| `PATCH /mode` | Update automatic replies or live translation with `proactive` and `translate` booleans. |
| `POST /ask` | Ask a question. Send `{"query":"What decision did we make?"}`. Returns the same reply card shown in the UI. |
| `PUT /provider` | Select a configured provider. Use `{"id":"ollama"}` or `{"id":"ollama:gemma3:4b"}` for an installed Ollama model. |
| `PUT /provider/custom` | Set and select an OpenAI-compatible endpoint with `base_url`, `model`, and an optional `api_key`. |
| `GET /events` | Read server-sent events for changes such as transcripts, translations, mode, and replies. Reconnecting replays the current state and recent events. |

Use the following PowerShell commands to start a meeting, ask for a reply, and stop capture.

~~~powershell
$base = 'http://127.0.0.1:18765/api/v1'
$headers = @{}
if ($env:MEETING_COPILOT_TOKEN) {
    $headers.Authorization = "Bearer $env:MEETING_COPILOT_TOKEN"
}
Invoke-RestMethod -Method Patch -Uri "$base/meeting" -Headers $headers -ContentType 'application/json' -Body '{"active":true,"microphone":false}'
Invoke-RestMethod -Method Post -Uri "$base/ask" -Headers $headers -ContentType 'application/json' -Body '{"query":"How should I respond to the latest question?"}'
Invoke-RestMethod -Method Patch -Uri "$base/meeting" -Headers $headers -ContentType 'application/json' -Body '{"active":false}'
~~~

For streaming transcripts, run `curl.exe -N http://127.0.0.1:18765/api/v1/events` and add an Authorization header when the token is enabled. Every event has a `type` field. A `reset` starts a new transcript. A `retract` removes the earlier segment with the same ID when it is identified as microphone echo. Events marked `replay` come from the recent history, so consumers can deduplicate by segment ID.

The optional `remember:true` field saves the custom model connection on Windows and protects the key with Windows Data Protection API (DPAPI). When reconfiguring the same base URL, omit `api_key` to keep the existing one, or send an empty string to clear it. Changing the base URL clears the old key unless you provide a new key with the request. Use `remove_saved:true` with `remember:false` to remove the saved profile. Responses report whether a key exists and omit its value.

A `409` response can indicate a device choice attempted during an active meeting or a capture error. A `422` response describes invalid input or an unavailable provider. A `502` response from `/ask` means the active model and any fallback returned no usable reply.

