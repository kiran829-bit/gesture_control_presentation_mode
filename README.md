# Gesture Control – Hand se Presentation / Document control + Air Canvas

Camera ke samne haath ke ishare karo aur **PowerPoint, Word, Excel, PDF, browser** – kuch bhi control karo:
scroll, slide change, play/stop, mouse, **ungli se double-tap karke file open**, virtual keyboard se typing,
aur **colored air canvas** (red / black / yellow / blue / green) jo screen par Word/PPT ke upar bhi likh sakta hai.
Python + OpenCV + MediaPipe + PyAutoGUI.

---

## 1. Install

Python 3.9 – 3.13.

```bash
pip install -r requirements.txt
python main.py
```

* Pehli run par hand-model (~8 MB) **khud download** hota hai (`models/hand_landmarker.task`). Internet na ho to
  `https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`
  manually download karke `models/` mein rakh do.
* **Windows**: sab features chalte hain (screen overlay sirf Windows par).
* **macOS**: System Settings → Privacy & Security mein Terminal ko *Camera*, *Accessibility*, *Screen Recording* do.
* **Linux**: X11 par chalta hai. `sudo apt install xdotool xclip` (focus restore aur image paste ke liye).

Bina asli mouse/keyboard chalaye sirf dekhna ho: `python main.py --dry-run`

---

## 2. SABSE ZAROORI: document mein typing / likhna kaise kaam karega

Keys (virtual keyboard, F5, Ctrl+V) **us window mein jati hain jo active ho**. Is liye:

1. Pehle **Word/Notepad/PPT par mouse se ek baar click** karo (ya CURSOR mode mein ungli-tap se).
2. Phir KEYBOARD mode mein jao (`4` ya 🤘 ROCK sign).
3. Ab ungli se key chuno aur type karo. Screen par **"typing into: <window ka naam>"** aur **"typed: ..."** dikhta hai –
   agar "typing into" mein aapki document window nahi, to pehle us par click karo.

**Focus guard (naya):** camera window mein key dabane ya click karne se focus camera window par chala jata tha
aur keys document tak nahi pohnchti thi (yahi "cursor chalta hai par likhta nahi" ka masla tha). Ab program
aakhri asli window yaad rakhta hai aur har key / shortcut bhejne se pehle focus khud wahan wapas karta hai
(Windows aur Linux+xdotool; macOS par ek baar document par click karna kafi hai).

Key dabane ke **3 tareeqe** (koi bhi use karo):
| Tareeqa | Kaise |
|---|---|
| ☝️ **Tap** | ungli key ke upar rakho, phir hawa mein ek chhota "tap" (ungli jhuka kar seedha) |
| ⏱ **Ruko (dwell)** | ungli key par ~1 sec ruko – hari ring bharti hai, key type ho jati hai (har baar ek hi) |
| 🤏 **Pinch** | thumb + index milao |

`--no-dwell` se ruk kar type band ho jata hai.

---

## 3. Modes (6)

Mode badalna: **🤘 ROCK sign** (index + chhoti ungli khuli, baqi band) **1 sec hold** → agla mode, ya camera window mein keys `1`–`6`.

| Key | Mode | Kaam |
|---|---|---|
| 1 | **NAVIGATE** | scroll, next/prev slide, play/stop |
| 2 | **CURSOR** | mouse, click, **double-click (file open)**, drag |
| 3 | **PEN** | app ka apna pen (PPT slideshow / Word Draw tab) |
| 4 | **KEYBOARD** | virtual keyboard se text type |
| 5 | **AIR CANVAS** | camera window mein colored canvas |
| 6 | **SCREEN DRAW** | asli screen par (Word/PPT/browser ke upar) colored drawing |

### NAVIGATE
| Gesture | Kaam |
|---|---|
| 👍 / 👎 hold | Scroll up / down (smooth, dheere dheere tez) |
| ✋ khula haath left swipe | **Next** (PageDown) – right swipe = Previous |
| ☝️ index hold 0.7s | Slideshow **Play** (F5) |
| ✊ mutthi (poora haath band) hold 0.7s | Slideshow **Stop** (Esc) |

