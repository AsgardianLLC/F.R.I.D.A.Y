"""Tests for the parts that need no mic, speakers or Claude account."""
import http.client
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

import numpy as np

import eyes
import friday
import pages
import phone
import transcript
import updater

PATTERN = friday.wake_pattern(["friday"])


class Wake(unittest.TestCase):
    def test_called(self):
        for said, want in [
            ("Hey Friday, what's the time?", "what's the time?"),
            ("Hey, Friday. Tell me a joke.", "Tell me a joke."),
            ("hay friday what is 2 plus 2", "what is 2 plus 2"),
            ("Okay so, hey Friday! Shut down.", "Shut down."),
            ("Hey Friday.", ""),
            ("Friday.", ""),
            ("Friday, what's the weather?", "what's the weather?"),
            ("Friday what time is it", "what time is it"),
            ("Friday is it raining?", "is it raining?"),
            ("Um, Friday, tell me a joke", "tell me a joke"),
            ("Friday, is my site down?", "is my site down?"),
        ]:
            self.assertEqual(friday.command_after_wake(said, PATTERN), want)

    def test_not_called(self):
        for said in ["I work Friday.", "See you Friday, hey?", "Friday night we're busy",
                     "Friday is my day off", "Friday the 13th is on", "Friday's shift is long",
                     "Are you off this Friday?", "Friday at noon", "They Friday", "",
                     "Hey Fridays are great"]:
            self.assertIsNone(friday.command_after_wake(said, PATTERN))

    def test_jarvis(self):
        p = friday.wake_pattern(["jarvis"])
        self.assertEqual(friday.command_after_wake("Jarvis, hello", p), "hello")


class FakeEars:
    """Plays back a script. A number is that much silence; text is speech."""

    def __init__(self, script):
        self.script = iter(script)

    def flush(self):
        pass

    close = flush

    def next_phrase(self, timeout=None):
        said = next(self.script, "hey friday shut down" if timeout is None else None)
        return said

    def transcribe(self, audio):
        return audio


class Conversation(unittest.TestCase):
    def talk(self, script, answers=None, **settings):
        asked, spoken = [], []
        brain = mock.Mock(session=None, problem="")
        brain.login_problem.return_value = None
        answers = answers or {}

        def ask(text, followup=False, picture=None):
            asked.append((text, followup, picture) if picture else (text, followup))
            return answers.get(text, "ok")
        brain.ask.side_effect = ask
        voice = mock.Mock()
        voice.say.side_effect = spoken.append
        cfg = dict(friday.DEFAULTS, **settings)
        with mock.patch.object(friday, "Brain", return_value=brain), \
                mock.patch.object(friday, "Voice", return_value=voice), \
                mock.patch.object(friday, "Ears", return_value=FakeEars(script)), \
                mock.patch("builtins.print"):
            friday.run(cfg)
        return asked, spoken

    def test_wake_once_then_chat(self):
        asked, _ = self.talk(["hey friday hi", "how are you", "", "tell me more", None,
                              "just talking to the kids", "hey friday again"])
        self.assertEqual(asked, [("hi", False), ("how are you", True),
                                 ("tell me more", True), ("again", False)])

    def test_lets_you_finish(self):
        asked, _ = self.talk(["hey friday what about the", "pricing page", "Um...",
                              "never heard of it", None])
        self.assertEqual(asked, [("what about the pricing page", False),
                                 ("Um never heard of it", True)])
        for words in ["What time is it?", "Check my website.", "That's what I like to see."]:
            self.assertFalse(friday.UNFINISHED.search(words), words)

    def test_done_words(self):
        for words in ["That's all.", "No, that's all, thanks.", "Never mind.", "Okay, that's it."]:
            asked, _ = self.talk(["hey friday hi", words, "not for her"])
            self.assertEqual(asked, [("hi", False)], words)
        self.assertIsNone(friday.DONE.match("that's all I know about it, what else?"))

    def test_background_talk_is_ignored(self):
        asked, spoken = self.talk(["hey friday hi", "boys dinner", "more chatter"],
                                  {"boys dinner": "[ignore]"})
        self.assertEqual(len(asked), 2)
        self.assertNotIn("[ignore]", spoken)

    def test_looks_when_asked(self):
        with mock.patch.object(eyes, "look", return_value=b"png") as look:
            asked, _ = self.talk(["hey friday what am I looking at", None,
                                  "friday which one is cheaper"],
                                 {"which one is cheaper": "[look]"})
        self.assertEqual(asked, [("what am I looking at", False, b"png"),
                                 ("which one is cheaper", False),
                                 ("Here's my screen. which one is cheaper", False, b"png")])
        with mock.patch.object(eyes, "look") as look:
            self.talk(["friday what am I looking at"], see_screen=False)
        look.assert_not_called()

    def test_opens_pages(self):
        with mock.patch.object(pages, "read", return_value=("PAGE WORDS", None)) as read:
            asked, spoken = self.talk(["friday what does my site say"],
                                      {"what does my site say": "[open https://a.com/x]"},
                                      web_search=True)
        read.assert_called_once_with("https://a.com/x")
        self.assertIn("PAGE WORDS", asked[1][0])
        self.assertIn("ok", spoken)
        with mock.patch.object(pages, "read") as read:
            _, spoken = self.talk(["friday hi"], {"hi": "[open https://a.com]"})
        read.assert_not_called()
        self.assertFalse(any("[open" in line for line in spoken))

    def test_screen_problem_is_spoken(self):
        with mock.patch.object(eyes, "look", side_effect=OSError("no")):
            _, spoken = self.talk(["friday what am I looking at"])
        self.assertTrue(any("couldn't get a look" in line for line in spoken))

    def test_turned_off(self):
        asked, _ = self.talk(["hey friday hi", "how are you"], reply_seconds=0)
        self.assertEqual(asked, [("hi", False)])


