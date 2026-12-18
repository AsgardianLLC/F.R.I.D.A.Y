"""F.R.I.D.A.Y.'s window. She keeps listening when it's hidden.

  pythonw friday_app.py            open her
  pythonw friday_app.py --hidden   start in the background (used at sign-in)
"""
import os
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
import webbrowser

import numpy as np

import friday
import phone
import phone_page
import transcript
import updater
from light import Light

PORT = 47613  # only reachable from this PC; lets a second click reopen the window
HELLO = b"friday-show"
CLOSE = b"friday-stop"  # sent by new_voice.py before it restarts her

BACKGROUND = np.array([8, 14, 20], np.float32)
PANEL = np.array([20, 48, 64], np.float32)
LINE = np.array([46, 107, 125], np.float32)
TEXT, SOFT, FAINT = "#d8f8ff", "#7fb9c6", "#4d8090"
COLORS = {
    "starting": (46, 107, 125),
    "idle": (46, 205, 200),
    "listening": (0, 229, 255),
    "followup": (0, 229, 255),
    "opening": (226, 166, 62),
    "looking": (140, 200, 255),
    "thinking": (226, 166, 62),
    "speaking": (40, 232, 180),
    "muted": (74, 92, 102),
    "error": (214, 72, 72),
}


def already_running():
    """Ask a running copy to show itself. True if there was one."""
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=1) as s:
            s.sendall(HELLO)
            return s.recv(2) == b"ok"
    except OSError:
        return False


class AppScreen(friday.Screen):
    """Holds what she's doing. Her thread writes it and the window reads it."""

    def __init__(self):
        super().__init__()
        self.state = "starting"
        self.you = ""
        self.reply = ""
        self.mic = 0.0
        self.wants_attention = False
        self.words = ([], 0.0, 0.0)
        self.window = (0.0, 0.0)
        self.talked = []  # this session's conversation, kept in memory only
        self.copy_wanted = None
        self.parts = None  # brain, ears and voice, once loaded

    def status(self, state):
        self.state = state
        if state in ("listening", "looking", "thinking"):
            self.wants_attention = True

    def waiting(self, seconds):
        self.window = (time.monotonic(), seconds)

    def time_left(self):
        """How much of her waiting time is left, 1 down to 0."""
        began, seconds = self.window
        return max(0.0, 1 - (time.monotonic() - began) / seconds) if seconds else 0.0

    def heard(self, text):
        self.you, self.reply = text, ""
        self.talked = [*self.talked[-199:], (time.time(), "YOU", text)]

    def answered(self, name, text):
        self.reply = friday.speakable(text)
        self.talked = [*self.talked[-199:], (time.time(), name, self.reply)]

    def ready(self, brain, ears, voice):
        self.parts = (brain, ears, voice)

    def copy_last(self):
        hers = [text for _, who, text in self.talked if who != "YOU"]
        self.copy_wanted = hers[-1] if hers else None  # the window does the copying
        return bool(hers)

    def mic_level(self, level):
        self.mic = max(level, self.mic * 0.85)

    def voice_levels(self, levels, seconds):
        self.words = (levels, seconds, time.monotonic())

    def spoken(self):
        """How far through the current sentence she is, 0 to 1."""
        _, seconds, began = self.words
        return min(1.0, (time.monotonic() - began) / seconds) if seconds else 0.0

    def loudness(self):
        if self.state == "speaking":
            levels, seconds, began = self.words
            i = int((time.monotonic() - began) / seconds * len(levels)) if seconds else -1
            return min(1.0, levels[i] * 5) if 0 <= i < len(levels) else 0.0
        if self.state in ("idle", "listening", "followup"):
            return min(1.0, self.mic * 8)
        return 0.0


