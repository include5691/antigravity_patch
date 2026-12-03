# antigravity_patch

Removes the Antigravity eligibility gate with a one-field binary edit.
Command: `agproxy`. No proxy, no DNS, no service, no root.

Python 3.11+, standard library only.

## How it works

On startup the client calls
`daily-cloudcode-pa.googleapis.com/v1internal:loadCodeAssist`. The answer
contains a protobuf field `ineligible`, and the client refuses to send anything:

```
Eligibility check failed: Your current account is not eligible for Antigravity,
because it is not currently available in your location.
```

The patch renames that field inside the client binary:

| Before | After |
|---|---|
| `ineligible` | `inexigible` |

The client no longer has a field with that name, so it takes the account as
eligible and lets requests through.

The replacement has the same length, so offsets, relocations and file size do
not change. A current `agy` 1.5.23 build has 30 occurrences; all of them are
renamed, which is 30 bytes in total. `revert` restores the file byte for byte.

The tool does not touch the network. It does not fix the second, unrelated
error:

```
400 FAILED_PRECONDITION: User location is not supported for the API use.
```

That one depends on the IP your traffic exits from. Use your own VPN or proxy
for it.

## Install

```bash
git clone git@github.com:include5691/antigravity_patch.git antigravity_patch
cd antigravity_patch
python3 -m venv .venv
.venv/bin/pip install -e .
```

## Usage

```bash
.venv/bin/agproxy patch          # remove the gate
.venv/bin/agproxy run -- -p "hello"
.venv/bin/agproxy status         # what is in effect
.venv/bin/agproxy revert         # restore the original binary
```

`run` patches automatically when needed and then starts the client with your
environment unchanged, so it behaves exactly like `agy`.

The binary is found in `~/.local/bin`, `/usr/local/bin`, `/usr/bin`,
`/opt/antigravity` and `/usr/share/antigravity`. Use `--binary PATH` if the
client lives elsewhere or the choice is ambiguous.

### Fish wrapper

```fish
function agy --description 'Antigravity without the eligibility gate'
    ~/Documents/antigravity_patch/.venv/bin/agproxy run -- $argv
end
```

## Verify

```bash
.venv/bin/agproxy status
```

```
binary:  /home/you/.local/bin/agy
size:    286528488
patch:   applied
markers: ineligible=0 inexigible=30 AG_LS_PROXY=0 https_proxy=1
```

## Limits

- Patched: the CLI (`agy`) and `language_server` binaries. Not patched: the
  desktop app's JavaScript bundle, so the IDE keeps its own eligibility screen.
- A client update replaces the binary and drops the patch. Run `patch` again.
- A build without the `ineligible` marker is reported as unsupported instead of
  being modified blindly.
- Login traffic is not affected, so sign in as usual.

## Disclaimer

Unofficial, not affiliated with Google. It modifies a third-party client and
bypasses a regional restriction, which may violate the Antigravity terms of
service and can get the account suspended. Use it on an account you can afford
to lose.

MIT licensed.

---

# antigravity_patch

Снимает проверку eligibility в Antigravity одной правкой в бинарнике.
Команда: `agproxy`. Без прокси, DNS, служб и root.

Python 3.11+, только стандартная библиотека.

## Как это работает

При старте клиент вызывает
`daily-cloudcode-pa.googleapis.com/v1internal:loadCodeAssist`. В ответе есть
protobuf-поле `ineligible`, и клиент отказывается отправлять сообщения:

```
Eligibility check failed: Your current account is not eligible for Antigravity,
because it is not currently available in your location.
```

Патч переименовывает это поле внутри бинарника клиента:

| Было | Стало |
|---|---|
| `ineligible` | `inexigible` |

Поля с таким именем у клиента больше нет, поэтому аккаунт считается подходящим,
а запросы проходят.

Длина замены та же, поэтому смещения, релокации и размер файла не меняются. В
текущей сборке `agy` 1.5.23 таких вхождений 30, переименовываются все — это 30
байт. `revert` возвращает файл побайтово.

Сеть инструмент не трогает и вторую, независимую ошибку не лечит:

```
400 FAILED_PRECONDITION: User location is not supported for the API use.
```

Она зависит от IP, с которого идёт трафик. Для неё нужен свой VPN или прокси.

## Установка

```bash
git clone git@github.com:include5691/antigravity_patch.git antigravity_patch
cd antigravity_patch
python3 -m venv .venv
.venv/bin/pip install -e .
```

## Использование

```bash
.venv/bin/agproxy patch          # снять проверку
.venv/bin/agproxy run -- -p "привет"
.venv/bin/agproxy status         # что сейчас включено
.venv/bin/agproxy revert         # вернуть исходный бинарник
```

`run` при необходимости патчит сам и запускает клиент с вашим окружением без
изменений, то есть ведёт себя как `agy`.

Бинарник ищется в `~/.local/bin`, `/usr/local/bin`, `/usr/bin`,
`/opt/antigravity` и `/usr/share/antigravity`. Если клиент лежит в другом месте
или вариантов несколько, укажите `--binary PATH`.

### Обёртка для fish

```fish
function agy --description 'Antigravity без проверки eligibility'
    ~/Documents/antigravity_patch/.venv/bin/agproxy run -- $argv
end
```

## Проверка

```bash
.venv/bin/agproxy status
```

```
binary:  /home/you/.local/bin/agy
size:    286528488
patch:   applied
markers: ineligible=0 inexigible=30 AG_LS_PROXY=0 https_proxy=1
```

## Ограничения

- Патчатся бинарники CLI (`agy`) и `language_server`. Не патчится JavaScript
  десктопного приложения, поэтому у IDE остаётся свой экран проверки.
- Обновление клиента заменяет бинарник и снимает патч. Запустите `patch` снова.
- Сборка без маркера `ineligible` считается неподдерживаемой и не меняется
  вслепую.
- Вход в аккаунт не затрагивается, входите как обычно.

## Дисклеймер

Неофициальный проект, к Google отношения не имеет. Он меняет сторонний клиент и
обходит региональное ограничение: это может нарушать условия использования
Antigravity и привести к блокировке аккаунта. Используйте на аккаунте, который
не жалко.

Лицензия MIT.
