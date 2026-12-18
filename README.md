# F.R.I.D.A.Y

Say "Friday", ask something, and she answers out loud.

## Set up (once)

1. Install these two if you don't have them:
   - **Python 3.13, 64-bit**, from python.org
   - **Claude Code**, from claude.com/claude-code. Then open PowerShell, run `claude auth login`, and sign in with your Claude subscription.
2. Unzip this folder somewhere simple, such as `C:\Friday`.
3. Double-click `setup.bat`. It explains each package and asks before installing it, then tests the voice, the mic and Claude.

## Use

Double-click `start_friday.bat`, or the FRIDAY icon on the desktop.

| Do this | What happens |
|---|---|
| Say "Friday, how long do I boil eggs?" | She answers |
| Say "Friday" and pause, or click the light | She says "Yes, boss?" and waits for your question |
| Keep talking after she answers | You have 15 seconds to reply, with no "Friday" needed. Each reply gives you 15 more |
| Say "that's all" or "never mind", or click the light while she waits | She stops waiting until the next "Friday" |
| Click the light while she talks | She stops |
| Say "Friday, start over" | She forgets the conversation so far |
| Click another window | It goes in front of her, like any other app. She keeps listening |
| Minimize her | She waits on the taskbar and **keeps listening** |
| Click Hide, the X, or press Esc | The window goes away completely and **she keeps listening** |
| Ask "What am I looking at?" or "Friday, read this on my screen" | She takes one picture of the monitor your mouse is on, and answers |
| Click Transcript | Everything said in the last 24 hours, ready to copy |
| Say "Friday, copy that" | Her last answer is copied, ready to paste |
| Click Update | She checks for a newer version. Click it again to install, and she restarts herself |
| Click Mic off | The microphone is fully off until you turn it on |
| Click Quit, or say "Friday, shut down" | She closes completely |

When she's hidden or minimized, a small card pops up as you ask something, then goes away by itself. Click the desktop icon to bring her back yourself.

She can't hear you while she's talking, so wait for her to finish. She only works while the PC is on, awake and signed in.

To stop her starting with Windows: press Windows key + R, type `shell:startup`, press Enter, and delete the FRIDAY shortcut.

## What gets installed

| Package | Job |
|---|---|
| faster-whisper | Turns speech into text on this PC |
| sounddevice | Uses the mic and speakers |
| piper-tts | Speaks on this PC |

Each one brings its own helper packages. They all go in the `.venv` folder here.

## Privacy

- The mic is on while F.R.I.D.A.Y runs. Speech is turned into text on this PC.
- Outside a conversation, anything without "Friday" is dropped. It isn't shown, saved or sent.
- During a conversation she also sends what she hears in the seconds after each reply, so she can keep talking with you. That can include other people or a TV nearby.
- What you say with "Friday" goes to Claude as text. Your audio never does.
- Claude Code keeps its usual conversation history on this PC, in your user folder under `.claude`.
- After setup, only Claude Code goes online. With `web_search` on, it also opens the websites she looks at, straight from this PC, the way a browser would.
- Sites that need JavaScript are opened in the Edge or Chrome on this PC, out of sight, with a blank profile: none of your sign-ins or history. She only reads them.
- Clicking Update asks GitHub for the newest version. She never checks by herself.
- She only looks at your screen when you ask about it. That one picture goes to Claude with your question, so close anything private first. It isn't saved in this folder, but Claude Code keeps it in its conversation history on this PC.
- `about_me.txt` is sent to Claude with your questions, so keep private things out of it.
- F.R.I.D.A.Y ignores any Anthropic API key on the PC, so she only runs on your subscription. Her questions count toward your plan's usage limits.
- She can't open files, run commands or control the PC.

## Put her on your phone

Click **PHONE** in her window and follow the steps. It uses Tailscale, a private link between your own devices, with a free plan for personal use. Install it on this PC and your phone with the same account.

- This PC has to be on, awake and signed in, with Friday running.
- On the phone she listens only while her app is open on the screen.
- Each phone is paired once with a code. PHONE, then Unpair all phones, locks every phone out.
- Your voice goes from your phone to this PC and is turned into text here. Nothing is open to the public internet.

## Give her a more human voice

Double-click `new_voice.bat`. It explains what it installs and asks first. The voice is Saoirse, an Irish woman, from KittenTTS 2 by Stellon Labs. It's free for personal use and runs on this PC. To go back to the old voice, set `voice_engine` to `""` in `config.json`.

## Teach her about you

Open `about_me.txt` in Notepad, add what she should know, and save. She uses it from your next question on.

## Change things

Edit `config.json` in Notepad, save, and restart her.

| Setting | Meaning |
|---|---|
| `name`, `wake_words` | `name` is how it's spelled on screen; `wake_words` is what she listens for. For Jarvis: `"Jarvis"` and `["jarvis"]`. Her name has to come first in what you say ("Friday, what time is it?"), so talking about the day doesn't wake her |
| `speech_speed` | Higher is faster |
| `suit_effect` | Helmet sound, from 0 (off) to about 0.5 |
| `mic_sensitivity` | Lower it if she misses you; raise it if noise sets her off |
| `pause_seconds` | Raise it if she cuts you off |
| `whisper_model` | `small.en` hears better but is slower. Run `setup.bat` again after changing it |
| `popup`, `popup_seconds` | Whether her window pops up when you ask something, and how long it stays |
| `reply_seconds` | How long she waits for your reply. 0 means "Friday" every time |
| `forget_after_minutes` | How long a break starts a fresh conversation |
| `claude_model`, `thinking` | How smart she is: `opus` is the smartest setting here, `sonnet` is faster and uses less of your plan. `thinking` is `low`, `medium` or `high`; higher is slower |
| `web_search` | `true` lets her search the web and open websites |
| `see_screen` | `false` stops her from ever looking at your screen |
| `words_to_know` | Unusual names she should listen for, separated by commas |

## If something's wrong

If an update causes trouble, close her and copy the files from the `previous` folder back into this one.

Errors are saved in `friday.log`. What you say never is.

Double-click `setup.bat` again. It skips packages you already have and reruns the tests.

## Credits

The default voice is Jenny (Dioco), from the Jenny TTS dataset by Dioco.

## On your phone with the PC off

`cloud.py` runs her in a private Vercel project instead of on this PC. It uses the same Claude subscription and the same listening model, with Jenny's voice. Each copy of her keeps its own conversations.