### CURSOR (mouse)
| Gesture | Kaam |
|---|---|
| ☝️ ek ungli | Mouse move (One-Euro smoothing) |
| ☝️ **1 tap** | Click |
| ☝️☝️ **2 tap (jaldi jaldi)** | **Double-click → file / folder / document open** |
| 🤏 pinch (pakde rakho) | Drag |
| ✌️ do ungli upar/neeche | Trackpad scroll |
| 3 ungliyan 0.6s | Right-click |

**Tap kaise karein:** sirf index ungli seedhi, baqi 3 band. Ungli ko hawa mein camera ki taraf ek chhote jhatke se
jhukao aur wapas seedha karo – **haath ko hilao mat** (haath hil raha ho to tap count nahi hota, taake chalte
waqt galti se click na ho). Tap ke dauran cursor wahin rehta hai jahan aap ishara kar rahe the.
Single tap ka click 0.55 sec baad hota hai (taake double-tap pehchana ja sake).

### PEN
☝️ likho | ✌️ bina likhe move | ✋ khula haath 1s = ink erase (sirf slideshow mein).
PPT slideshow mein `Ctrl+P` khud lag jata hai. Word mein pehle *Draw → Pen* select karo.

### AIR CANVAS (camera window mein, colors ke sath)
Upar ek **patti** hoti hai: **RED, BLACK, YELLOW, BLUE, GREEN, ERASER, − / + (brush), UNDO, CLEAR, SAVE, SEND**.

| Gesture | Kaam |
|---|---|
| ☝️ ek ungli | **Likho / draw** |
| ✌️ do ungli | Bina likhe move (pen utha lo) |
| Ungli patti ke button par ~0.6s ruko | Color / tool select (ring bharti hai) |
| 3 ungliyan 0.6s hold | Agla color (red → black → yellow → blue → green) |

* **ERASER**: ungli ko stroke par phiro – chhuyi hui stroke hat jati hai.
* **CLEAR** bhi **UNDO** se wapas aa jata hai.
* **SAVE** (ya `s` key): likha hua hissa PNG banke `saved_canvas/` mein.
* **SEND**: drawing clipboard par copy hoti hai aur active document mein **Ctrl+V se paste** ho jati hai
  (Word / PowerPoint / Notes … sab mein). Pehle document par click karke cursor wahan rakho.
* `b` key: background white → black → camera feed. (Yellow ink white par halki dikhti hai – black background try karo.)
* `u` undo, `c` clear (camera window ki keys).

### SCREEN DRAW (Word / PPT ke upar seedha likhna)
Wahi gestures aur patti, lekin drawing **poori screen par transparent overlay** mein hoti hai – neeche Word/PPT/browser
nazar aata hai aur mouse clicks overlay ke aar-paar neeche wali app tak jate hain.
* Sirf **Windows** par. Doosre OS par ya `--no-overlay` se yeh mode khud AIR CANVAS window par aa jata hai.
* Overlay sirf **screen par annotation** hai (document ki file mein save nahi hoti). Document mein asli cheez
  daalni ho to AIR CANVAS → **SEND** (image paste) ya KEYBOARD (text) use karo.

---

## 4. Camera window ki keys
`q`/`Esc` quit | `p` pause | `h` help | `1`–`6` mode | `s` canvas save | `b` background | `u` undo | `c` clear.
Terminal mein `Ctrl+C` bhi band karta hai.

## 5. Command-line options
```
python main.py [--camera N] [--width W --height H] [--no-mirror]
               [--mode nav|cursor|pen|keyboard|canvas|screen] [--dry-run]
               [--no-dwell] [--no-tap] [--no-overlay] [--invert-scroll]
               [--hands 1|2] [--model PATH] [--allow-any-window]
```

---

## 6. Accuracy / safety features
* **Gesture stabilizer**: last 6 frames mein se 4 same hon tabhi gesture maana jata hai.
* **Hold-to-trigger** (Play/Stop/Mode/Erase/Right-click) – ring dikhti hai, galti se action nahi hota.
* **Pointer lock**: pinch ya tap ke waqt pointer pehle ki position par lock hota hai, isliye click/key sahi jagah lagti hai.
* **Presentation-window check**: F5/Esc/erase sirf PowerPoint/Slides/Impress jaisi window mein (override: `--allow-any-window`).
* **Hand-lost grace** 0.25s: tracking ek do frame ruke to drag/stroke nahi tootta.
* **Pause** (`p`), PyAutoGUI delay hata di (smooth mouse), Windows par fine-step scroll.
* **Threaded camera**: lag jama nahi hota.

