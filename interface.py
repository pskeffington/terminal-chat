"""Small Tk front end. All conversations go through the JSON Lines client."""
import json
import os
from pathlib import Path
import queue
import shutil
import socket
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import access
import deploy
import pairing
import services


def settings():
    path = deploy.STATE/"settings.json"
    return json.loads(path.read_bytes()) if path.exists() else dict(retry=True)


def error(exc):
    messagebox.showerror("Terminal Chat", str(exc))


def transfer(title, card):
    win = tk.Toplevel()
    win.title(title)
    ttk.Label(win, text=title, padding=12).pack()
    text = tk.Text(win, width=60, height=5, wrap="char")
    text.insert("1.0", card)
    text.config(state="disabled")
    text.pack(padx=16)
    if shutil.which("qrencode"):
        data = subprocess.run(["qrencode", "-o", "-", "-s", "3"], input=card.encode(),
                              stdout=subprocess.PIPE, timeout=5, check=True).stdout
        win.image = tk.PhotoImage(data=data)
        ttk.Label(win, image=win.image).pack()

    def copy():
        win.clipboard_clear()
        win.clipboard_append(card)
    ttk.Button(win, text="Copy card", command=copy).pack(pady=12)
    ttk.Label(win, text="Transfer privately. Compare both fingerprints on the devices.").pack()