class Listening(unittest.TestCase):
    def feed(self, seg, level, seconds):
        rng = np.random.default_rng(1)
        found = []
        for _ in range(int(seconds * friday.RATE / friday.BLOCK)):
            out = seg.feed(rng.normal(0, level, friday.BLOCK).astype(np.float32))
            if out is not None:
                found.append(out)
        return found

    def test_one_phrase(self):
        seg = friday.Segmenter()
        self.assertEqual(self.feed(seg, 0.002, 2), [])
        self.assertEqual(self.feed(seg, 0.05, 1.5), [])
        found = self.feed(seg, 0.002, 1.5)
        self.assertEqual(len(found), 1)
        self.assertGreater(len(found[0]) / friday.RATE, 1.5)

    def test_pause_does_not_split(self):
        seg = friday.Segmenter()
        self.feed(seg, 0.05, 1)
        self.assertEqual(self.feed(seg, 0.002, 0.5), [])
        self.feed(seg, 0.05, 1)
        self.assertEqual(len(self.feed(seg, 0.002, 1.5)), 1)

    def test_click_ignored(self):
        seg = friday.Segmenter()
        self.feed(seg, 0.05, 0.09)
        self.assertEqual(self.feed(seg, 0.002, 2), [])

    def test_steady_noise_is_learned(self):
        seg = friday.Segmenter()
        self.feed(seg, 0.02, 26)
        self.assertGreater(seg.threshold, 0.02)
        self.assertEqual(self.feed(seg, 0.02, 30), [])


