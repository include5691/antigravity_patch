# agproxy

Removes the Google Antigravity eligibility gate with one byte-level edit. It
takes no input and does not touch your network: no proxy, no DNS, no service, no
root.

Python 3.11+, standard library only.

## What it fixes

Antigravity blocks an unsupported account in two independent places.

1. **The eligibility gate.** On startup `agy` calls
   `daily-cloudcode-pa.googleapis.com/v1internal:loadCodeAssist`. The answer
   carries an `ineligible` field and the client refuses to send any message:
   `Eligibility check failed: ... not currently available in your location`.
   This is account-side, so a proxy alone does not change it. `agproxy` fixes
   this.
2. **The region 400.** Model calls answer
   `400 FAILED_PRECONDITION: User location is not supported for the API use`
   when the traffic exits from a blocked region. This is network-side; `agproxy`
   does not touch it. If you hit it, route your traffic through an allowed
   region by your own means.

## What it changes

The client gates on a protobuf field. Renaming that field to a word the client
does not know makes it treat the account as eligible.

| Bytes | Becomes | Why |
|---|---|---|
| `ineligible` (every occurrence) | `inexigible` | the client no longer finds the field it gates on |

Same length, so offsets, relocations and the file size stay intact. 30 bytes are
rewritten in a current `agy` build and nothing else, so `revert` restores the
file byte for byte.

An older tool (AI Unlocker) also renames `https_proxy` to `AG_LS_PROXY` so it can
point the client at its own proxy. `agproxy` does not: `revert` undoes that
rename too if it finds it.

## Install

```bash
git clone <this repo> antigravity-http-proxy
cd antigravity-http-proxy
python3 -m venv .venv
.venv/bin/pip install -e .
```

## Usage

```bash
# remove the gate
agproxy patch

# run Antigravity
agproxy run -- -p "hello"

# what is in effect
agproxy status

# restore the original binary
agproxy revert
```

`agproxy run` patches automatically if needed and then starts the client with
your environment unchanged, so it behaves exactly like `agy`.

The binary is found in `~/.local/bin`, `/usr/local/bin`, `/usr/bin`,
`/opt/antigravity` and `/usr/share/antigravity`. Pass `--binary` when autodetection
is ambiguous or the client lives elsewhere.

### Fish

Replace the body of your `agy` wrapper with one line:

```fish
function agy --description 'Run Antigravity with the eligibility gate removed'
    ~/Documents/antigravity-http-proxy/.venv/bin/agproxy run -- $argv
end
```

## Verify

```bash
agproxy status
```

```
binary:  /home/you/.local/bin/agy
size:    286528488
patch:   applied
markers: ineligible=0 inexigible=30 AG_LS_PROXY=0 https_proxy=1
```

## Revert

```bash
agproxy revert
```

The client binary returns to its exact original bytes.

## Limits

- The CLI (`agy`) and the `language_server` binaries are patched. The desktop
  app's JavaScript bundle is not, so the IDE keeps its own eligibility screen.
- A client update replaces the binary and drops the patch. Run `agproxy patch`
  (or `agproxy run`) again.
- The eligibility marker is a build detail. A build that no longer contains
  `ineligible` is reported as unsupported instead of being modified blindly.
- A blocked exit still yields `400 User location is not supported`: this tool
  fixes the account gate, not the network.

## Disclaimer

Unofficial, not affiliated with Google. It modifies a third-party client and
bypasses a regional restriction, which may violate the Antigravity terms of
service and can get the account suspended. Use it on an account you can afford
to lose. You are responsible for your own use.

MIT licensed.
