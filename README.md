# agproxy

A small fix for Google Antigravity in unsupported regions. It takes one input: an
HTTP proxy. No daemon, no DNS rules, no VPN.

Python 3.11+, standard library only.

## What it fixes

Antigravity blocks a Russian account in two independent places.

1. **The eligibility gate.** On startup `agy` calls
   `daily-cloudcode-pa.googleapis.com/v1internal:loadCodeAssist`. The answer
   carries an `ineligible` field and the client refuses to send any message:
   `Eligibility check failed: ... not currently available in your location`.
   This is account-side: a proxy to Amsterdam alone does not change it.
2. **The region 400.** Model calls answer
   `400 FAILED_PRECONDITION: User location is not supported for the API use`
   when the exit IP is in a blocked region.

`agproxy` fixes both with two byte edits in the client binary plus one
environment variable.

## What it changes

Both edits are same-length replacements, so offsets, relocations and the file
size stay intact. `revert` restores the file byte for byte.

| Bytes | Becomes | Why |
|---|---|---|
| `ineligible` (every occurrence) | `inexigible` | the client no longer finds the field it gates on, so the account is treated as eligible |
| `https_proxy` (one occurrence) | `AG_LS_PROXY` | the client reads its proxy from a private variable instead of the system one, so only Antigravity traffic is redirected |

Then `agproxy run` starts the client with `AG_LS_PROXY=<your proxy>` and
`NO_PROXY=localhost,127.0.0.1`. Only the gate hosts go through the proxy:

- `cloudcode-pa.googleapis.com`
- `daily-cloudcode-pa.googleapis.com`
- `aicode.googleapis.com`

Nothing else on the machine is touched: no system proxy, no certificates, no
DNS, no services.

## Install

```bash
git clone <this repo> antigravity-http-proxy
cd antigravity-http-proxy
python3 -m venv .venv
.venv/bin/pip install -e .
```

The `agproxy` command then lives in `.venv/bin/`.

## Usage

```bash
# check that the proxy accepts a tunnel to Google
agproxy check --proxy http://user:pass@host:8080

# patch the binary and remember the proxy
agproxy patch --proxy http://user:pass@host:8080

# run Antigravity through it
agproxy run -- -p "hello"

# state
agproxy status
```

`agproxy run` patches automatically if the binary is not patched yet, so
`patch` is optional.

Only `http://` proxies are accepted. `socks5://`, `https://` and bare
`host:port` without a port are rejected with an error. Credentials may be
embedded as `http://user:pass@host:port`.

### Fish

Replace the body of your `agy` wrapper with one line:

```fish
function agy --description 'Run Antigravity through the HTTP proxy'
    ~/Documents/antigravity-http-proxy/.venv/bin/agproxy run -- $argv
end
```

The proxy is read from `~/.config/agproxy/config.json` (mode 0600) written by
`agproxy patch --proxy …`.

## Verify

```bash
agproxy status
```

```
binary:     /home/you/.local/bin/agy
size:       286528488
patch:      applied
markers:    ineligible=0 inexigible=30 https_proxy=0 AG_LS_PROXY=1
proxy:      http://user:***@host:8080
reachable:  yes (HTTP 200)
```

## Revert

```bash
agproxy revert
```

The client binary returns to its exact original bytes. Nothing else was
modified, so nothing else needs undoing.

## Limits

- The CLI (`agy`) and the `language_server` binaries are patched. The desktop
  app's JavaScript bundle is **not**: the IDE keeps its own eligibility screen.
- A client update replaces the binary and drops the patch. Run `agproxy patch`
  (or `agproxy run`) again.
- Login and token refresh do not go through the proxy. Sign in before patching,
  and avoid `/logout` while the fix is active.
- The eligibility marker is a build detail. A build that no longer contains
  `ineligible` is reported as unsupported instead of being modified blindly.

## Disclaimer

Unofficial, not affiliated with Google. It modifies a third-party client and
bypasses a regional restriction, which may violate the Antigravity terms of
service and can get the account suspended. Use it on an account you can afford
to lose. You are responsible for your own use.

MIT licensed.
