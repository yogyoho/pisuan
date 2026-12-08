# @xerrors/yuxi

Pisuan Public v1 command-line client. Requires Node.js 22 or newer.

Install a published package with npm, or follow the [CLI installation guide](../../docs/intro/cli.md#安装) to build and install from this checkout:

```bash
npm install --global @xerrors/yuxi
pisuan remote add production https://example.com
pisuan remote use production
pisuan login
pisuan agent list
pisuan chat --agent default-chatbot
pisuan kb query --kb-id <id> "your question"
```

Configuration is stored at `~/.pisuan/config.json` with restrictive file permissions. The CLI supports authentication, Public Agent/Session APIs, terminal chat, attachments, SSE observation, and knowledge-base retrieval. The `thread` commands operate on Public Sessions. Eval, Langfuse, and administration APIs are not included.

Upload a draft before sending a file attachment. Uploading does not create a Session or write to its Workdir. Read the returned `id` and pass it with a message:

```bash
pisuan file upload ./report.pdf --mime-type application/pdf
pisuan thread send <session-id> "Summarize the report" --file-id <returned-id>
pisuan file show <draft-id>
pisuan file delete <unsubmitted-draft-id>
```

For inline vision input, `thread send --image-url` accepts a complete `data:image/png;base64,...` URL. It preserves the MIME type and does not call private image preprocessing. Draft expiry, submission and recovery follow the [Public API contract](../../docs/advanced/agents-public-api.md#图片与文件附件).

Lists and history are pages: use `--limit`, `--order` and the returned `last_id` as `--after`. Turn lists include work that produced no message.

```bash
pisuan thread list --limit 20
pisuan thread history <session-id> --limit 20 --after <last-id>
pisuan thread turns <session-id>
pisuan thread send <session-id> "Continue" --idempotency-key <saved-key>
pisuan thread receipt <session-id> <saved-key>
pisuan thread input <session-id> <input-id>
pisuan thread turn <session-id> <turn-id>
```

`send` prints its key before submitting. If the response is lost, it first reads the same key's receipt; retry the original command with that key when reception remains unknown. Input identifies the consumed Turn. Interactive chat reconnects with its cursor and reads that Turn's persistent output, including when no text delta was received. A closed stream or another Turn's completion does not finish the current request. User answers and approvals can continue in the Web interface; cooperation waits remain observed by chat.
