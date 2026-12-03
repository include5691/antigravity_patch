# agproxy

A small fix for Google Antigravity in unsupported regions. The patch is the fix;
an HTTP proxy is optional and only needed when your network exits from a blocked
region. No daemon, no DNS rules, no VPN.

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

Then When a proxy is set, `agproxy run` starts the client with `AG_LS_PROXY=<your
proxy>` and `NO_PROXY=localhost,127.0.0.1`. Only the gate hosts go through the
proxy:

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

## Do you need a proxy?

Usually no. The eligibility gate is account-side and the patch removes it. The
region 400 depends on where your traffic leaves, so try without a proxy first:

```bash
agproxy patch
agproxy run -- -p "hello"
```

- An answer means you are done. The proxy would only add a hop.
- `400 ... User location is not supported` means the exit IP is blocked. Then
  give the tool a proxy in a supported region.

```
exit IP in an allowed region   ->  patch only
exit IP in a blocked region    ->  patch + http proxy
```

## Usage

```bash
# patch only
agproxy patch
agproxy run -- -p "hello"

# patch and route the gate hosts through a proxy
agproxy check --proxy http://user:pass@host:8080
agproxy patch --proxy http://user:pass@host:8080
agproxy run -- -p "hello"

# what is in effect
agproxy status
```

`agproxy run` patches automatically if the binary is not patched yet, so
`patch` is optional. Without `--proxy` and without a saved proxy it reuses
`HTTPS_PROXY` when that is an `http://` proxy, and otherwise runs the client
untouched.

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

The proxy, if you set one, is read from `~/.config/agproxy/config.json` (mode
0600) written by `agproxy patch --proxy …`. Without one, the wrapper still
works: `agproxy run` just starts the patched client.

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
