# MoviesHub large-file downloads through Telegram

MoviesHub prepares an authorized Telegram channel file in a server-side background job, then streams the prepared file to the signed-in user's browser. The browser receives an attachment from the MoviesHub domain; it is not sent to a Telegram channel URL. The movie detail page remains open while a separate progress tab waits for preparation and the browser's Downloads manager handles the actual transfer.

Only use this feature for media MoviesHub is authorized to distribute. A visitor needs an
active MoviesHub account; joining the Telegram source channel, opening Telegram, and sharing
Telegram credentials are not required. The MoviesHub backend uses its own bot authorization.
The bot must have access to the source channel post and its `file_id`. A post URL alone is not
enough. Staff-paused or inactive MoviesHub accounts remain blocked.

## File-size behavior

- Telegram's hosted Bot API supports `getFile` downloads up to 20 MB.
- Telegram's official Local Bot API server supports downloads without a fixed API size limit.
- Telegram's documented 2,000 MB figure applies to **uploads** to Telegram through the local server, not downloads of files already stored on Telegram.
- MoviesHub does not set a 2 GB application-level download limit. The private service uses bounded streaming and supports HTTP byte ranges so a browser can resume a transfer when the client and browser support it.
- Actual practical capacity is constrained by Telegram's source file, available persistent disk, service memory/CPU/network, Render's request-duration limit, and the user's internet connection. A 50 GB persistent disk is configured as a starting point for large individual downloads; increase it as the cache grows. The disk is not a maximum-file-size setting.
- Telegram's own client-side per-file upload limit still applies to each **source message**: Telegram currently documents 2 GB per file for standard accounts and 4 GB per file with Premium. The Local Bot API's unlimited `getFile` download does not bypass those source-side limits. This project supports one file ID or up to 50 ordered Telegram file IDs for a movie. For a 6–9 GB title, split the original file into binary chunks that each fit Telegram's per-file limit, upload every chunk to the authorized channel, and configure all part IDs in order in the MoviesHub movie editor. The gateway concatenates the binary parts as one byte stream; it does not merge independently encoded videos or extract multi-volume archives.
- The separate **Direct MoviesHub Upload** admin form still has its own 2 GB web-upload validation. That is not used by the Telegram-channel download path described here and does not limit these background downloads. Upload large source files to Telegram in parts, then attach their file IDs in the movie editor.

## Architecture

1. `movieshub` (Django web service) checks the visitor's MoviesHub login and account status.
2. The official Telegram Bot API server runs in `--local` mode in a private Render service.
3. The Bot API server's `getFile` result includes an absolute path on that private service's disk.
4. `telegram-local-api/gateway.py` validates that path remains under the configured data directory, then streams the file in 1 MiB chunks and supports one byte range per request.
5. Django relays the stream to the browser using `StreamingHttpResponse`; it does not read the whole file into RAM or store a second copy on the web service.

The private gateway is protected by a generated bearer secret and is not exposed as a public Render service.

## Render setup

The repository's `render.yaml` adds a private Docker service named `movieshub-telegram-api` with a 50 GB persistent disk mounted at `/var/lib/telegram-bot-api`. It runs both the official Telegram Local Bot API server bound to `0.0.0.0:8081` and the private download gateway on port 10000. The main web service, Telegram queue worker, and weekly digest use the same central Bot API URL configuration.

**Region requirement:** Render private networking only works between services in the same Render region and workspace. Before syncing this Blueprint, open the existing `movieshub` service in Render and check its Region. Add that exact region to the `movieshub-telegram-api` service in `render.yaml` (for example, `region: singapore` only if the web service is actually in Singapore). Do not guess the region; a mismatch prevents MoviesHub from reaching the private service. The private service must be on a paid plan to use its persistent disk.

The private Bot API service is configured on Render Standard compute (1 CPU / 2 GB RAM) for large-file workloads. Render currently lists this plan at $25/month. The configured 50 GB persistent disk is billed separately at $0.25 per GB per month (approximately $12.50/month). The initial private service is therefore approximately $37.50/month before applicable bandwidth and any workspace charges. You can increase disk capacity later; storage is not a per-download size cap. Check current Render pricing before deploying.

