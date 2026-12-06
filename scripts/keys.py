#!/usr/bin/env python3
"""Save your own API keys once, in your own terminal. The AI assistant never sees or types them.

  python3 scripts/keys.py                  # menu: paste a key (hidden), it is tested, then saved
  python3 scripts/keys.py set minimax      # the same for one service (minimax | wavespeed)
  python3 scripts/keys.py status           # which keys are set: safe for the assistant, never shows a key
  python3 scripts/keys.py test             # test the saved keys with a free call; prints only OK or the reason
  python3 scripts/keys.py remove minimax   # forget a saved key

Keys are saved in ~/.config/cutkit/keys.env (Windows: %APPDATA%\\cutkit\\keys.env), readable only by you.
CutKit reads a key from the environment first (e.g. MINIMAX_API_KEY), then from that file.
`set` and the menu only work when you type into a real terminal: a key cannot be piped in by a program, so an assistant
cannot enter one for you. If you ever paste a key into a chat, make a new key on the service's website and delete the old one.
"""
import getpass, json, os, sys, tempfile, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import keys_file, read_keys_file

SERVICES = {
    "minimax": {"name": "MiniMax", "env": "MINIMAX_API_KEY", "use": "中文/英文配音 (voice-over)",
                "where": "https://www.minimax.io/platform  →  API Keys（用国际站账号 / global account）"},
    "wavespeed": {"name": "WaveSpeed", "env": "WAVESPEED_API_KEY", "use": "数字人讲师 (talking presenter, optional)",
                  "where": "https://wavespeed.ai  →  Access Keys"},
}
MINIMAX_HOSTS = ["https://api.minimax.io", "https://api.minimaxi.com"]   # global first; the second is MiniMax's China site


def _post(url, key, body, timeout=20):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def _get(url, key, timeout=20):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def test_minimax(key):
    """Free call (list of system voices). Returns (ok, message, extra settings to save)."""
    reasons = []
    for host in MINIMAX_HOSTS:
        try:
            r = _post(host + "/v1/get_voice", key, {"voice_type": "system"})
        except urllib.error.HTTPError as e:
            reasons.append(f"HTTP {e.code}")
            continue
        except Exception as e:                        # never echo the request: it carries the key
            return False, f"连不上 MiniMax（{type(e).__name__}）。检查网络后再试。 (could not reach MiniMax)", {}
        code = (r.get("base_resp") or {}).get("status_code")
        if code == 0:
            if host == MINIMAX_HOSTS[0]:
                return True, "MiniMax key 可以用 (works)", {"MINIMAX_API_HOST": ""}
            return True, "MiniMax key 可以用，这是中国站的 key，已自动设成中国站地址 (China-site key: host saved)", {"MINIMAX_API_HOST": host}
        reasons.append((r.get("base_resp") or {}).get("status_msg") or f"code {code}")
    why = "; ".join(dict.fromkeys(r.split(":")[0][:60] for r in reasons))
    return False, "MiniMax 不接受这个 key（" + why + "）。请到 MiniMax 后台重新复制一次完整的 key。 (key refused)", {}


def test_wavespeed(key):
    try:
        r = _get("https://api.wavespeed.ai/api/v3/balance", key)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return False, "WaveSpeed 不接受这个 key，请重新复制完整的 key。 (key refused)", {}
        return False, f"WaveSpeed 回复 HTTP {e.code}，稍后再试。", {}
    except Exception as e:
        return False, f"连不上 WaveSpeed（{type(e).__name__}）。检查网络后再试。 (could not reach WaveSpeed)", {}
    bal = (r.get("data") or {}).get("balance")
    extra = f"，余额 US${float(bal):.2f}" if isinstance(bal, (int, float)) else ""
    return True, f"WaveSpeed key 可以用{extra} (works)", {}


TESTS = {"minimax": test_minimax, "wavespeed": test_wavespeed}


def clean(raw, env):
    """Forgive what people paste by accident: spaces, quotes, 'Bearer ', 'NAME=' or 'export NAME='."""
    k = raw.strip()
    for p in ("export ", env + "=", "Bearer ", "bearer "):
        if k.startswith(p):
            k = k[len(p):].strip()
    return k.strip('"').strip("'").strip()


