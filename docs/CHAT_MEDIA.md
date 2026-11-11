# ChatBox files, images and videos

Use the paperclip beside Zoe's task input to select files, images or videos.
You can select several files, drop them on the ChatBox, or paste an image from
the clipboard. The pending tray shows previews, filenames and upload state.
Remove a file before sending with its × button. Failed uploads and failed chat
requests keep your files and message available for retry; an already completed
upload is reused when retrying chat.

The same ChatBox accepts up to eight files, 64 MiB per file and 128 MiB per
message. Open the owner-session launch link printed by ZoeOS first; the native
shell already uses that private session. The musical-note button retains the
existing ZoeVoiceGen source/reference audio workflow. Use the paperclip for
ordinary attached-file conversation.

## What Zoe receives

- PNG, JPEG, WebP and GIF images are sent to the configured Responses model
  as images, subject to the model-context size limits.
- PDF files are sent as file input. UTF-8 text, code and document text from
  DOCX files are extracted within bounded limits.
- MP4, MOV and WebM videos are uploaded intact. With FFmpeg and ffprobe
  installed on the ZoeOS host, Zoe receives up to four sampled still frames
  and their timestamps. This representation does not analyze audio or motion
  between the sampled frames.
- Other files and inputs exceeding the model-context limits retain metadata
  and report their content-analysis limitation. Uploading a file does not
  certify that its content was analyzed.

Attachments remain available for follow-up questions within the running
conversation. Historical references are resolved by attachment ID through
the host upload store, never from user-supplied local paths. Missing or changed
files are reported unavailable. A server restart begins a new attachment
session; reattach files after restarting.

Once a file is used, conversation state and later chat requests require the
owner session until the server restarts. This protection stays in place even
after the original attachment reference leaves the visible history.

Model conversation still requires a configured provider such as
`OPENAI_API_KEY`. Without a provider, Zoe acknowledges the filenames and says
that content analysis is unavailable. Sending an attachment with chat supplies
its supported representation to that configured model provider.

## Local storage and APIs

General uploads live under `.zoeos_runtime/chat_uploads/`, excluded from Git.
Random attachment IDs, owner-session checks, file/turn limits, safe download
headers and file-integrity checks guard the upload and retrieval paths.
The browser receives metadata and artifact URLs, without server filesystem
paths. Existing chunked ZoeVoiceGen audio staging remains separate.

```text
POST /api/chat/attachments?filename=<encoded-name>  (binary body)
GET  /api/chat/attachments?attachment_id=<id>
POST /api/chat/attachments/remove                 (attachment_id)
POST /api/chat                                   (message, attachment_ids)
```

File retrieval supports byte ranges for media playback. General documents
download as attachments instead of executing as pages. Uploaded files remain
local until a supported representation is submitted to the configured
provider or selected source image is submitted to the configured ComfyUI
backend. Generated video artifacts use their own validated artifact registry.