The Local Bot API service requires two values from [Telegram API Development Tools](https://my.telegram.org/apps):

```env
TELEGRAM_API_ID=...
TELEGRAM_API_HASH=...
```

Set these on the `movieshub-telegram-api` private service in Render. Also set the same `TELEGRAM_BOT_TOKEN` value that is configured on the `movieshub` web service. Do not put any of these credentials in source control. Render generates `GATEWAY_SHARED_SECRET` and passes it to the web service through a private service environment reference. The bot token is intentionally entered as a secret on both services to avoid a circular Render service dependency. Never paste it into code or a public URL.

The blueprint intentionally starts with `TELEGRAM_LOCAL_API_ENABLED=false`. Do not flip it until the private service has deployed and the bot has been migrated from Telegram's hosted Bot API.

## One-time bot migration (important)

Telegram requires a bot to be logged out from the hosted Bot API before it is used on the local Bot API server. Do this only after the private service is configured, and only once during a planned cutover:

1. Deploy the updated blueprint while `TELEGRAM_LOCAL_API_ENABLED=false`. This leaves the existing web app using the hosted API while the private server is provisioned.
2. Set `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` on `movieshub-telegram-api`, then wait until the private service is live.
3. From the MoviesHub web service Shell, run the guarded one-time command:

   ```bash
   python manage.py logout_hosted_telegram_bot --confirm
   ```

   Continue only when the command prints that Telegram confirmed logout. Do not repeat the command after a successful result.

4. Change `TELEGRAM_LOCAL_API_ENABLED` to `true` in the `movieshub` web service environment (or change the `value` in `render.yaml` to `"true"` and sync the blueprint). The worker and cron service inherit this value from the web service.
5. Redeploy the web service and worker. Check the web logs for `Telegram webhook ok=True` and test the private service's `/readyz` endpoint from the web service's shell or internal network.
6. Test with an authorized small source file, then a large source file supported by Telegram. Confirm the response uses `Content-Disposition: attachment`, `Accept-Ranges: bytes`, and a correct `Content-Length`.

A single Telegram source file can currently be up to 2 GB for standard accounts or 4 GB with Premium. For a 6–9 GB title, binary-split the original file into numbered pieces (for example, 1.8 GB parts for compatibility with standard accounts), upload every piece to the authorized channel, and attach the ordered file IDs to one MoviesHub title. The gateway retrieves each part in the background, concatenates them in the configured order, and serves the resulting logical file with global byte-range support. The combined output has no 2 GB or 4 GB MoviesHub download ceiling. Do not use this concatenation mode for separately encoded movie clips or archive formats that require independent volume files.

### Configure a multi-part title

1. Split the original file into raw binary chunks, preserving every byte and the original order. From Windows, macOS, or Linux, run the included streaming utility:

   ```bash
   python scripts/split_binary_file.py "Movie.mkv"
   ```

   It creates files such as `Movie.mkv.chunk-000.part`, `Movie.mkv.chunk-001.part`, and so on. The default part size is 1,800 MiB, safely below Telegram's standard 2 GB single-file limit. You can change it with `--part-size-mib`; do not exceed the per-file upload limit of the Telegram account used to upload the parts. Do not re-encode or recompress the chunks.
2. Upload all chunk files as separate documents to the same authorized Telegram channel. Use Telegram directly or the bot's supported upload flow, and keep the numbered order. If you use the bot's local API `sendDocument` path, remember its upload limit is 2,000 MB per request; this is separate from the unlimited local `getFile` download limit.
3. The channel-post handler creates a MoviesHub record for each uploaded video/document. In MoviesHub, open the record for the first chunk and select **Edit**. Obtain the Bot API `file_id` for each chunk from its corresponding MoviesHub admin record.
4. In the first chunk's **Ordered Telegram file IDs** field, paste every `file_id`, one per line, beginning with chunk 000 and ending with the last chunk. The first ID is stored as the primary ID for backward compatibility. Up to 50 parts are supported.
5. Set **Final download filename** to the original filename, including the correct extension, such as `Movie.mkv`.
6. Save the movie and test with a small byte range. A successful download will have the original combined byte size.

The parts must be binary segments of the same original file, contiguous and in order. If any piece is missing, reordered, duplicated, or altered, the reconstructed file will be corrupt. The app does not currently verify a supplied whole-file checksum automatically.

After a successful hosted `logOut`, Telegram documents a 10-minute wait before the bot can log back in to the hosted Bot API. Do not revert the app to hosted mode during this migration window. If migration fails, inspect Telegram's API response before retrying.

## Download behavior and operations

- The Download link opens a MoviesHub progress page in a new tab, so the current movie page stays open. Telegram-to-server preparation continues on the private service even if the progress tab is closed. Reopen the movie and click Download again to start the browser transfer later; the Bot API's local cache can reuse the prepared file.
- The progress page shows queued/preparing/ready/failed states. Telegram's `getFile` does not expose a reliable byte percentage for this server-side preparation step, so the page uses an indeterminate progress indicator rather than inventing a percentage.
- Once ready, Django streams upstream chunks and never buffers an entire multi-GB file in memory. Byte-range requests are relayed to the private gateway to support resume where the browser supports it.
- Gunicorn's timeout is set to 5,700 seconds (95 minutes). Render documents a maximum HTTP response duration of 100 minutes; if the browser transfer exceeds a request's time limit, resume with byte ranges. The server-side Telegram preparation job runs independently of the browser's HTTP request.
- The Local Bot API's persistent disk stores its local files and job state. Prepared website-download files are retained for 24 hours by default, then old cached copies are removed when no browser stream is using them. Monitor disk usage in Render and increase the disk size before it fills. The configured 50 GB is storage capacity, not a per-download cap.
- The private gateway prepares up to two files concurrently by default (`MAX_PARALLEL_DOWNLOADS`) and queues up to 30 active jobs (`MAX_ACTIVE_DOWNLOAD_JOBS`). These are concurrency/queue limits, not file-size limits. Increase only after measuring memory, disk, CPU, and bandwidth.

## Troubleshooting

- `local_file_not_found`: the Bot API did not create/cache the file at the returned path, or the configured `--dir` and gateway mount path do not match.
- `telegram_api_unavailable`: check the private service logs, `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, and local API readiness.
- `unauthorized`: check that `GATEWAY_SHARED_SECRET` is referenced correctly by both services.
- `download_queue_full`: the configured number of active jobs has been reached; retry later or review `MAX_ACTIVE_DOWNLOAD_JOBS`.
- `invalid_file_ids`: check the ordered file-ID list for blanks, duplicates, more than 50 parts, whitespace, or IDs longer than 4096 characters.
- A completed file opens but cannot play: confirm that the selected parts are byte-for-byte binary chunks of the same original and are listed in their exact order; set the original extension in **Final download filename**.
- `expired`: the temporary prepared copy passed its 24-hour retention window; click Download again to queue a fresh Telegram retrieval.
- `file unavailable`: verify the bot's channel permissions and that the stored `telegram_file_id` belongs to that bot.