class Speaking(unittest.TestCase):
    def test_markup(self):
        self.assertEqual(
            friday.speakable("## Hi\n- **Bold** [site](https://a.b)\n1. `x`"),
            "Hi Bold site x")

    def test_name_is_said_as_a_word(self):
        for text, want in [
            ("F.R.I.D.A.Y. here.", "Friday here."),
            ("This is F.R.I.D.A.Y. Can you hear me?", "This is Friday. Can you hear me?"),
            ("I'm F.R.I.D.A.Y.", "I'm Friday."),
            ("F.R.I.D.A.Y here, boss", "Friday here, boss"),
            ("F.R.I.D.A.Y.'s fine in the U.S. too", "Friday's fine in the U.S. too"),
        ]:
            self.assertEqual(friday.speakable(text, "F.R.I.D.A.Y"), want)

    def test_tidy_fixes_names_and_drops_loops(self):
        for heard, want in (
                ("What's on AsGuardian app?", "What's on Asgardian app?"),
                ("Look at as guardianapp.com", "Look at Asgardianapp.com"),
                ("He acts as guardian of the house", "He acts as guardian of the house"),
                ("Find Rob Fig Games", "Find RobFigGames"),
                ("Aesir, Aesir, Aesir, Aesir", ""), ("No, no, no.", "No, no, no."),
                ("Thank you for watching.", ""), ("We'll see you in the next video.", ""),
                ("Oh, oh, oh.", ""), ("You", ""), ("Thank you.", "Thank you."),
                ("You there?", "You there?"), ("Oh, what time is it?", "Oh, what time is it?"),
                ("Ask Aesir about it", "Ask Aesir about it")):
            self.assertEqual(friday.tidy(heard), want)

    def test_effect(self):
        audio = np.random.default_rng(0).uniform(-1, 1, 22050).astype(np.float32)
        out = friday.suit_effect(audio, 22050, 0.2)
        self.assertEqual(out.shape, audio.shape)
        self.assertLessEqual(np.abs(out).max(), 0.951)
        self.assertIs(friday.suit_effect(audio, 22050, 0), audio)


@unittest.skipIf(os.name == "nt", "uses a Unix stand-in for Claude")
class BrainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        here = mock.patch.object(friday, "HERE", Path(self.tmp.name))
        here.start()
        self.addCleanup(here.stop)

    def brain(self, body):
        fake = Path(self.tmp.name) / "claude"
        fake.write_text(f"#!{sys.executable}\nimport sys, os, json\n{body}\n")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        return friday.Brain(dict(friday.DEFAULTS), str(fake))

    def test_conversation_and_no_key(self):
        brain = self.brain(
            "json.dump({'session_id': 's1', 'result': json.dumps("
            "{'args': sys.argv[1:], 'said': sys.stdin.read(),"
            " 'key': os.environ.get('ANTHROPIC_API_KEY')})}, sys.stdout)")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "fake"}):
            first = json.loads(brain.ask('what\'s 5 & 6 "quoted" %PATH%?'))
            second = json.loads(brain.ask("and then?"))
        self.assertIsNone(first["key"])
        self.assertIn('5 & 6 "quoted" %PATH%', first["said"])
        self.assertNotIn("--bare", first["args"])
        self.assertNotIn("--resume", first["args"])
        self.assertEqual(second["args"][-2:], ["--resume", "s1"])

    def test_picture_is_sent(self):
        brain = self.brain(
            "m = json.loads(sys.stdin.read())['message']['content']\n"
            "print(json.dumps({'type': 'system'}))\n"
            "print(json.dumps({'type': 'result', 'session_id': 's', 'result': "
            "m[0]['source']['data'] + m[1]['text'][-4:]}))")
        self.assertEqual(brain.ask("look", picture=b"png"), "cG5nlook")

    def test_web_and_notes(self):
        brain = self.brain("json.dump({'result': json.dumps(sys.argv[1:])}, sys.stdout)")
        args = json.loads(brain.ask("hi"))
        self.assertEqual(args[args.index("--tools") + 1], "")
        self.assertIn("no web access", brain.prompt_file.read_text())
        brain.cfg["web_search"] = True
        (friday.HERE / "about_me.txt").write_text("- I own Asgardian")
        args = json.loads(brain.ask("hi"))
        self.assertEqual(args[args.index("--tools") + 1], "WebSearch,WebFetch")
        prompt = brain.prompt_file.read_text()
        self.assertIn("I own Asgardian", prompt)
        self.assertIn("open web pages", prompt)
        self.assertIn("Your replies are read out loud", prompt)

    def test_failure_is_spoken(self):
        brain = self.brain("sys.stderr.write('limit reached'); sys.exit(1)")
        self.assertIn("couldn't", brain.ask("hi"))
        self.assertIsNone(brain.session)

    def test_lighter_model_steps_in(self):
        brain = self.brain(
            "m = sys.argv[sys.argv.index('--model') + 1]\n"
            "if m == 'opus': sys.exit('not available')\n"
            "json.dump({'result': m}, sys.stdout)")
        self.assertEqual(brain.ask("hi"), "sonnet")

    def test_says_something_when_slow(self):
        slow = mock.Mock()
        slow.ask.side_effect = lambda *a, **k: friday.time.sleep(0.1) or "answer"
        said = []
        self.assertEqual(friday.ask_aloud(slow, said.append, "q", False, 0.01), "answer")
        self.assertEqual(len(said), 1)
        self.assertEqual(friday.ask_aloud(slow, said.append, "q", False, 5), "answer")
        self.assertEqual(len(said), 1)

    def test_login(self):
        for status, ok in [({"loggedIn": True, "authMethod": "claude.ai"}, True),
                           ({"loggedIn": True, "authMethod": "api_key"}, False),
                           ({"loggedIn": False}, False)]:
            brain = self.brain(f"print(json.dumps({status!r}))")
            self.assertEqual(brain.login_problem() is None, ok)


