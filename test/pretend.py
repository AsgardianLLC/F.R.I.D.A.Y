"""A pretend Friday for the virtual phone: her real page, with canned hearing and answers."""
import base64, http.server, io, json, math, struct, sys, wave
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import phone_page

OUT = Path(sys.argv[2])
# The virtual phone hears silence, so the page is told that somebody spoke once.
SPEAK = """
{let once=0;phrase=()=>new Promise(ok=>{if(!once++)setTimeout(()=>ok(new Int16Array(16000)),4000);
  else setTimeout(()=>ok(null),6000)});talkingNow=()=>false;
 const note=m=>fetch('/note',{method:'POST',headers:{'X-Friday':'1'},body:m});
 const real=openMic;openMic=async()=>{await real();note('mic open, '+navigator.userAgent)};
 addEventListener('error',e=>note('ERROR '+e.message));
 const handIn=window.fridayHeard;window.fridayHeard=b=>{note('page got sound from the app: '+(b.length*3/4/32000).toFixed(1)+' s');handIn(b)}}
"""


def wav_of(pcm):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm)
    return out.getvalue()


def tone():
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(b"".join(struct.pack("<h", int(800 * math.sin(i / 8))) for i in range(8000)))
    return out.getvalue()


class H(http.server.BaseHTTPRequestHandler):
    wall = False

    def log_message(self, *_):
        pass

    def out(self, body, kind="application/json"):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/unwall":
            H.wall = False
            return self.out({})
        if path == "/wall":
            H.wall = True
            return self.out({})
        if path == "/" and H.wall:   # signed out: does Vercel's own page open inside the app?
            self.send_response(302)
            self.send_header("Location", "https://vercel.com/login")
            return self.end_headers()
        if path == "/update/version.txt":
            return self.out(b"99\n", "text/plain")
        if path == "/hello":
            return self.out({"paired": True, "wake": "Friday", "fillers": [], "wait": 8})
        if path in phone_page.FILES:
            kind, body = phone_page.FILES[path]
            body = body() if callable(body) else body
            if path == "/":
                body = body.replace("<body>", "<body data-cloud>")
            if path == "/app.js":
                body = body.replace("const talkingNow=", "let talkingNow=") + SPEAK
            return self.out(body if isinstance(body, bytes) else body.encode(), kind)
        self.send_error(404)

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        path = self.path.split("?")[0]
        if path == "/note":
            print(body.decode(), flush=True)
            return self.out({})
        if path == "/hear":
            if "reply" in self.path and len(body) != 32000:   # the page's own fake hearing is 1.0 s
                print(f"her hearing got the app's sound: {len(body) / 32000:.1f} s", flush=True)
                (OUT / f"handed_{len(body)}.wav").write_bytes(wav_of(body))
            return self.out({"command": "What am I looking at?", "done": False, "unfinished": False})
        if path == "/ask":
            asked = json.loads(body)
            print("asked with:", sorted(asked), flush=True)
            data = asked.get("photo") or asked.get("picture") or ""
            picture = base64.b64decode(data.split(",")[-1])
            print("asked:", asked.get("text"), "| kind:", asked.get("kind"), "| bytes:", len(picture), flush=True)
            if picture:
                (OUT / f"seen_{asked.get('kind')}.jpg").write_bytes(picture)
            return self.out({"answer": "I can see it, boss.", "pieces": ["I can see it, boss."]})
        if path == "/say":
            return self.out(tone(), "audio/wav")
        self.send_error(404)


http.server.ThreadingHTTPServer(("127.0.0.1", 47997), H).serve_forever()