class App:
    def __init__(self, root):
        self.root = root
        root.title("Terminal Chat")
        root.geometry("760x610")
        root.minsize(580, 490)
        root.report_callback_exception = lambda typ, value, trace: error(value)
        self.proc = None
        self.stopping = self.exiting = False
        self.ready = False
        self.generation = 0
        self.pending = 0
        self.banner = tk.StringVar(value="Disconnected")
        self.frame = ttk.Frame(root, padding=20)
        self.frame.pack(fill="both", expand=True)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.home()

    def clear(self, title):
        for child in self.frame.winfo_children():
            child.destroy()
        ttk.Label(self.frame, text=title, font=("TkDefaultFont", 21, "bold")).pack(anchor="w")
        ttk.Label(self.frame, textvariable=self.banner, wraplength=650).pack(anchor="w", pady=8)

    def button(self, title, action):
        ttk.Button(self.frame, text=title, command=action, padding=7).pack(fill="x", pady=3)

    def home(self):
        self.clear("Terminal Chat")
        device = pairing.fingerprint(pairing.public(deploy.STATE/"identity/device.pub"))
        ttk.Label(self.frame, text=socket.gethostname()+"   ·   "+device).pack(anchor="w", pady=6)
        if not access.service():
            self.banner.set("Setup required • approve local SSH policy inspection to pair")
        else:
            self.banner.set("Disconnected • "+str(len(pairing.load()["peers"]))+" trusted devices")
        for label, action in (("Host Conversation", self.host), ("Join Conversation", self.join),
                              ("Pair Device", self.pair), ("Trusted Devices", self.devices),
                              ("Settings", self.preferences), ("Diagnostics", self.doctor)):
            self.button(label, action)

    def configure(self):
        if not pairing.HOST_KEY.exists() and sys.platform == "darwin":
            subprocess.run(["open", "x-apple.systempreferences:com.apple.Sharing-Settings.extension"])
            raise ValueError("Enable Remote Login for your account, then reopen setup.")
        if sys.platform != "darwin" and not services.available():
            if not messagebox.askyesno("Enable SSH", "Start the existing SSH server? This may allow "
                                       "other system accounts to log in under existing policy."):
                return False
            services.start_ssh()
        if not messagebox.askyesno("Restricted SSH setup", "Check OpenSSH policy and create a new "
                                   "app-managed authorization file? Existing SSH files stay unchanged."):
            return False
        access.setup()
        self.home()
        return True

    def host(self):
        if not pairing.load()["peers"]:
            return self.pair()
        if access.service() or self.configure():
            self.start(["host"])

    def join(self):
        peers = pairing.load()["peers"]
        if not peers:
            return self.pair()
        if len(peers) == 1:
            return self.start(["join", next(iter(peers))])
        self.devices()

    def devices(self):
        self.clear("Trusted devices")
        peers = pairing.load()["peers"]
        keys = list(peers)
        if keys:
            choices = ttk.Combobox(self.frame, state="readonly",
                values=[peers[k]["address"]+"   "+k for k in keys])
            choices.pack(fill="x")
            choices.current(0)
            selected = lambda: keys[choices.current()]
            info = tk.StringVar(value=pairing.describe(peers[selected()]))
            choices.bind("<<ComboboxSelected>>", lambda _: info.set(pairing.describe(peers[selected()])))
            ttk.Label(self.frame, textvariable=info).pack(anchor="w", pady=10)
            self.button("Join", lambda: self.start(["join", selected()]))
            self.button("Change address", lambda: self.address(selected()))
            self.button("Revoke", lambda: self.revoke(selected()))
        else:
            self.button("Pair Device", self.pair)
        self.button("Back", self.home)

    def address(self, key):
        names = []
        if messagebox.askyesno("Discovery", "Look up optional mDNS suggestions?"):
            names = pairing.discover()
        value = simpledialog.askstring("Change address", "Hostname or IP. Host key remains pinned."
                                       + "\n" + "\n".join(names[:10]))
        if value:
            with pairing.locked():
                db = pairing.load()
                device = db["peers"][key]
                device["address"] = value
                pairing.validate(device)
                pairing.save(db)
            self.devices()

    def revoke(self, key):
        if messagebox.askyesno("Revoke device", "Deny future connections from "+key+"?"):
            pairing.revoke(key)
            access.synchronize()
            self.devices()

    def pair(self):
        if not access.service() and not self.configure():
            return
        self.clear("Pair device")
        ttk.Label(self.frame, text=pairing.describe(pairing.local())).pack(anchor="w", pady=8)
        ttk.Label(self.frame, text="This device’s reachable IP address or hostname").pack(anchor="w")
        address = ttk.Combobox(self.frame)
        address.insert(0, socket.gethostname())
        address.pack(fill="x")
        ttk.Label(self.frame, text="1. Create an invitation here. Import it on the other device.\n"
                  "2. Import its reply here. Return the signed receipt to finish.\n"
                  "3. Compare both fingerprints independently. Cards expire after 5 minutes.").pack(
                      anchor="w", pady=8)

        def approve(description):
            return messagebox.askyesno("Verify before approval", description +
                "\n\nDo both fingerprints match the other screen exactly? Approve this device?")

        def receive(scan=False):
            if scan:
                name = filedialog.askopenfilename(title="Open QR image")
                if not name:
                    return
                token = subprocess.check_output(["zbarimg", "--quiet", "--raw", name],
                                                text=True, timeout=10)
            else:
                token = simpledialog.askstring("Pair", "Paste invitation, reply or signed receipt")
            if token:
                kind = pairing.decode(token.strip())["kind"]
                result = pairing.accept(token.strip(), approve, address.get())
                access.synchronize()
                if result:
                    transfer("Return reply" if kind == "invite" else "Return signed receipt", result)
                else:
                    messagebox.showinfo("Paired", "Device trusted. Either endpoint can host.")
                    self.home()

        self.button("Create invitation", lambda: transfer("Send invitation", pairing.invite(address.get())))
        self.button("Paste card", receive)
        if shutil.which("zbarimg"):
            self.button("Import QR image", lambda: receive(True))
        self.button("Discover SSH names (optional)", lambda: messagebox.showinfo(
            "Unverified mDNS hints", "\n".join(pairing.discover()) or "No advertised devices"))
        self.button("Back", self.home)

    def preferences(self):
        self.clear("Settings")
        retry = tk.BooleanVar(value=settings()["retry"])
        ttk.Checkbutton(self.frame, text="Retry interrupted trusted sessions without replay",
                        variable=retry, command=lambda: deploy.atomic(deploy.STATE/"settings.json",
                        json.dumps(dict(retry=retry.get())).encode())).pack(anchor="w")
        self.button("Configure restricted SSH", self.configure)
        self.button("Launch at login", lambda: services.configure("login"))
        self.button("Disable startup service", lambda: services.configure("off"))
        self.button("Install signed update", self.update)
        self.button("Roll back previous version", lambda: self.change(deploy.rollback))
        self.button("Rotate identity and clear trust", self.rotate)
        self.button("Uninstall", self.remove)
        self.button("Back", self.home)

    def change(self, action):
        action()
        messagebox.showinfo("Terminal Chat", "Change complete. Reopen the application.")
        self.close()

    def update(self):
        path = filedialog.askopenfilename(title="Select update ZIP with adjacent .sig")
        if path:
            self.change(lambda: deploy.update(path))

    def rotate(self):
        if messagebox.askyesno("Rotate", "Revoke this key on every other device first. "
                               "Generate a new key and clear local trust?"):
            access.rotate()
            self.home()

    def remove(self):
        if messagebox.askyesno("Remove Terminal Chat", "Remove this user's install and SSH grants?"):
            args = [deploy.BIN, "uninstall"]
            if messagebox.askyesno("Remove credentials", "Permanently erase app keys and trusted devices?"):
                args.append("--purge-credentials")
            subprocess.run(args, check=True)
            messagebox.showinfo("Removed", "User installation removed. Remove the system package "
                                 "or installer app separately if present.")
            self.root.destroy()

    def doctor(self):
        result = subprocess.run([deploy.BIN, "doctor"], capture_output=True, text=True, timeout=15)
        messagebox.showinfo("Diagnostics", result.stdout or result.stderr)

    def start(self, args, attempt=0):
        self.generation += 1
        generation = self.generation
        self.clear("Host" if args[0] == "host" else "Join")
        self.banner.set("Connecting…" if not attempt else f"Reconnecting • attempt {attempt}/3")
        self.button("Disconnect", self.disconnect)
        history = tk.Text(self.frame, wrap="word", state="disabled", height=16)
        history.pack(fill="both", expand=True)
        entry = ttk.Entry(self.frame)
        entry.pack(fill="x", pady=6)
        entry.focus_set()
        self.pending = 0
        self.ready = False
        proc = self.proc = subprocess.Popen([deploy.BIN, "--json", *args],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=dict(os.environ, TERMCHAT_UI="1"))
        events = queue.Queue(256)
        writes = queue.Queue(65)

        def publish(obj):
            while self.generation == generation:
                try:
                    events.put(obj, timeout=.25)
                    return
                except queue.Full:
                    continue

        def read():
            try:
                for line in proc.stdout:
                    publish(json.loads(line))
            except ValueError:
                services.stop(proc)
            finally:
                proc.wait()
                publish(None)

        def send():
            while proc.poll() is None and self.generation == generation:
                try:
                    msg = writes.get(timeout=.25)
                    if msg is None:
                        proc.stdin.close()
                        return
                    proc.stdin.write(msg)
                    proc.stdin.flush()
                except queue.Empty:
                    continue
                except (OSError, ValueError):
                    return

        def append(msg):
            history.config(state="normal")
            history.insert("end", msg+"\n")
            if int(history.index("end-1c").split(".")[0]) > 500:
                history.delete("1.0", "2.0")
            history.see("end")
            history.config(state="disabled")

        def submit(*_):
            text = entry.get()
            if self.stopping or not self.ready or not text:
                return
            if self.pending >= 64 or len(text.encode()) > 4096 or "\n" in text:
                return messagebox.showwarning("Message", "Wait for delivery or shorten the line.")
            writes.put_nowait((json.dumps(dict(text=text))+"\n").encode())
            self.pending += 1
            append("You   "+text)
            entry.delete(0, "end")

        self.writes = writes
        self.button("Send", submit)
        entry.bind("<Return>", submit)
        threading.Thread(target=read, daemon=True).start()
        threading.Thread(target=send, daemon=True).start()
        identity = args[1] if len(args) > 1 else ""

        def poll():
            nonlocal identity
            if self.generation != generation:
                return
            for _ in range(64):
                try:
                    obj = events.get_nowait()
                except queue.Empty:
                    break
                if obj is None:
                    self.ready = False
                    code = proc.returncode
                    self.proc = None
                    proc.stdout.close()
                    proc.stdin.close()
                    self.banner.set(f"Disconnected • exit {code} • {self.pending} unconfirmed")
                    if self.stopping:
                        self.stopping = False
                        if self.pending:
                            messagebox.showwarning("Unconfirmed", f"{self.pending} sends have no receipt.")
                        if self.exiting:
                            self.root.destroy()
                        else:
                            self.home()
                        return
                    if code in (4, 5) and attempt < 3 and settings()["retry"] and not self.pending:
                        self.root.after(2000*(attempt+1), lambda: self.generation == generation
                                        and self.start(args, attempt+1))
                    return
                kind = obj["event"]
                if kind == "waiting":
                    self.banner.set("Waiting for a trusted device")
                elif kind == "authenticated":
                    identity = obj["device"]
                elif kind == "ready":
                    self.ready = True
                    self.banner.set("Secure SSH • "+identity)
                elif kind == "message":
                    append("Peer   "+"".join(c if c.isprintable() else "�" for c in obj["text"]))
                elif kind == "delivered":
                    self.pending -= 1
            self.root.after(20, poll)
        poll()

    def disconnect(self, exiting=False):
        if not self.proc:
            self.generation += 1
            self.home()
            return
        self.exiting = exiting or self.exiting
        if self.stopping:
            return
        self.stopping = True
        self.banner.set("Disconnecting…")
        proc = self.proc
        graceful = self.ready
        if graceful:
            # A reserved slot follows all accepted messages. Only the sender
            # thread closes the live pipe, so Tk cannot wait on a blocked write.
            self.writes.put_nowait(None)

        def finish():
            if graceful:
                try:
                    proc.wait(6)
                    return
                except subprocess.TimeoutExpired:
                    pass
            services.stop(proc)
        threading.Thread(target=finish, daemon=True).start()

    def close(self):
        if self.proc:
            self.disconnect(exiting=True)
        else:
            self.generation += 1
            self.root.destroy()


def launch():
    root = tk.Tk()
    App(root)
    root.mainloop()