def backdrop(width, height, panels, zoom):
    """Near-black slate with a faint grid, and see-through panels with thin outlines."""
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    far = np.hypot((xx - width / 2) / width, (yy - height * 0.45) / height)
    image = BACKGROUND + np.clip(1 - far * 1.6, 0, 1)[..., None] * np.array([6, 22, 30])
    step = max(8, int(30 * zoom))
    image[::step] += LINE * 0.07
    image[:, ::step] += LINE * 0.07
    for x1, y1, x2, y2 in panels:
        area = image[y1:y2, x1:x2]
        area[:] = area * 0.5 + PANEL * 0.5
        for edge in (image[y1, x1:x2], image[y2 - 1, x1:x2],
                     image[y1:y2, x1], image[y1:y2, x2 - 1]):
            edge[:] = LINE
    image[0], image[-1], image[:, 0], image[:, -1] = LINE, LINE, LINE, LINE
    return image.astype(np.float32)


def ppm(image):
    h, w = image.shape[:2]
    return b"P6 %d %d 255\n" % (w, h) + image.tobytes()


class App:
    def __init__(self, cfg, hidden=False):
        self.cfg = cfg
        self.screen = AppScreen()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(cfg["name"])
        self.root.resizable(False, False)
        self.bare = False  # only the little card has no title bar or taskbar button
        self.tucked = False  # minimized before the card popped up, so it goes back there
        try:
            self.icon = tk.PhotoImage(data=phone_page.icon(64))
            self.root.iconphoto(True, self.icon)
        except tk.TclError:
            pass  # she works the same with the plain icon
        self.root.configure(bg="#070a12")
        self.screen.window = self.root.winfo_id()
        self.zoom = max(1.0, self.root.winfo_fpixels("1i") / 96)
        self.canvas = tk.Canvas(self.root, highlightthickness=0, bg="#070a12")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.root.bind("<Escape>", lambda _: self.hide())
        self.root.protocol("WM_DELETE_WINDOW", self.hide)
        self.full = False
        self.small = False  # the little card she uses when she pops up by herself
        self.visible = False
        self.came_by_itself = False
        self.quiet_since = time.monotonic()
        self.place = None
        self.grab = None
        self.color = np.array(COLORS["starting"], np.float32)
        self.loud = 0.0
        self.last = time.monotonic()
        self.show_requested = threading.Event()
        self.worker = None
        self.quit_at = None
        self.notice = ("", 0.0)  # a message shown in place of the status for a while
        self.update = None
        self.updating = False
        self.log = None
        self.link = self.phone_box = None
        self.link_tried = False
        self.layout()
        if not hidden:
            self.show()
        threading.Thread(target=self.answer_door, daemon=True).start()
        self.start_worker()
        self.tick()

    # -------------------------------------------------------- her own thread

    def start_worker(self):
        self.screen.state = "starting"
        self.worker = threading.Thread(target=self.work, daemon=True)
        self.worker.start()

    def work(self):
        try:
            friday.run(self.cfg, self.screen)
            self.screen.quit.set()
        except Exception as error:
            # Errors only. What you say is never written to this file.
            with open(friday.HERE / "friday.log", "a", encoding="utf-8") as log:
                log.write(time.strftime("%Y-%m-%d %H:%M:%S\n") + traceback.format_exc())
            self.screen.you = ""
            self.screen.reply = f"{error}"
            self.screen.state = "error"
            self.screen.wants_attention = True

    def answer_door(self):
        """Reopen the window when her icon is clicked a second time."""
        try:
            door = socket.create_server(("127.0.0.1", PORT))
        except OSError:
            return
        while True:
            try:
                visitor, _ = door.accept()
                with visitor:
                    visitor.settimeout(1)
                    asked = visitor.recv(len(HELLO))
                    if asked == HELLO:
                        visitor.sendall(b"ok")
                        self.show_requested.set()
                    elif asked == CLOSE:
                        visitor.sendall(b"ok")
                        self.quit()
            except OSError:
                continue

    # ------------------------------------------------------------ the window

    def px(self, n):
        return int(n * self.zoom)

    def layout(self):
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        px = self.px
        if self.full:
            self.w, self.h, x, y = sw, sh, 0, 0
        else:
            want = (380, 470) if self.small else (940, 560)
            self.w, self.h = min(px(want[0]), sw - px(40)), min(px(want[1]), sh - px(110))
            x, y = sw - self.w - px(20), sh - self.h - px(60 if self.small else 95)
            if self.place and not self.small:
                x, y = self.place
        if not self.full:
            self.root.geometry(f"{self.w}x{self.h}+{x}+{y}")
        big = 1.35 if self.full else 1
        self.code = lambda n, *style: ("Consolas", int(n * big), *style)
        self.plain = lambda n, *style: ("Bahnschrift", int(n * big), *style)
        self.canvas.delete("all")
        self.shown = self.shown_talk = self.shown_clock = None
        (self.layout_card if self.small else self.layout_wide)(px, big)
        self.layout_buttons(px)

    def place_light(self, size, x, y, panels):
        back = backdrop(self.w, self.h, panels, self.zoom)
        self.light = Light(size)
        self.ox, self.oy = x, y
        self.patch = back[y:y + size, x:x + size]
        self.back_photo = tk.PhotoImage(data=ppm(np.clip(back, 0, 255).astype(np.uint8)))
        self.light_photo = tk.PhotoImage(width=size, height=size)
        self.canvas.create_image(0, 0, image=self.back_photo, anchor="nw")
        self.canvas.create_image(x, y, image=self.light_photo, anchor="nw")

    def label(self, x, y, text="", font=None, fill=FAINT, anchor="nw", **more):
        return self.canvas.create_text(x, y, text=text, font=font or self.code(9),
                                       fill=fill, anchor=anchor, **more)

    def status_bar(self, x1, y1, x2, y2):
        """A thin bar: fills as she speaks, sweeps while she thinks."""
        self.bar = (x1, y1, x2, y2)
        self.canvas.create_rectangle(x1, y1, x2, y2, outline="#2e6b7d", fill="#0b1820")
        self.bar_fill = self.canvas.create_rectangle(x1, y1, x1, y2, outline="", fill="#1cd8a4")

    def layout_card(self, px, big):
        size = px(250)
        self.place_light(size, (self.w - size) // 2, px(34), [])
        self.label(px(16), px(14), self.cfg["name"], self.code(11, "bold"), TEXT)
        mid, y = self.w // 2, px(34) + size
        self.status_bar(px(40), y, self.w - px(40), y + px(5))
        self.t_status = self.label(mid, y + px(12), anchor="n", fill=SOFT)
        self.t_reply = self.label(mid, y + px(36), font=self.plain(11), fill=TEXT,
                                  anchor="n", width=self.w - px(40), justify="center")
        self.talk_box = None

    def layout_wide(self, px, big):
        g = px(16)
        top, bottom = px(48), self.h - px(46)
        left = int(px(190) * big)
        right = int(px(270) * big)
        boxes = {"time": (g, top, g + left, top + int(px(104) * big))}
        y = boxes["time"][3] + g
        boxes["mic"] = (g, y, g + left, y + int(px(116) * big))
        y = boxes["mic"][3] + g
        boxes["info"] = (g, y, g + left, y + int(px(150) * big))
        boxes["talk"] = (self.w - g - right, top, self.w - g, bottom)
        x1, x2 = g + left + g, self.w - g - right - g
        bar_y = bottom - int(px(52) * big)
        size = min(x2 - x1, bar_y - top - px(4), 900)
        self.place_light(size, (x1 + x2 - size) // 2, top + (bar_y - top - size) // 2,
                         boxes.values())
        self.label(g, px(16), self.cfg["name"], self.code(14, "bold"), TEXT)
        pad = px(12)

        def heading(name, text):
            bx, by = boxes[name][:2]
            self.label(bx + pad, by + pad, text)
            return bx + pad, by + pad

        bx, by = heading("time", "LOCAL TIME")
        self.t_clock = self.label(bx, by + int(px(18) * big), font=self.code(22), fill=TEXT)
        self.t_date = self.label(bx, by + int(px(60) * big), fill=SOFT)
        bx, by = heading("mic", "MICROPHONE")
        self.bars, self.history = [], [0.0] * 24
        self.bar_base = boxes["mic"][3] - pad
        self.bar_tall = self.bar_base - by - int(px(22) * big)
        step = (left - 2 * pad) / 24
        for i in range(24):
            self.bars.append((bx + i * step, bx + i * step + max(2, step * 0.6),
                              self.canvas.create_rectangle(0, 0, 0, 0, outline="")))
        bx, by = heading("info", "SETTINGS")
        wake = self.cfg["wake_words"][0].upper()
        wait = self.cfg["reply_seconds"]
        for i, (name, value) in enumerate([
                ("WAKE", wake), ("REPLY WAIT", f"{wait} SEC" if wait else "OFF"),
                ("WEB", "ON" if self.cfg["web_search"] else "OFF"),
                ("SCREEN", "ON REQUEST" if self.cfg["see_screen"] else "OFF"),
                ("VERSION", str(updater.current()))]):
            line = by + int(px(26 + 22 * i) * big)
            self.label(bx, line, name)
            self.label(boxes["info"][2] - pad, line, value, fill=SOFT, anchor="ne")
        bx, by = heading("talk", "CONVERSATION")
        x1b, y1b, x2b, y2b = boxes["talk"]
        self.talk_box = (bx, by + int(px(24) * big), x2b - pad, y2b - pad)
        self.status_bar(x1 + px(20), bar_y, x2 - px(20), bar_y + int(px(8) * big))
        self.t_status = self.label((x1 + x2) // 2, bar_y + int(px(20) * big), anchor="n",
                                   font=self.code(10), fill=SOFT, width=x2 - x1,
                                   justify="center")
        self.t_reply = None

    def layout_buttons(self, px):
        self.buttons = {}
        c = self.canvas
        for i, (key, label, action) in enumerate([
                ("mic", "MIC OFF", self.toggle_mic),
                ("full", "EXIT FULL" if self.full else "FULL" if self.small else "FULL SCREEN",
                 self.toggle_full),
                ("log", "LOG" if self.small else "TRANSCRIPT", self.show_transcript),
                ("phone", "PHONE", self.show_phone),
                ("update", "UPDATE", self.update_clicked),
                ("hide", "HIDE", self.hide), ("quit", "QUIT", self.quit)]):
            item = self.label(int(self.w * (i + 0.5) / 7), self.h - px(22), label,
                              self.code(8 if self.small else 10), SOFT, "center")
            c.tag_bind(item, "<Enter>", lambda _, j=item: c.itemconfigure(j, fill="#ffffff"))
            c.tag_bind(item, "<Leave>", lambda _, j=item: c.itemconfigure(j, fill=SOFT))
            self.buttons[key] = (item, action)

    def minimized(self):
        return self.visible and self.root.state() == "iconic"

    def dress(self):
        """A normal window with a title bar and taskbar button. The card has neither."""
        if self.bare != self.small:
            self.bare = self.small
            self.root.withdraw()  # Windows only notices the change on a hidden window
            self.root.overrideredirect(self.bare)
            self.root.update_idletasks()

    def dark_title(self):
        if os.name != "nt" or self.bare:
            return
        import ctypes
        from ctypes import wintypes
        try:
            user = ctypes.WinDLL("user32")
            user.GetAncestor.restype = wintypes.HWND
            user.GetAncestor.argtypes = wintypes.HWND, wintypes.UINT
            paint = ctypes.WinDLL("dwmapi").DwmSetWindowAttribute
            paint.argtypes = wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD
            on = ctypes.c_int(1)
            paint(user.GetAncestor(self.root.winfo_id(), 2), 20, ctypes.byref(on), 4)
        except (AttributeError, OSError):
            pass  # older Windows: a light title bar

    def come_forward(self):
        """In front once. After that, whatever you click goes over her."""
        self.root.attributes("-topmost", True)
        self.root.lift()
        self.root.attributes("-topmost", False)

    def show(self, by_itself=False):
        self.quiet_since = time.monotonic()
        if by_itself and self.visible:
            if not self.minimized():
                return  # already open, maybe behind something: leave it where you put it
            self.tucked = True
            self.visible = False
        if not self.visible:
            self.came_by_itself = by_itself
            if self.small != by_itself or self.full and by_itself:
                if self.full:
                    self.set_full(False)
                self.small = by_itself
                self.dress()
                self.layout()
            self.visible = True
        self.root.deiconify()
        self.dark_title()
        self.come_forward()
        if not by_itself:
            self.tucked = False
            self.root.focus_force()

    def hide(self):
        self.visible = self.tucked = False
        self.root.withdraw()

    def put_card_away(self):
        """The card leaves by itself. If she was minimized, she goes back to the taskbar."""
        tucked = self.tucked
        self.hide()
        if tucked:
            self.small = self.came_by_itself = False
            self.dress()
            self.layout()
            self.root.iconify()
            self.visible = True

    def set_full(self, full):
        self.full = full
        self.root.resizable(full, full)  # a fixed size would refuse to fill the screen
        self.root.attributes("-fullscreen", full)

    def toggle_full(self):
        was_card = self.small
        self.small = self.came_by_itself = self.tucked = False
        self.dress()
        if was_card:
            self.root.deiconify()
        self.set_full(not self.full)
        self.layout()
        self.dark_title()

    def toggle_mic(self):
        event = self.screen.muted
        event.clear() if event.is_set() else event.set()

    def quit(self):
        self.screen.quit.set()
        self.stop_talking()

    def copy(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update_idletasks()

    def show_transcript(self):
        """Everything said in the last day, in a normal window you can copy from."""
        if self.log:
            self.log.destroy()
        talked = [e for e in self.screen.talked if e[1] != "ERROR"]
        try:
            entries = transcript.combine(transcript.history(), talked)
        except Exception:
            entries = talked
        text = transcript.as_text(entries, self.cfg["name"]) or "Nothing said yet."
        hers = [said for _, who, said in entries if who != "YOU"]

        self.log = box = tk.Toplevel(self.root)
        box.title(f"{self.cfg['name']} transcript, last 24 hours")
        box.configure(bg="#0b1820")
        box.geometry(f"{self.px(640)}x{self.px(620)}+{self.px(60)}+{self.px(60)}")
        bar = tk.Frame(box, bg="#0b1820")
        bar.pack(side="bottom", fill="x", padx=self.px(12), pady=self.px(10))
        note = tk.Label(bar, text="", bg="#0b1820", fg="#2ee6d6", font=("Bahnschrift", 11))

        def button(label, what, done):
            def click():
                self.copy(what)
                note.configure(text=done)
            tk.Button(bar, text=label, command=click, bg="#10222f", fg=TEXT, bd=0,
                      activebackground="#2e6b7d", activeforeground="#ffffff",
                      font=("Bahnschrift", 11), padx=self.px(12),
                      pady=self.px(6)).pack(side="left", padx=(0, self.px(8)))

        button("Copy everything", text, "Copied. Paste it anywhere.")
        if hers:
            button("Copy last answer", hers[-1], "Last answer copied.")
        note.pack(side="left", padx=self.px(8))
        slide = tk.Scrollbar(box)
        slide.pack(side="right", fill="y")
        page = tk.Text(box, wrap="word", bg="#0b1820", fg=TEXT, bd=0, padx=self.px(16),
                       pady=self.px(12), font=("Bahnschrift", 12), spacing2=3,
                       selectbackground="#2e6b7d", selectforeground="#ffffff",
                       yscrollcommand=slide.set)
        page.pack(fill="both", expand=True)
        slide.configure(command=page.yview)
        page.insert("1.0", text)
        page.configure(state="disabled")  # you can still select and press Ctrl+C
        page.bind("<Button-1>", lambda _: page.focus_set())
        page.see("end")
        box.lift()
        box.focus_force()

    def start_link(self):
        """Let paired phones in. Raises if she hasn't finished loading."""
        if not self.link:
            if not self.screen.parts:
                raise RuntimeError("She's still starting up. Try again in a minute.")
            self.link = phone.PhoneLink(self.cfg, *self.screen.parts, self.screen)

    def reopen_link(self):
        try:
            self.start_link()
        except Exception as error:
            print(f"  [Phone link] {error}")

    def show_phone(self):
        """Step by step: connect this PC and the phone, then pair them."""
        if self.phone_box:
            self.phone_box.destroy()
        self.phone_box = box = tk.Toplevel(self.root)
        box.title("Friday on your phone")
        box.configure(bg="#0b1820", padx=self.px(22), pady=self.px(18))
        box.geometry(f"{self.px(560)}x{self.px(430)}+{self.px(80)}+{self.px(80)}")
        words = tk.Label(box, bg="#0b1820", fg=TEXT, font=("Bahnschrift", 13), justify="left",
                         anchor="nw", wraplength=self.px(510), text="Checking the connection...")
        words.pack(fill="both", expand=True)
        row = tk.Frame(box, bg="#0b1820")
        row.pack(fill="x")
        found = []

        def button(label, action):
            tk.Button(row, text=label, command=action, bg="#10222f", fg=TEXT, bd=0,
                      activebackground="#2e6b7d", activeforeground="#ffffff",
                      font=("Bahnschrift", 11), padx=self.px(12),
                      pady=self.px(6)).pack(side="left", padx=(0, self.px(8)))

        def work():
            try:
                self.start_link()
                found.append(phone.connect())
            except Exception as error:
                found.append(("problem", str(error)))

        def forget():
            self.link.pairing.forget_all()
            words.configure(text="Every phone has been unpaired. Click New code to pair one again.")

        def wait():
            if not box.winfo_exists():
                return
            if not found:
                box.after(300, wait)
                return
            state, detail = found.pop()
            if state == "ready":
                code = self.link.pairing.new_code()
                words.configure(text=(
                    "1. On your phone, turn on Tailscale.\n\n"
                    f"2. In Chrome, open:\n{detail}\n\n"
                    f"3. Type this code:   {code[:3]} {code[3:]}\n"
                    "It works once, for five minutes.\n\n"
                    "4. In Chrome's menu, tap Add to Home screen.\n\n"
                    "Only share this code with your own phone."))
                button("Copy address", lambda: self.copy(detail))
                button("New code", self.show_phone)
                button("Unpair all phones", forget)
                return
            text, link = {
                "missing": ("Friday needs Tailscale, a free private link between your own "
                            "devices.\n\n1. Install it on this PC and sign in.\n\n2. Install the "
                            "Tailscale app on your phone and sign in to the same account.\n\n"
                            "3. Click Check again.", detail),
                "signed_out": ("Tailscale is installed, but it isn't connected.\n\nClick its icon "
                               "near the clock, sign in, then click Check again.", ""),
                "allow": ("Tailscale needs your OK to make the connection secure.\n\nClick Open "
                          "page, turn it on, then click Check again.", detail),
            }.get(state, (f"That didn't work:\n\n{detail}", ""))
            words.configure(text=text)
            if link:
                button("Open page", lambda: webbrowser.open(link))
            button("Check again", self.show_phone)

        threading.Thread(target=work, daemon=True).start()
        wait()
        box.lift()
        box.focus_force()

    def say_on_screen(self, text, seconds=8):
        self.notice = (text, time.monotonic() + seconds)

    def update_clicked(self):
        """First click looks for an update. A second click installs it."""
        if self.updating:
            return
        self.updating = True
        job = self.install_update if self.update else self.look_for_update
        threading.Thread(target=job, daemon=True).start()

    def look_for_update(self):
        self.say_on_screen("CHECKING FOR AN UPDATE", 60)
        try:
            self.update = updater.find(self.cfg)
            if self.update:
                version, where, _ = self.update
                self.say_on_screen(
                    f"VERSION {version} IS READY (FROM {where}). CLICK UPDATE AGAIN", 3600)
            else:
                self.say_on_screen(f"YOU HAVE THE NEWEST VERSION ({updater.current()})")
        except Exception as error:
            self.say_on_screen(str(error).upper()[:140], 15)
        self.updating = False

    def install_update(self):
        self.say_on_screen("INSTALLING", 60)
        try:
            updater.install(self.update[2])
            subprocess.Popen([sys.executable, str(friday.HERE / "friday_app.py"), "--updated"],
                             cwd=friday.HERE)
            self.quit()
        except Exception as error:
            self.say_on_screen(f"UPDATE FAILED, NOTHING CHANGED: {error}".upper()[:140], 20)
        self.update = None
        self.updating = False

    def stop_talking(self):
        self.screen.stop.set()

    def press(self, event):
        self.canvas.focus_force()  # so Esc works
        self.grab = (event.x_root, event.y_root, self.root.winfo_x(), self.root.winfo_y())
        self.moved = False

    def drag(self, event):
        x0, y0, wx, wy = self.grab
        dx, dy = event.x_root - x0, event.y_root - y0
        if self.full or (not self.moved and abs(dx) + abs(dy) < 6):
            return
        self.moved = True
        self.came_by_itself = False
        if not self.small:
            self.place = (wx + dx, wy + dy)
        self.root.geometry(f"+{wx + dx}+{wy + dy}")

    def release(self, event):
        if self.moved:
            return
        for item, action in self.buttons.values():
            x1, y1, x2, y2 = self.canvas.bbox(item)
            pad = self.px(8)
            if x1 - pad <= event.x <= x2 + pad and y1 - pad <= event.y <= y2 + pad:
                action()
                return
        if self.oy <= event.y <= self.oy + self.light.size:
            self.light_clicked()

    def light_clicked(self):
        state = self.screen.state
        if state == "speaking":
            self.stop_talking()
        elif state in ("listening", "followup"):
            self.screen.enough.set()
        elif state == "idle":
            self.screen.talk.set()
        elif state == "muted":
            self.toggle_mic()
        elif state == "error":
            self.screen.reply = ""
            self.start_worker()

    # ------------------------------------------------------------- animation

    def status_text(self):
        if time.monotonic() < self.notice[1]:
            return self.notice[0]
        wake = self.cfg["wake_words"][0].upper()
        return {
            "starting": "STARTING UP",
            "idle": f'SAY "{wake}" OR CLICK THE LIGHT',
            "listening": "LISTENING",
            "followup": "GO AHEAD, I'M LISTENING",
            "looking": "LOOKING AT YOUR SCREEN",
            "opening": "OPENING THE PAGE",
            "thinking": "THINKING",
            "speaking": "SPEAKING. CLICK THE LIGHT TO STOP",
            "muted": "MIC OFF. CLICK THE LIGHT TO TURN ON",
            "error": "SOMETHING'S WRONG. CLICK THE LIGHT TO RETRY",
        }[self.screen.state]

    @staticmethod
    def shorten(text, limit):
        return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."

    def draw_talk(self, talked):
        """Newest at the bottom, as much as fits."""
        c = self.canvas
        c.delete("talk")
        x1, y1, x2, y = self.talk_box
        if not talked:
            self.label(x1, y1, "Nothing said yet.", self.plain(10), FAINT, tags="talk")
        for i, (_, who, said) in enumerate(reversed(talked[-12:])):
            hers = who != "YOU"
            body = self.label(x1, y, self.shorten(said, 1100 if self.full else 600),
                              self.plain(11), TEXT if hers else SOFT, "sw",
                              width=x2 - x1, tags="talk")
            name_y = c.bbox(body)[1] - self.px(3)
            name = self.label(x1, name_y, who, self.code(8), FAINT, "sw", tags="talk")
            if c.bbox(name)[1] < y1 and i:
                c.delete(body)
                c.delete(name)
                break
            y = c.bbox(name)[1] - self.px(12)

    def tick(self):
        now = time.monotonic()
        screen = self.screen
        if self.visible and not (self.small or self.full or self.minimized()):
            self.place = (self.root.winfo_x(), self.root.winfo_y())  # reopen where you left her
        if screen.quit.is_set() and self.quit_at is None:
            self.quit_at = now
        if self.quit_at and (not self.worker.is_alive() or now - self.quit_at > 4):
            self.root.destroy()
            return
        if screen.quit.is_set() and self.visible:
            self.hide()
        if self.show_requested.is_set():
            self.show_requested.clear()
            if self.small and self.visible:  # swap the little card for the full window
                self.hide()
            self.show()
            self.came_by_itself = False
        if (screen.parts and not self.link and not self.link_tried
                and (friday.HERE / "phones.json").exists()):
            self.link_tried = True  # a phone is already paired, so let it connect
            threading.Thread(target=self.reopen_link, daemon=True).start()
        if screen.copy_wanted:
            self.copy(screen.copy_wanted)
            screen.copy_wanted = None
        if screen.wants_attention:
            screen.wants_attention = False
            if self.cfg["popup"] and not screen.quit.is_set():
                self.show(by_itself=True)
        if screen.state not in ("idle", "starting"):
            self.quiet_since = now
        if (self.visible and self.came_by_itself
                and now - self.quiet_since > self.cfg["popup_seconds"]):
            self.put_card_away()
        if self.visible and not self.minimized():
            self.draw(min(0.1, now - self.last))
        self.last = now
        busy = screen.state in ("listening", "followup", "looking", "opening", "thinking", "speaking")
        spent = int((time.monotonic() - now) * 1000)
        wait = 150 if not self.visible else 33 if busy else 50
        self.root.after(max(5, wait - spent), self.tick)

    def draw(self, dt):
        screen, c, state = self.screen, self.canvas, self.screen.state
        goal = np.array(COLORS[state], np.float32)
        self.color += (goal - self.color) * min(1, dt * 6)
        self.loud += (screen.loudness() - self.loud) * min(1, dt * 14)
        speed = {"thinking": 1.6, "looking": 1.6, "opening": 1.6, "speaking": 0.5, "listening": 0.6, "followup": 0.6}.get(state, 0.22)
        image = self.light.frame(self.patch, self.color, self.loud, speed, dt)
        self.light_photo.configure(data=ppm(image))
        shade = "#%02x%02x%02x" % tuple(int(v) for v in self.color)

        x1, y1, x2, y2 = self.bar
        if state in ("looking", "opening", "thinking"):
            at = (time.monotonic() * 0.8) % 1.3
            a, b = max(0, at - 0.3), min(1, at)
        elif state in ("listening", "followup"):
            a, b = 0, screen.time_left()
        else:
            a, b = 0, screen.spoken() if state == "speaking" else 0
        c.coords(self.bar_fill, x1 + (x2 - x1) * a, y1, x1 + (x2 - x1) * b, y2)
        c.itemconfigure(self.bar_fill, fill=shade)

        shown = (self.status_text(), screen.reply, screen.muted.is_set())
        if shown != self.shown:
            self.shown = shown
            c.itemconfigure(self.t_status, text=shown[0])
            c.itemconfigure(self.buttons["mic"][0], text="MIC ON" if shown[2] else "MIC OFF")
            if self.t_reply:
                c.itemconfigure(self.t_reply, text=self.shorten(screen.reply, 170))
        if not self.talk_box:
            return
        talked = screen.talked
        if state == "error":
            talked = [*talked, (time.time(), "ERROR", screen.reply)]
        if talked != self.shown_talk:
            self.shown_talk = talked
            self.draw_talk(talked)
        clock = time.strftime("%I:%M %p").lstrip("0")
        if clock != self.shown_clock:
            self.shown_clock = clock
            c.itemconfigure(self.t_clock, text=clock)
            c.itemconfigure(self.t_date, text=time.strftime("%a %b %d, %Y").upper())
        hearing = state in ("idle", "listening", "followup")
        self.history = [*self.history[1:], self.loud if hearing else 0.0]
        for (left, right, bar), level in zip(self.bars, self.history):
            c.coords(bar, left, self.bar_base - 2 - level * (self.bar_tall - 2),
                     right, self.bar_base)
            c.itemconfigure(bar, fill=shade)


def offer_new_voice():
    """Once, right after an update: open the voice installer, which asks first."""
    marker = friday.HERE / "voice_offered"
    if friday.load_config()["voice_engine"] or marker.exists() or os.name != "nt":
        return
    marker.touch()
    subprocess.Popen(["cmd", "/c", str(friday.HERE / "new_voice.bat")], cwd=friday.HERE,
                     creationflags=subprocess.CREATE_NEW_CONSOLE)


def main():
    if "--updated" in sys.argv:  # give the old version time to close
        for _ in range(40):
            if not already_running():
                break
            time.sleep(0.5)
    if already_running():
        return
    if os.name == "nt":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # sharp text
        except (AttributeError, OSError):
            pass
        try:  # her own taskbar button, not Python's
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Asgardian.Friday")
        except (AttributeError, OSError):
            pass
    if sys.stdout is None:  # started without a console
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if "--updated" in sys.argv:
        offer_new_voice()
    App(friday.load_config(), hidden="--hidden" in sys.argv).root.mainloop()


if __name__ == "__main__":
    main()