class Transcript(unittest.TestCase):
    def test_saved_conversations(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "projects" / "C--FRIDAY-brain"
            folder.mkdir(parents=True)
            stamp = "[Thursday, December 17, 2026, 11:47 PM]"
            now = friday.datetime.datetime.now(friday.datetime.timezone.utc)

            def line(i, kind, text, **more):
                when = (now + friday.datetime.timedelta(seconds=i - 600)).isoformat()
                return json.dumps({"type": kind, "timestamp": when, "message": {"content": text},
                                   "cwd": str(transcript.HERE / "brain"), **more})

            part = lambda t: [{"type": "text", "text": t}]
            (folder / "a.jsonl").write_text("\n".join([
                "not json", line(1, "user", f"{stamp}\r\ncheck my site"),
                line(2, "assistant", part("Let me look.")),
                line(3, "user", [{"type": "tool_result", "content": "junk"}]),
                line(4, "assistant", part("[open https://a.com]")),
                line(5, "user", f"{stamp}\r\nHere is https://a.com as\r\nLOTS\r\n\r\n"
                                "Now answer what I asked: check my site"),
                line(6, "assistant", part("Two problems. One, ...")),
                line(7, "user", f"{stamp} (follow-up)\r\nboys, dinner"),
                line(8, "assistant", part("[ignore]")),
                line(9, "user", [{"type": "image"}, *part(f"{stamp}\nHere's my screen. and this?")]),
                line(10, "assistant", part("That's fine.")),
            ]), encoding="utf-8")
            (folder / "b.jsonl").write_text(line(1, "user", f"{stamp}\nnope", cwd="/else"))
            with mock.patch.dict(os.environ, CLAUDE_CONFIG_DIR=tmp):
                saved = transcript.history()
        self.assertEqual([e[1:] for e in saved], [
            ("YOU", "check my site"), ("HER", "Two problems. One, ..."),
            ("YOU", "and this?"), ("HER", "That's fine.")])
        both = transcript.combine(saved, [(0, "F", "Thats fine"), (9e9, "YOU", "new")])
        self.assertEqual(len(both), 5)
        text = transcript.as_text(saved, "F.R.I.D.A.Y")
        self.assertIn("ME (", text)
        self.assertIn("F.R.I.D.A.Y (", text)

    def test_copy_words(self):
        for words in ["Copy that.", "copy what you said", "Please copy your last answer"]:
            self.assertTrue(friday.COPY.match(words), words)
        self.assertFalse(friday.COPY.match("copy that style for my thumbnail"))


class Pages(unittest.TestCase):
    def test_words(self):
        title, text, links = pages.to_text(
            "<html><head><title>Shop</title><style>x{}</style></head><body><script>no()</script>"
            "<h1>Big  sale</h1><p>Only <b>$17</b> a month</p><a href='/#/grade'>Grade</a>"
            "<svg><text>no</text></svg></body></html>", "https://a.com/")
        self.assertEqual((title, text), ("Shop", "Big sale\nOnly $17 a month\nGrade"))
        self.assertEqual(links, ["https://a.com/#/grade"])

    def test_only_public_sites(self):
        for bad in ["http://127.0.0.1", "http://localhost:47613", "http://192.168.1.1",
                    "file:///C:/Users", "http://10.0.0.5/x", "http://[::1]/", "https://u:p@a.com"]:
            with self.assertRaises(ValueError, msg=bad):
                pages.check(bad)


class Eyes(unittest.TestCase):
    def test_png_round_trip(self):
        image = np.random.default_rng(0).integers(0, 255, (30, 50, 3), np.uint8)
        data = eyes.png(image)
        rows = zlib.decompress(data[data.index(b"IDAT") + 4:-16])
        rows = np.frombuffer(rows, np.uint8).reshape(30, 151)[:, 1:]
        back = np.cumsum(rows, 0, dtype=np.uint8).reshape(30, 50, 3)
        self.assertTrue((back == image).all())

    def test_big_noisy_screen_fits(self):
        image = np.random.default_rng(0).integers(0, 255, (1440, 2560, 3), np.uint8)
        self.assertLess(len(eyes.pack(image)), eyes.BIGGEST)
        self.assertEqual(eyes.shrink(image, 1280).shape, (720, 1280, 3))

    def test_when_to_look(self):
        for words in ["what am I looking at?", "what's on my screen", "can you see this",
                      "look at this and tell me", "explain what I'm looking at"]:
            self.assertTrue(friday.LOOK.search(words), words)
        for words in ["what time is it", "I'm looking at new trucks", "see you later"]:
            self.assertFalse(friday.LOOK.search(words), words)


class Phrases(unittest.TestCase):
    def test_split(self):
        text = ("Sure thing, boss. Version 3.5 costs $4.99 at example.com today! Want it? "
                + "This sentence is here to make the reply long enough to split again. " * 5)
        parts = friday.phrases(text)
        self.assertGreater(len(parts), 2)
        self.assertEqual(" ".join(parts), text.strip())
        self.assertTrue(any("3.5 costs $4.99 at example.com" in p for p in parts))
        self.assertEqual(friday.phrases("No full stop"), ["No full stop"])


@unittest.skipIf(os.name == "nt", "uses a Unix stand-in for the voice")
class NaturalVoiceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        shutil.copy(Path(friday.__file__).with_name("voice_server.py"), self.home)
        (self.home / ".voice/bin").mkdir(parents=True)
        python = self.home / ".voice/bin/python"
        python.write_text(f'#!/bin/sh\nexec {sys.executable} "$@"\n')
        python.chmod(0o755)
        (self.home / "kittenml.py").write_text(
            "import numpy as np\n"
            "print('noise on the way in')\n"
            "class KittenTTS:\n"
            "    sample_rate = 24000\n"
            "    def __init__(self, name): pass\n"
            "    def generate(self, text, voice, preset=None):\n"
            "        print('more noise')\n"
            "        assert voice == 'Saoirse'\n"
            "        if 'explode' in text: raise ValueError('boom')\n"
            "        return np.ones((1, len(text) * 1600), np.float32) * 0.1\n")
        here = mock.patch.object(friday, "HERE", self.home)
        here.start()
        self.addCleanup(here.stop)
        self.voice = friday.NaturalVoice(dict(friday.DEFAULTS))
        self.addCleanup(self.voice.close)

    def test_speaks_every_word(self):
        text = "Hello there. " * 40
        total = sum(len(a) - 2880 for _, a in self.voice.speak(text.strip()))
        self.assertEqual(total, sum(map(len, friday.phrases(text))) * 1600)

    def test_common_lines_are_kept(self):
        list(self.voice.speak(friday.COMMON[0]))
        self.assertEqual(self.voice.make(friday.COMMON[0])[1], 0.0)

    def test_errors_surface(self):
        with self.assertRaisesRegex(RuntimeError, "boom"):
            self.voice.make("explode")

    def test_falls_back(self):
        v = friday.Voice.__new__(friday.Voice)
        v.cfg, v.screen, v.natural = self.voice.cfg, friday.Screen(), self.voice
        v.piper, spoken = None, []
        v.say_windows = spoken.append
        with mock.patch.dict(sys.modules, sounddevice=mock.MagicMock()), \
                mock.patch("builtins.print"):
            v.say("explode")
        self.assertEqual(spoken, ["explode"])
        self.assertIsNone(v.natural)


class Phone(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pairing = phone.Pairing(Path(tmp.name) / "phones.json")
        self.brain = mock.Mock(session="s")
        self.brain.ask.side_effect = lambda text, **k: "[ignore]" if "dinner" in text else "Four, **boss**."
        self.ears = mock.Mock()
        self.voice = mock.Mock()
        self.voice.as_wav.side_effect = lambda t: phone.to_wav(24000, np.zeros(2400))
        self.link = phone.PhoneLink(dict(friday.DEFAULTS), self.brain, self.ears, self.voice,
                                    mock.Mock(), port=0, pairing=self.pairing)
        self.addCleanup(self.link.close)
        self.port = self.link.server.server_address[1]

    def call(self, path, body=None, cookie="", **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(c.close)
        head = {"Host": "pc.tail1.ts.net", "Origin": "https://pc.tail1.ts.net", "X-Friday": "1",
                "Cookie": cookie, **{k.replace("_", "-"): v for k, v in headers.items()}}
        c.request("GET" if body is None else "POST", path, body, head)
        r = c.getresponse()
        return r.status, r.read(), r.headers

    def pair(self):
        code = self.pairing.new_code()
        status, _, headers = self.call("/pair", json.dumps({"code": code}))
        self.assertEqual(status, 200)
        for part in ("HttpOnly", "Secure", "SameSite=Strict"):
            self.assertIn(part, headers["Set-Cookie"])
        return headers["Set-Cookie"].split(";")[0]

    def test_a_photo_goes_with_the_question(self):
        token = self.pairing.pair(self.pairing.new_code())
        self.brain.ask.side_effect = None
        self.brain.ask.return_value = "A cat."
        with mock.patch.object(friday.eyes, "look") as look:
            answer = self.link.ask("What am I looking at?", False, b"\xff\xd8photo")
            look.assert_not_called()
        self.assertEqual(answer["answer"], "A cat.")
        self.assertEqual(self.brain.ask.call_args.kwargs["picture"], b"\xff\xd8photo")
        self.assertRaises(ValueError, self.link.ask, "Look", False, b"<html>")
        self.assertTrue(token)

    def test_she_can_ask_for_the_camera(self):
        self.brain.ask.side_effect = None
        self.brain.ask.return_value = "[look]"
        self.link.cfg.update(place="cloud", see_screen=False)
        self.assertEqual(self.link.ask("Is this ripe?", False), {"look": True})
        self.brain.ask.return_value = "Nearly, boss."
        self.assertEqual(self.link.ask("Is this ripe?", False, b"\xff\xd8x")["answer"],
                         "Nearly, boss.")

    def test_a_phone_screen_is_called_that(self):
        self.brain.ask.side_effect = None
        self.brain.ask.return_value = "A recipe."
        self.link.ask("What's this?", False, b"\xff\xd8x", "screen")
        self.assertIn("phone screen", self.brain.ask.call_args.args[0])

    def test_the_cloud_version_needs_its_key(self):
        import http.client

        import cloud
        with mock.patch.object(cloud.Handler, "key", "right"), \
                mock.patch.object(cloud.Link, "address", "127.0.0.1"):
            link = cloud.Link(cloud.settings(), self.brain, self.ears, self.voice,
                              friday.Screen(), port=0, pairing=self.pairing)
            port = link.server.server_address[1]
            for key, want in (("right", 200), ("wrong", 403), ("", 403), (None, 403)):
                talk = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                talk.request("GET", "/hello", headers={"X-Friday-Key": key} if key is not None else {})
                self.assertEqual(talk.getresponse().status, want)
                talk.close()
            link.close()

    def test_conversation(self):
        cookie = self.pair()
        sound = np.ones(16000, "<i2").tobytes()
        self.ears.transcribe.return_value = "I work Friday."
        self.assertIsNone(json.loads(self.call("/hear?mode=wake", sound, cookie)[1])["command"])
        self.ears.transcribe.return_value = "Friday, what's two plus two?"
        heard = json.loads(self.call("/hear?mode=wake", sound, cookie)[1])
        self.assertEqual(heard["command"], "what's two plus two?")
        status, body, _ = self.call("/ask", json.dumps({"text": heard["command"]}), cookie)
        self.assertEqual(json.loads(body), {"answer": "Four, boss.", "pieces": ["Four, boss."]})
        self.assertTrue(json.loads(self.call("/ask", '{"text":"dinner"}', cookie)[1])["ignored"])
        self.assertEqual(self.call("/say", '{"text":"Hi"}', cookie)[1][:4], b"RIFF")

    def test_strangers_are_kept_out(self):
        for path in ("/ask", "/hear", "/say"):
            self.assertEqual(self.call(path, "{}")[0], 401)
            self.assertEqual(self.call(path, "{}", "friday=guess")[0], 401)
        cookie = self.pair()
        ask = '{"text":"hi"}'
        self.assertEqual(self.call("/ask", ask, cookie, Origin="https://evil.com")[0], 403)
        self.assertEqual(self.call("/ask", ask, cookie, Host="evil.com",
                                   Origin="https://evil.com")[0], 403)
        self.assertEqual(self.call("/ask", ask, cookie, X_Friday="0")[0], 403)
        self.assertEqual(self.call("/", Host="evil.com")[0], 403)
        self.assertEqual(self.call("/config.json", cookie=cookie)[0], 404)
        self.assertEqual(self.call("/../friday.py", cookie=cookie)[0], 404)
        self.brain.ask.assert_not_called()
        self.pairing.forget_all()
        self.assertEqual(self.call("/ask", ask, cookie)[0], 401)

    def test_codes(self):
        code = self.pairing.new_code()
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            self.assertIsNone(self.pairing.pair(wrong))
        self.assertIsNone(self.pairing.pair(code))  # used up its tries
        code = self.pairing.new_code()
        token = self.pairing.pair(code)
        self.assertIsNone(self.pairing.pair(code))  # works once
        self.assertNotIn(token, self.pairing.path.read_text())  # only a fingerprint is kept
        self.assertTrue(phone.Pairing(self.pairing.path).knows(token))
        self.pairing.new_code()
        self.pairing.ends = 0
        self.assertIsNone(self.pairing.pair(self.pairing.code))

    def test_tailscale_steps(self):
        running = json.dumps({"BackendState": "Running", "Self": {"DNSName": "pc.t.ts.net."}})
        with mock.patch.object(phone, "tailscale", return_value=None):
            self.assertEqual(phone.connect()[0], "missing")
        for answers, want in [
            ([(0, '{"BackendState":"NeedsLogin"}')], ("signed_out", "")),
            ([(0, running), (0, "")], ("ready", "https://pc.t.ts.net")),
            ([(0, running), (1, "visit:\n https://login.tailscale.com/f/serve?node=x\n")],
             ("allow", "https://login.tailscale.com/f/serve?node=x")),
        ]:
            with mock.patch.object(phone, "tailscale", return_value="t"), \
                    mock.patch.object(phone, "call", side_effect=answers):
                self.assertEqual(phone.connect(), want)


class Updates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home, self.down = Path(tmp.name) / "home", Path(tmp.name) / "down"
        self.home.mkdir()
        self.down.mkdir()
        (self.home / "version.txt").write_text("7")
        (self.home / "friday.py").write_text("old = 1")
        (self.home / "about_me.txt").write_text("mine")
        (self.home / "config.json").write_text('{"call_me": "chief"}')
        here = mock.patch.object(updater, "HERE", self.home)
        here.start()
        self.addCleanup(here.stop)
        now = mock.patch.object(updater, "current", lambda: 7)
        now.start()
        self.addCleanup(now.stop)

    def zip(self, version, **extra):
        files = {"friday.py": "new = 1", "friday_app.py": "", "updater.py": "",
                 "version.txt": str(version), "about_me.txt": "theirs",
                 "config.json": '{"call_me": "boss", "added": 1}', **extra}
        path = self.down / f"FRIDAY{version}.zip"
        with zipfile.ZipFile(path, "w") as z:
            for name, text in files.items():
                z.writestr(name if "/" in name else f"FRIDAY/{name}", text)
        return path

    def test_newest_download_wins(self):
        for v in (6, 8, 9):
            self.zip(v)
        (self.down / "FRIDAY10.zip").write_text("not a zip")
        self.assertEqual(updater.from_downloads(self.down)["version.txt"], b"9")

    def test_nothing_newer(self):
        self.zip(7)
        self.assertIsNone(updater.from_downloads(self.down))

    def test_install_keeps_your_things(self):
        files = updater.read_zip(self.zip(8).read_bytes())
        updater.install(files, self.home)
        self.assertEqual((self.home / "friday.py").read_text(), "new = 1")
        self.assertEqual((self.home / "about_me.txt").read_text(), "mine")
        self.assertEqual(json.loads((self.home / "config.json").read_text()),
                         {"call_me": "chief", "added": 1})
        self.assertEqual((self.home / "previous" / "friday.py").read_text(), "old = 1")

    def test_bad_updates_refused(self):
        with self.assertRaises(SyntaxError):
            updater.read_zip(self.zip(8, **{"friday.py": "def ("}).read_bytes())
        files = updater.read_zip(self.zip(8, **{"../evil.py": "x", "FRIDAY/run.exe": "x"})
                                 .read_bytes())
        self.assertFalse({"evil.py", "run.exe"} & set(files))

    def test_github(self):
        good = self.zip(8).read_bytes()
        with mock.patch.object(updater, "download", side_effect=[b"8", good]):
            self.assertEqual(updater.find({"update_from": "a/b"})[:2], (8, "GITHUB"))
        with mock.patch.object(updater, "download", side_effect=[b"7", b"7"]), \
                mock.patch.object(updater, "from_downloads", return_value=None):
            self.assertIsNone(updater.find({"update_from": "a/b"}))


if __name__ == "__main__":
    unittest.main()


class Remembering(unittest.TestCase):
    def setUp(self):
        import tempfile, types
        self.dir = tempfile.mkdtemp()
        self.asked = []

        def run(cmd, text, timeout=0):
            self.asked.append(text)
            reply = {"result": json.dumps(self.answer)}
            return types.SimpleNamespace(returncode=0, stdout=json.dumps(reply), stderr="")
        self.run = run
        self.mem = friday.Memory(self.dir, "claude", run)

    def test_writes_down_and_remembers(self):
        self.answer = {"summary": "Rob said his birthday is December 22.",
                       "add": ["The user's birthday is December 22."], "remove": []}
        self.mem.note("my birthday is December 22nd", "Happy early birthday, boss.")
        self.assertFalse(self.mem.write_down())          # not quiet long enough yet
        self.assertTrue(self.mem.write_down(force=True))
        self.assertIn("my birthday is December 22nd", self.asked[0])
        prompt = self.mem.for_prompt()
        self.assertIn("birthday is December 22", prompt)
        self.assertIn("Rob said his birthday", prompt)

    def test_forgets_and_corrects(self):
        self.answer = {"summary": "", "add": ["The user likes tea.", "The user has a dog."]}
        self.mem.note("I like tea and I have a dog", "Nice.")
        self.mem.write_down(force=True)
        self.answer = {"summary": "", "add": ["The user likes coffee."], "remove": [1]}
        self.mem.note("actually I like coffee, not tea", "Got it.")
        self.mem.write_down(force=True)
        self.assertEqual(self.mem.facts(), ["The user has a dog.", "The user likes coffee."])
        self.assertIn("1. The user likes tea.", self.asked[1])
        self.assertEqual(self.mem.chats(), [])            # small talk leaves no summary

    def test_survives_a_restart(self):
        self.mem.note("remember my son Sam's recital is Friday", "I will.")
        again = friday.Memory(self.dir, "claude", self.run)
        self.answer = {"summary": "Sam's recital is Friday.", "add": []}
        self.assertTrue(again.write_down())               # left over, so due straight away
        self.assertIn("Sam's recital", again.for_prompt())

    def test_skips_noise_and_keeps_talk_if_claude_fails(self):
        self.mem.note("blah", "[ignore]")
        self.assertFalse(self.mem.talk)
        self.mem.note("hello", "Hi.")
        self.mem.run = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline"))
        self.assertFalse(self.mem.write_down(force=True))
        self.assertEqual(len(self.mem.talk), 1)