## 7. Tuning (`gesturectl/config.py`)
| Masla | Kya badlo |
|---|---|
| Tap detect nahi hota | `tap_dip_ratio` 0.75 → 0.85 (kam jhukav kafi), ungli thodi zyada jhukao |
| Tap galti se hota hai | `tap_dip_ratio` 0.65, `tap_move_max` 0.3, ya `--no-tap` |
| Double-tap nahi banta | `double_tap_window_s` 0.55 → 0.8 |
| Dwell bohat jaldi/der se | `dwell_time_s` (0.9) |
| Pinch nahi pakarta | `pinch_on` 0.33 → 0.40 |
| Scroll ulta / tez | `--invert-scroll`, `scroll_base_speed` |
| Cursor jitter / lag | `pointer_min_cutoff` kam (jitter) / zyada (lag) |
| Cursor poori screen tak nahi jata | `active_region` bara |
| Swipe trigger nahi | `swipe_min_dx` 0.26 → 0.18 |
| Mutthi / thumb detect nahi | `finger_ext_ratio` (1.10), `thumb_ext_ratio` (1.00) |
| Gesture der se confirm | `vote_needed` 4 → 3 |
| Canvas color palette | `COLORS` in `gesturectl/canvas.py` |

**Tips:** haath 40–80 cm door, poora haath frame mein, achi roshni, saada background.

## 8. Troubleshooting
* **"Typing into" mein document ka naam nahi / ??? dikhta hai** → pehle document par mouse se click karo.
* **Cursor chalta hai par type nahi hota** → KEYBOARD mode mein hover wali key **orange** honi chahiye; phir tap/ruko/pinch.
  "typed:" line badalti hai to program key bhej raha hai – tab document window ka naam check karo.
* **Click lagta hai par galat jagah** → tap karte waqt haath hilao mat; `pointer_history_s` (0.12) badhao.
* **SCREEN DRAW nahi dikhta** → Windows chahiye; console mein `screen-overlay: ON/OFF` likha hota hai.
* **Camera nahi khulta** → Zoom/Teams band karo ya `--camera 1`.

## 9. Project structure
```
gesture_control/
├── main.py, requirements.txt, README.md
├── models/                 # hand_landmarker.task auto-download
├── saved_canvas/           # SAVE/SEND ki PNGs
├── gesturectl/
│   ├── config.py           # saari settings
│   ├── camera.py           # threaded webcam
│   ├── hand_tracker.py     # MediaPipe (Tasks + purani solutions API)
│   ├── gestures.py         # gestures, stabilizer, hold, swipe, scroll, pointer lock, TapDetector
│   ├── filters.py          # One-Euro smoothing
│   ├── controller.py       # 6 modes: gestures -> actions
│   ├── keyboard_layout.py  # virtual keyboard
│   ├── canvas.py           # strokes, colors, eraser, undo, palette, export
│   ├── overlay.py          # transparent click-through screen overlay (Windows)
│   ├── clipboard.py        # image -> clipboard (paste in Word/PPT)
│   ├── input_backend.py    # PyAutoGUI / dry-run / FocusedBackend
│   ├── window_info.py      # active window title + FocusGuard
│   ├── ui.py, app.py       # overlay drawing, main loop
└── tests/                  # 187 automated tests
```
Tests: `python -m pytest tests -q`

## 10. Honest limitations
* Gestures ki thresholds generic haath/camera ke liye hain; thori tuning (section 7) lag sakti hai. Maine yeh
  code synthetic hand landmarks (rotation, scale, noise) aur mock inputs par test kiya hai – asli webcam par
  pehli run mein tap/pinch ki sensitivity check karni hogi.
* **SCREEN DRAW overlay** Windows-only hai (Tkinter transparent window).
* Hawa mein likhe harf ko khud-ba-khud typed text mein badalna (handwriting OCR) shamil nahi – text ke liye KEYBOARD mode,
  likhe hue drawing ke liye SEND (image paste) use hota hai.
* Ek waqt mein ek haath control karta hai.
* Slideshow pen ke liye PowerPoint ka `Ctrl+P` shortcut use hota hai (Google Slides mein alag).
