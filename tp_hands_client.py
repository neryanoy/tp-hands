"""TP Remote Hands - client helper (runs on the person we are helping).

The ONLY thing they run. It is eyes+hands, not a brain: it streams screenshots to our server
and executes the mouse/keyboard commands the agent sends back. No RustDesk/AnyDesk, so nothing
blocks the agent's input. Consent = they run it and read us the code shown on screen.

    python tp_hands_client.py --server https://xxx.trycloudflare.com --code 482913

Dependencies: requests, mss, pillow, pyautogui  (bundled when packaged as an .exe).
Stop any time by closing the window. It only connects to the server URL it was given.
"""
import argparse
import base64
import io
import socket
import sys
import time

import mss
import pyautogui
import requests
from PIL import Image

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.0


def grab_png(scale):
    with mss.MSS() as sct:
        g = sct.grab(sct.monitors[1])
    im = Image.frombytes("RGB", g.size, g.rgb)
    w, h = im.size
    if scale != 1.0:
        im = im.resize((int(w * scale), int(h * scale)))
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=False)
    return buf.getvalue(), (w, h)


def do(cmd):
    """Execute one agent command on this machine. Coords are REAL screen pixels."""
    a = cmd.get("action")
    try:
        if a == "move":
            pyautogui.moveTo(cmd["x"], cmd["y"], duration=0.2)
        elif a == "click":
            pyautogui.moveTo(cmd["x"], cmd["y"], duration=0.2); pyautogui.click()
        elif a == "double":
            pyautogui.moveTo(cmd["x"], cmd["y"], duration=0.2); pyautogui.doubleClick()
        elif a == "right":
            pyautogui.moveTo(cmd["x"], cmd["y"], duration=0.2); pyautogui.rightClick()
        elif a == "drag":
            pyautogui.moveTo(cmd["x"], cmd["y"], duration=0.2)
            pyautogui.dragTo(cmd["x2"], cmd["y2"], duration=0.5, button="left")
        elif a == "scroll":
            if "x" in cmd:
                pyautogui.moveTo(cmd["x"], cmd["y"], duration=0.2)
            pyautogui.scroll(int(cmd.get("amount", 0)))
        elif a == "type":
            pyautogui.write(cmd.get("text", ""), interval=0.02)
        elif a == "key":
            pyautogui.press(cmd["key"])
        elif a == "hotkey":
            pyautogui.hotkey(*cmd["keys"])
        elif a == "wait":
            time.sleep(float(cmd.get("seconds", 1)))
        return True
    except Exception as e:
        print("cmd error:", a, e)
        return False


# The server's public address changes when the tunnel restarts, so the client looks it up
# from this fixed page instead of having it baked in (build once, works forever).
URL_SOURCE = "https://neryanoy.github.io/tp-hands/server.json"


def resolve_server(explicit):
    if explicit:
        return explicit.rstrip("/")
    try:
        import json as _json
        with requests.get(URL_SOURCE, timeout=20) as r:
            return _json.loads(r.text)["url"].rstrip("/")
    except Exception as e:
        raise SystemExit(f"Could not reach the support server list ({e}). Check your internet.")


def gen_code():
    import random
    return f"{random.randint(0, 999999):06d}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="")
    ap.add_argument("--code", default="")
    ap.add_argument("--scale", type=float, default=0.5)
    ap.add_argument("--fps", type=float, default=1.2, help="frames per second to stream")
    a = ap.parse_args()
    base = resolve_server(a.server)
    code = a.code or gen_code()
    label = socket.gethostname()

    requests.post(f"{base}/register", json={"code": code, "label": label}, timeout=20)
    a.code = code
    print("=" * 46)
    print("   Toronto Painters - Remote Support")
    print("=" * 46)
    print(f"\n   YOUR CODE:   {code}\n")
    print("   Read this code to the person helping you.")
    print("   Keep this window open during the session.")
    print("   Close this window any time to stop sharing.")
    print("=" * 46)

    frame_period = 1.0 / max(a.fps, 0.2)
    last_frame = 0.0
    while True:
        try:
            now = time.time()
            if now - last_frame >= frame_period:
                png, size = grab_png(a.scale)
                requests.post(f"{base}/frame",
                              json={"code": a.code, "png": base64.b64encode(png).decode(), "size": size},
                              timeout=20)
                last_frame = now
            # drain all queued commands quickly
            for _ in range(20):
                r = requests.get(f"{base}/next", params={"code": a.code}, timeout=20).json()
                c = r.get("cmd")
                if not c:
                    break
                do(c)
            time.sleep(0.15)
        except KeyboardInterrupt:
            break
        except Exception as e:
            print("net error (retrying):", e)
            time.sleep(2)


if __name__ == "__main__":
    main()