def save(updates, path=None):
    """Write keys.env readable only by the user (0600 in a 0700 folder); '' removes a setting."""
    path = path or keys_file()
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    if os.name != "nt":
        os.chmod(folder, 0o700)
    data = read_keys_file(path)
    for k, v in updates.items():
        if v:
            data[k] = v
        else:
            data.pop(k, None)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".keys_")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("# CutKit API keys. Written by scripts/keys.py. Do not share this file or paste it into a chat.\n")
        for k, v in data.items():
            fh.write(f"{k}={v}\n")
    if os.name != "nt":
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def need_terminal():
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit("请你自己在终端里运行这个命令（Mac：「终端」App；Windows：PowerShell），然后把 key 粘贴进去。\n"
                 "AI 助手不能替你输入 key，这是故意的。\n"
                 "(Run this yourself in your own terminal and paste the key there. An assistant cannot enter it for you.)")


def cmd_set(sid):
    need_terminal()
    s = SERVICES[sid]
    print(f"\n{s['name']}：{s['use']}")
    print(f"在哪里拿 key (get a key): {s['where']}")
    for _ in range(3):
        raw = getpass.getpass(f"粘贴你的 {s['name']} key，然后按回车（屏幕不会显示，这是正常的） / paste key, then Enter: ")
        key = clean(raw, s["env"])
        if not key:
            print("没有收到内容，已跳过。 (nothing pasted, skipped)")
            return False
        if len(key) < 16 or any(c.isspace() for c in key):
            print("这看起来不像完整的 key（太短或中间有空格），请重新复制。 (does not look like a whole key)")
            continue
        print("正在测试… (testing)")
        ok, msg, extra = TESTS[sid](key)
        print(("✓ " if ok else "✗ ") + msg)
        if ok:
            save({s["env"]: key, **extra})
            print(f"已保存到 (saved to) {keys_file()}")
            return True
        again = input("要再粘贴一次吗？ (try again?) [y/N] ").strip().lower()
        if again not in ("y", "yes", "是"):
            return False
    return False


def cmd_status():
    f = read_keys_file()
    print(f"key 文件 (keys file): {keys_file()}  {'(存在 exists)' if os.path.exists(keys_file()) else '(还没有 not yet)'}")
    for sid, s in SERVICES.items():
        src = "环境变量 environment" if os.environ.get(s["env"], "").strip() else "key 文件 keys file" if f.get(s["env"]) else None
        mark = f"✓ 已设置 set ({src})" if src else "– 未设置 not set"
        print(f"  {s['name']:10s} {mark:34s} {s['use']}")
    if f.get("MINIMAX_API_HOST"):
        print(f"  MiniMax 使用地址 (host): {f['MINIMAX_API_HOST']}")
    print("没有 key 也能出片：不配音（配音乐），或用你自己录的声音。 (No keys? Reels still work: music only, or your own recorded voice.)")


def cmd_test():
    f = read_keys_file()
    any_set = False
    for sid, s in SERVICES.items():
        key = os.environ.get(s["env"], "").strip() or f.get(s["env"], "")
        if not key:
            print(f"– {s['name']}: 未设置 (not set)")
            continue
        any_set = True
        ok, msg, _ = TESTS[sid](key)
        print(("✓ " if ok else "✗ ") + msg)
    if not any_set:
        print("还没有保存任何 key。运行 `python3 scripts/keys.py` 来添加。 (no keys saved yet)")


def cmd_remove(sid):
    s = SERVICES[sid]
    upd = {s["env"]: ""}
    if sid == "minimax":
        upd["MINIMAX_API_HOST"] = ""
    save(upd)
    print(f"已删除 {s['name']} key (removed).")


def cmd_menu():
    need_terminal()
    print("CutKit API keys：key 只保存在你自己的电脑上，AI 助手看不到。 (Keys stay on your computer.)")
    while True:
        print()
        cmd_status()
        print("\n  1) MiniMax 配音 (voice)\n  2) WaveSpeed 数字人 (presenter)\n  q) 完成 (done)")
        c = input("选一个 (choose): ").strip().lower()
        if c in ("1", "minimax"):
            cmd_set("minimax")
        elif c in ("2", "wavespeed"):
            cmd_set("wavespeed")
        elif c in ("q", "", "quit", "exit"):
            return


def main():
    a = sys.argv[1:]
    if not a:
        return cmd_menu()
    cmd = a[0]
    if cmd in ("-h", "--help", "help"):
        print(__doc__); return
    if cmd == "status":
        return cmd_status()
    if cmd == "test":
        return cmd_test()
    if cmd in ("set", "remove"):
        if len(a) < 2 or a[1] not in SERVICES:
            sys.exit(f"usage: keys.py {cmd} {'|'.join(SERVICES)}")
        return cmd_set(a[1]) if cmd == "set" else cmd_remove(a[1])
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
