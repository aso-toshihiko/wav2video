# wav2video

**Turn a music file into a landscape, portrait or square MP4 with visuals that follow the music.**

<img width="2054" height="1512" alt="image" src="https://github.com/user-attachments/assets/81f7f048-bb0e-47ed-86c8-ea9493ba0953" />

wav2video copies the original audio stream into the MP4 **without re-encoding**.

[Watch the demos](#video-demos) · [Quick start](#quick-start) · [日本語](#日本語) · [Changelog / 更新履歴](CHANGELOG.md)

## Video demos

### Keyboard visualizer

See the bass notes, chords, and lead melody light up on a four-octave keyboard.

<a href="https://www.youtube.com/watch?v=lUKuKsNZKC0"><img src="https://i.ytimg.com/vi/lUKuKsNZKC0/maxresdefault.jpg" width="480" alt="I Love My G&L Guitar keyboard visualizer preview"></a>

<a href="https://www.youtube.com/watch?v=ZlFRkaZRXqs"><img src="https://i.ytimg.com/vi/ZlFRkaZRXqs/maxresdefault.jpg" width="480" alt="Kingyo-bachi keyboard visualizer preview"></a>

<a href="https://www.youtube.com/watch?v=Uj-Je81ZUTA"><img src="https://i.ytimg.com/vi/Uj-Je81ZUTA/maxresdefault.jpg" width="480" alt="Alive in Nijo keyboard visualizer preview"></a>

[Keyboard setup and options](#keyvideopy-bass-chords-and-melody-on-a-keyboard)

### Note-only visualizer

An eighth note swings to the beat, grows with loudness, and changes colour with the strength of the high frequencies. Use your own symbol, add a title and credit line, or choose a solid colour, image, or video for the background. Try 60 fps for smoother motion.

<a href="https://www.youtube.com/watch?v=aWpMXx8kudE"><img src="https://i.ytimg.com/vi/aWpMXx8kudE/maxresdefault.jpg" width="480" alt="Note-only visualizer demo on YouTube"></a>

[Watch on YouTube](https://youtu.be/aWpMXx8kudE) · [Note-only options](#options)

## Quick start

### In a browser

On macOS, run these in Terminal, in the folder you downloaded (for example `cd ~/wav2video`).
On Windows, see the [Windows 11 setup notes](#windows-11-setup-notes).

```
/usr/bin/python3 -m venv .venv                         # once: make an environment in this folder
.venv/bin/python -m pip install -r requirements.txt    # once: install the parts
.venv/bin/python -m streamlit run notevideo_web.py     # every time: start the browser version
```

The commands call the environment's Python directly, so there is nothing to activate and the `streamlit` command does not need to be on your `PATH`.
(Typing only `streamlit run notevideo_web.py` gives `streamlit: command not found` unless the environment is activated.)

**Avoid Python 3.9.7.** Streamlit 1.50.0 refuses to install on exactly that version
(`Could not find a version that satisfies the requirement streamlit==1.50.0`),
and the python.org installer of 3.9.7 is often what `python3` points to on older Macs.
`/usr/bin/python3` is Apple's Python (3.9.6 on the Intel Mac we tested); if the Command Line Tools are not installed,
macOS offers to install them the first time you run it. Check a Python's version with `python3 -V`.

Open the address shown in the terminal to use the browser interface. Choose a music file, adjust the settings in the sidebar
while watching the preview, press "Make video", and download the mp4.
At the top you can choose between the note-only video and the keyboard video (`keyvideo.py`, described below).
The video is made by a separate process (`notevideo_job.py`): while it works the page shows what is being made,
the elapsed time and a "Stop" button, and changing the settings does not affect the video being made.
In the browser the frame rate is 60 by default, and the keyboard video uses source separation by default
(the page tells you if Demucs is not found).
The screen is available in English and Japanese.
Your settings (and the background or font file you chose) are saved automatically in `~/.config/wav2video/`
and are used again the next time you open the page; "Reset all settings" at the bottom of the sidebar clears them.

### From the command line

```
pip install av librosa numpy pillow fonttools

python notevideo.py dry  song.m4a                      # trial: prints the analysis, writes nothing
python notevideo.py run  song.m4a --text "by Your Name" # real run: writes song_notevideo.mp4
python notevideo.py fonts                               # lists the bundled fonts
```

Running it with no arguments prints the usage (in Japanese) and does nothing.
An existing output file is never overwritten.

## Options

| Option | Meaning | Default |
|---|---|---|
| `--title "text"` | Title above the note. `""` for none | file name without extension |
| `--text "text"` | Text below the note | none |
| `--font NAME_OR_PATH` | Font: a bundled font name, or a path to a ttf / otf / ttc file | Barlow Condensed Bold |
| `--font-index N`, `--font-weight N` | Face number in a ttc; weight of a variable font | |
| `--font-size N`, `--title-size N` | Size of the bottom text / the title | 75 / 110 |
| `--text-color R,G,B`, `--title-color R,G,B` | Colours of the bottom text / the title | |
| `--outline N`, `--outline-color R,G,B` | Outline around the text, in pixels (4–8 works well). Use it when text and background colours mix at the edges after video compression, e.g. cyan text on brown turning greenish | 0 (none) / black |
| `--symbol "★"` | A character to move instead of the eighth note | eighth note |
| `--symbol-font NAME_OR_PATH` | Font for that character | Noto Sans JP Bold |
| `--note-colors "R,G,B;R,G,B;..."` | Colours from weak to strong high frequencies. One colour = no change | 4 colours |
| `--aspect RATIO` | Frame aspect ratio: `16:9` (1920 × 1080), `9:16` (1080 × 1920), or `1:1` (1080 × 1080) | 16:9 |
| `--swing DEG` | Swing angle to each side | 10 |
| `--scale-min X`, `--scale-max X` | Size when quiet / when loud | 0.70 / 1.45 |
| `--note-y N` | Vertical position of the note | |
| `--bass-pedals` | Draw a two-octave pedalboard at the bottom and light the pedal of the bass note. Nothing is lit where the pitch is unclear. The bottom text moves up a little; the analysis takes extra time | off |
| `--pedal-color R,G,B` | Colour of the lit pedal | 255,200,60 |
| `--bg R,G,B` | Background colour | |
| `--bg-image PATH` | Background image | |
| `--bg-fit fill/height/width` | Fill the frame, fit to its height, or fit to its width. Cropping is centred and any margins use the title colour. | `fill` |
| `--bg-video PATH` | Background video (scaled to fill, looped if shorter; its sound is not used) | |
| `--bg-dim X` | Darken the background image / video | |
| `--hf-lo HZ` | Lower edge of the "high frequency" band | 1000 |
| `--fps N` | Frame rate | 30 |
| `--lead-ms N` | How far the picture runs ahead of the sound | 25 |

If the chosen font lacks a character in the title or the bottom text (Japanese, symbols),
that line is drawn with Noto Sans JP Bold instead.

## keyvideo.py: bass, chords and melody on a keyboard

A second program in this repository. It uses the same parts as `notevideo.py` (background, title, text,
the swinging note, and the copy of the audio without re-encoding) and adds a four-octave keyboard:

- the left octave lights the **bass** note (yellow), with its name below,
- the next two octaves light the **notes of the harmony** (cyan), whatever octave they sound in,
  with the **chord name** below (slash chords such as `G/B` when the bass is not the root),
- with source separation, the **lead melody** is lit in red around the top octave. Its place is chosen from
  the range of the whole melody and is shifted by whole octaves only once for the song, so the red key
  always moves down when the melody moves down (its height relative to the harmony is not the real one),
- keys fade as the sound decays, and the eighth note swings in front of the keyboard (or behind it, with `--note-behind`),
- the keyboard is drawn tilted away from you, for a sense of depth.

In the browser version, the progress bar also moves while Demucs separates the song.
The bass and chord labels use the estimated key of the whole song and the current chord.
For example, in F major they can show `B♭` and `D7/F♯` in the same video.

[Watch the keyboard demo](#keyboard-visualizer).

```
pip install av librosa numpy pillow fonttools

python keyvideo.py dry song.wav                          # trial: prints sections, bass and chords, writes nothing
python keyvideo.py run song.wav --text "by Your Name"    # real run: writes song_keyvideo.mp4
```

Better results, much slower: separate the song into vocals, bass, drums and the rest first, using
[Demucs](https://github.com/adefossez/demucs) (MIT licence; the model is downloaded by Demucs on first use).

```
python3 -m venv ~/demucs-env                              # a separate environment for Demucs (PyTorch)
~/demucs-env/bin/pip install -r requirements-keys.txt

python keyvideo.py run song.wav --separate --demucs-python ~/demucs-env/bin/python
                                                         # separates, then reads bass / harmony / melody from the parts
python keyvideo.py run song.wav --stems DIR              # uses parts you already have (bass.wav, other.wav, vocals.wav)
```

Demucs is kept in its own environment because PyTorch does not always install next to the other packages
(with Python 3.15 it failed to build). The versions in `requirements-keys.txt` were used with Python 3.9.

| Option | Meaning | Default |
|---|---|---|
| `--separate` | Run Demucs first. The melody (red) is shown only with separated parts | off |
| `--stems DIR` | Folder with `bass.wav`, `other.wav` and (optional) `vocals.wav` | |
| `--model NAME` | Demucs model. `htdemucs` is about four times faster but separates the bass less well | `htdemucs_ft` |
| `--demucs-python PATH` | Python that has Demucs installed, if it lives in another environment | the Python running this program |
| `--keep-stems DIR` | Put the separated parts in this folder (when you want to choose the place yourself) | |
| `--no-cache` | Do not save or reuse separated parts and analysis results | |
| `--note-behind` | Put the swinging note behind the keyboard instead of in front of it | in front |

`--title`, `--text`, `--font`, `--font-size`, `--title-size`, `--text-color`, `--title-color`, `--note-colors`,
`--bg`, `--bg-image`, `--bg-fit`, `--bg-dim`, `--fps` and `--lead-ms` work as in `notevideo.py`.
The text under the keyboard is white on a dark background and black on a light one.

**Saving and reusing.** The parts separated by `--separate` and the result of the analysis are saved in
`~/.cache/wav2video/` and reused the next time you give the same song, so making the video again with other
colours or text skips the separation and the analysis. A song is recognised by its content, not by its name or
location. The browser version uses the same store. Delete that folder when you no longer need it
(each separated song takes roughly 100 MB); set `WAV2VIDEO_CACHE` to put it somewhere else.

<details>
<summary>How the music analysis works, with limitations and timings</summary>

How it reads the music, in short: it finds the beat, removes the kick drum, follows the bass as a single
pitch, finds repeated sections (three bars or longer, the chorus first) and averages them, and then, for
every half bar, picks the sounding pitch classes and the chord that explains them best together with
the overtones of the bass.

Both modes look for repeated passages using pitch classes on a fixed time grid before estimating tempo.
When both passages support a bar-length candidate, it narrows the search for a beat period under a four-beat bar
assumption. Both modes select a peak in the full waveform autocorrelation (60–180 BPM). The selected tempo guides beat tracking. Keyboard mode shows the tempo before source
separation, then uses the same beat times for the eighth note and chord analysis.

The bass is followed down to 29 Hz. It used to stop at 40 Hz, the lowest string of a four-string bass, and the
pitch tracker then read a lower note as the lowest pitch it was allowed to give: a D1 (36.7 Hz) came out as D#, and
the low D#1 (38.9 Hz) of a bass tuned down a semitone was lost.

With separated parts (`--separate` or `--stems`) it works differently: it looks for passages of 3 to 16 whole
bars that repeat at least three times (a passage starting in the first bar is not used, since intros rarely
repeat), lines the repeats up, averages the separated bass, accompaniment and vocals as waveforms, and reads
the bass, chords and melody from the averaged sound. The bass shown under a chord is the bass that was heard;
it is no longer held at the previous note while the chord seems unchanged.

Limits you should know:

- **The chords are estimates and can be wrong.** No reference chords were available for the songs it was
  tried on, so its accuracy on real music has not been measured.
- Chord types are major, minor, m7, M7 and 7. A seventh is shown only when the seventh sounds stronger
  than the third and the fifth, so most seventh chords appear as triads. add9, sus4 and others never appear.
- Source separation can fail. On one 1965 recording the bass part was silent for a third of the song
  (the bass had gone into "other"); on two recent recordings it separated well. If the result looks worse
  with `--separate`, try without it.
- Averaging the repeats helps when the repeats are played the same way, and hurts when they are not. In one song
  the bass of the chorus was read correctly only after averaging; in another, where one four-bar passage repeats
  ten times, the averaged accompaniment and vocals had only a tenth of their original power (they cancelled each
  other out) and the melody was found less often (in 18% of the song instead of 32%).
- The bars are assumed to start where the half-bar grid starts. This was right for the one song where it was
  checked by ear, but it is not checked otherwise.
- The beat check was tried on three songs: it corrected the one with the wrong beat and left the other two
  unchanged. Songs in 3/4 or with tempo changes have not been tried.
- Time on an 8-core Intel Mac for a 173-second song: separation 4.5 minutes (`htdemucs_ft`),
  analysis and rendering about 10 minutes.

</details>

## Audio formats

The audio stream is copied, not converted. After writing, the program compares the md5 of the
audio data in the source and in the mp4 and reports the result.

Checked with 10-second test files: Opus (mka), mp3, FLAC, AAC (m4a), AAC (ADTS .aac),
Vorbis (ogg), and 16 / 24 bit wav all produced an mp4 with identical audio data.
Whether each video site accepts every one of these codecs inside an mp4 has not been checked.

## Colour

The video is converted with the Rec.709 matrix (limited range) and the mp4 is tagged as Rec.709,
so players and video sites show the colours you specified.

## Speed

On an 8-core Intel Mac, a 228-second song at 60 fps (plain background, eighth note) took about 3 minutes.
A video background is several times slower.

## Tested environment

- **macOS (Apple silicon)** — verified on a MacBook Air (M2).
- **macOS (Intel)** — verified with Python 3.9, Streamlit 1.50.0, PyAV 15.1.0, librosa 0.11.0, NumPy 2.0.2, and Pillow 11.3.0.
- **Windows 11** — verified. See the [Windows 11 setup notes](#windows-11-setup-notes).

### Windows 11 setup notes

**Python version.** Install Python 3.11 or 3.12 from [python.org](https://www.python.org/downloads/windows/). The commands below use 3.12. The Intel Mac test used Python 3.9. The app also ran on Windows 11 and macOS on a MacBook Air M2. The pinned Demucs dependency [`torch==2.2.2`](https://pypi.org/project/torch/2.2.2/#files) has no Windows wheels for Python 3.13 or later. On a MacBook with Python 3.15, `sphn` failed to build.

**Location and updates.** Keep the repository and virtual environments outside Dropbox, for example in `$env:USERPROFILE\wav2video`. If sync locks a file, writes can fail. Virtual environments can take several hundred MB. The Demucs environment on the Mac took about 715 MB. Music files can stay in Dropbox. If you already cloned the repository, run `git pull` from the repository folder to pick up the file-in-use fix ([`2cb03b8`](https://github.com/aso-toshihiko/wav2video/commit/2cb03b8)) and the beat detection fix ([`8ccccc3`](https://github.com/aso-toshihiko/wav2video/commit/8ccccc3)).

**Use separate virtual environments for the app and Demucs.** Open PowerShell in the repository folder and run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run notevideo_web.py
```

For source separation in keyboard mode, open another PowerShell window in the same repository folder and run:

```powershell
py -3.12 -m venv "$env:USERPROFILE\demucs-env"
& "$env:USERPROFILE\demucs-env\Scripts\python.exe" -m pip install -r requirements-keys.txt
```

On Windows, use `py -3.12` in place of `python3`. The virtual environment executables are `Scripts\python.exe` and `Scripts\pip.exe` (the macOS examples use `bin/python` and `bin/pip`). In Command Prompt, the home folder is `%USERPROFILE%`. If PowerShell's execution policy blocks `Activate.ps1`, call the environment's Python directly as shown above. The browser app automatically looks for `demucs-env\Scripts\python.exe` in your home folder.

**Audio formats.** Note mode reads audio with PyAV. The standard PyAV wheel bundles FFmpeg libraries, so a separate FFmpeg install is unnecessary. Keyboard mode uses `librosa.load` for analysis. M4A and MP3 input for keyboard mode on Windows has not been tested. M4A may need FFmpeg on `PATH`, depending on your setup. Start with a WAV file.

#### NVIDIA GPU acceleration on Windows

Keep Demucs in a separate Python environment. With PowerShell open in the repository folder, run:

```powershell
py -3.12 -m venv .venv-demucs-cuda
$demucsPython = (Resolve-Path .\.venv-demucs-cuda\Scripts\python.exe).Path
& $demucsPython -m pip install torch==2.2.2 torchaudio==2.2.2 --index-url https://download.pytorch.org/whl/cu121
& $demucsPython -m pip install -r requirements-keys.txt
& $demucsPython -c "import torch; x = torch.ones((32, 32), device='cuda'); print(torch.cuda.get_device_name(0), x.device, (x @ x).sum().item())"
$demucsPython
```

The GPU check should print the name of your NVIDIA GPU, `cuda:0`, and `32768.0`. In Streamlit, enable **Use source separation** and paste the printed path into **Python that has Demucs installed**. Demucs automatically selects CUDA when available. The CUDA 12.1 build above was verified on an RTX 2080 with NVIDIA driver 610.88 using the default `htdemucs_ft` model. [PyTorch installation reference](https://pytorch.org/get-started/previous-versions/#v222)

**Separation speed and first download.** For reference, `htdemucs_ft` took about 4.5 minutes to separate a 173-second song on an 8-core Intel Mac. The first separation needs an internet connection to download the model. The default locations are:

- Demucs models: `$env:USERPROFILE\.cache\torch\hub\checkpoints\`
- Separation and analysis results: `$env:USERPROFILE\.cache\wav2video\`
- Browser settings: `$env:USERPROFILE\.config\wav2video\settings.json`

Delete the `wav2video` cache folder to rerun separation and analysis. The browser app's Stop button has not been tested on Windows.

## Fonts

The `fonts/` folder contains ten open fonts (Antonio, Archivo Narrow, Barlow Condensed,
Fira Sans Condensed, Fjalla One, IBM Plex Sans Condensed, Noto Sans JP, Oswald, Roboto Condensed,
Saira Extra Condensed), all under the SIL Open Font License. The licence texts are in `fonts/licenses/`.

## Licence

Copyright (C) 2026 Toshihiko Aso

This program is free software: you can redistribute it and/or modify it under the terms of the
GNU General Public License as published by the Free Software Foundation, either version 3 of the
License, or (at your option) any later version. See `LICENSE`.

Video encoding uses libx264 through PyAV (FFmpeg).

---

## 日本語

音楽ファイルに映像を付けて mp4 を作ります。画面比率は横長 16:9（既定）、縦長 9:16、正方形 1:1 から選べます。**音声は再エンコードしません。**
元のファイルの音声データをそのまま mp4 に書き写します。

画面では八分音符（または好きな文字）が 1 個、拍に合わせて左右に振れ、音の大きさで大きさが、
高い音の強さで色が変わります。題名、下の文字、書体、色、背景（単色・画像・映像）を選べます。

ブラウザで使う（macOS）: ターミナルで、取ってきたフォルダに移って（例 `cd ~/wav2video`）次を実行します。
Windows は下の「Windows 11 で使うとき」を見てください。

```
/usr/bin/python3 -m venv .venv                         # 最初の 1 回: このフォルダに環境を作る
.venv/bin/python -m pip install -r requirements.txt    # 最初の 1 回: 部品を入れる
.venv/bin/python -m streamlit run notevideo_web.py     # 毎回: ブラウザ版を起動する
```

環境の中の Python を直接呼ぶので、環境の有効化（activate）は要りません。
`streamlit run notevideo_web.py` とだけ打つと、環境を有効にしていない限り `streamlit: command not found` になります。

**Python 3.9.7 は使わないでください。** Streamlit 1.50.0 はこの版にだけ入りません
（`Could not find a version that satisfies the requirement streamlit==1.50.0` と出ます）。
少し前の Mac では、python.org から入れた 3.9.7 が `python3` になっていることがよくあります。
`/usr/bin/python3` は Apple の Python です（試した Intel Mac では 3.9.6）。Command Line Tools が入っていなければ、
最初に実行したときに macOS が入れるかどうか尋ねてきます。版は `python3 -V` で確かめられます。

画面の設定（選んだ背景やフォントのファイルも）は `~/.config/wav2video/` に自動で保存され、次に開いたときも使われます。
左の欄のいちばん下の「設定を初期値に戻す」で消せます。

コマンドで使う:

```
python notevideo.py dry  song.m4a                      # 試し（解析結果の表示だけ。何も書かない）
python notevideo.py run  song.m4a --text "by 名前"      # 本番（song_notevideo.mp4 を書き出す）
python notevideo.py fonts                               # 同梱している書体の一覧
```

引数なしで実行すると、日本語の使い方を表示します。出力が既にあるときは上書きせずに止まります。

### keyvideo.py（ベース・和音・主旋律を鍵盤に表示）

同じ部品を使う 2 つ目のプログラムです。4 オクターブの鍵盤を画面の中央に置き、左の 1 オクターブにベース（黄）、
その右の 2 オクターブに和音の音名（水色）、いちばん上のオクターブのあたりに主旋律（赤）を光らせ、
鍵盤の下にベースの音名とコード名を出します。鍵盤は奥へ倒して描き、音符は鍵盤の前で揺れます（`--note-behind` で鍵盤の後ろ）。

[鍵盤モードの作例を見る（YouTube）](https://www.youtube.com/watch?v=Uj-Je81ZUTA)

```
python keyvideo.py dry song.wav                          # 試し（セクション・ベース・コードを表示するだけ。何も書かない）
python keyvideo.py run song.wav --text "by 名前"          # 本番（song_keyvideo.mp4 を書き出す）
python keyvideo.py run song.wav --separate --demucs-python ~/demucs-env/bin/python
                                                         # 本番。先に音源分離（Demucs）をしてから読む。時間はかかるが精度が上がる
```

`--separate` には追加の部品が要ります。別の環境に入れるのが確実です
（`python3 -m venv ~/demucs-env` のあと `~/demucs-env/bin/pip install -r requirements-keys.txt`）。主旋律（赤）は、分離したときだけ出ます。
コードは推定で、外れることがあります。7th は、7 度の音が 3 度・5 度より強いときだけ付きます。
ベース音名とコード名の ♯・♭ は、曲全体の推定調とその区間のコードに合わせます。たとえば F メジャーの曲でも `B♭` と `D7/F♯` が同じ動画に出ます。
分離したときは、小節単位で 3 回以上繰り返す部分（3〜16 小節。最初の小節に始まるものは除く）を探し、その箇所どうしで
分けたベース・伴奏・歌の波を平均してから、ベース・コード・主旋律を読みます。同じ弾き方の繰り返しでは精度が上がりますが、
弾き方が毎回違う繰り返しでは、伴奏と歌が打ち消し合って弱くなります。

分けた音と解析の結果は `~/.cache/wav2video/` に保存され、同じ曲では次から使い回します（色や文字を変えて作り直すとき、
分離と解析を飛ばせます）。要らなくなったら、このフォルダを消してください。ブラウザ版でも、画面の上で「鍵盤」を選べば同じものを作れます。

### Windows 11 で使うとき

**Python の版。** [python.org](https://www.python.org/downloads/windows/) から Python 3.11 または 3.12 を入れてください。以下は 3.12 の例です。Intel Mac で使用した Python は 3.9 です。Windows 11 と macOS（Apple シリコンの MacBook Air M2）でも動作を確認しています。Demucs 用の固定版 [`torch==2.2.2`](https://pypi.org/project/torch/2.2.2/#files) には Python 3.13 以降向けの Windows 用 wheel がありません。MacBook の Python 3.15 では `sphn` のビルドが失敗しました。

**置き場所と更新。** リポジトリと仮想環境は Dropbox の外（例 `$env:USERPROFILE\wav2video`）に置いてください。同期中にファイルがロックされると書き込みに失敗することがあります。仮想環境は数百 MB になることがあり、Mac の Demucs 環境では約 715 MB でした。曲のファイルは Dropbox 内に置けます。既にクローン済みなら、リポジトリのフォルダーで `git pull` してから使ってください。ファイル使用中エラーの対策（[`2cb03b8`](https://github.com/aso-toshihiko/wav2video/commit/2cb03b8)）と拍検出の修正（[`8ccccc3`](https://github.com/aso-toshihiko/wav2video/commit/8ccccc3)）が含まれます。

**本体と Demucs は別の仮想環境に入れます。** リポジトリのフォルダーで、PowerShell から次を実行します。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run notevideo_web.py
```

鍵盤モードで音源分離を使う場合は、別の PowerShell で同じリポジトリのフォルダーを開き、次を実行します。

```powershell
py -3.12 -m venv "$env:USERPROFILE\demucs-env"
& "$env:USERPROFILE\demucs-env\Scripts\python.exe" -m pip install -r requirements-keys.txt
```

Windows では `python3` の代わりに `py -3.12`、仮想環境の `bin/python`・`bin/pip` の代わりに `Scripts\python.exe`・`Scripts\pip.exe` を使います。`%USERPROFILE%` はコマンドプロンプトでの表記です。PowerShell の `Activate.ps1` が実行ポリシーで止まる場合も、上記のように Python を直接呼べば実行できます。ブラウザ版はホームフォルダーの `demucs-env\Scripts\python.exe` を自動で探します。

**音声形式。** 音符モードの読み込みには FFmpeg ライブラリを同梱する PyAV を使います。通常の wheel を使う場合、別途 FFmpeg を入れる必要はありません。鍵盤モードの解析には `librosa.load` を使います。Windows で鍵盤モードに m4a・mp3 を渡す動作は未確認です。m4a は環境によって FFmpeg が `PATH` にないと読み込めない場合があるため、まず WAV を使ってください。

#### Windows で NVIDIA GPU を使う

Demucs 用に別の Python 仮想環境を作ります。リポジトリのフォルダーで PowerShell を開き、次を実行してください。

```powershell
py -3.12 -m venv .venv-demucs-cuda
$demucsPython = (Resolve-Path .\.venv-demucs-cuda\Scripts\python.exe).Path
& $demucsPython -m pip install torch==2.2.2 torchaudio==2.2.2 --index-url https://download.pytorch.org/whl/cu121
& $demucsPython -m pip install -r requirements-keys.txt
& $demucsPython -c "import torch; x = torch.ones((32, 32), device='cuda'); print(torch.cuda.get_device_name(0), x.device, (x @ x).sum().item())"
$demucsPython
```

GPU 計算が成功すると、NVIDIA GPU の名前、`cuda:0`、`32768.0` が表示されます。Streamlit の「音源分離を使う」をオンにし、「Demucs を入れた Python の場所」に最後に表示されたパスを貼り付けてください。CUDA が利用できる場合は Demucs が自動で選びます。この CUDA 12.1 版は、RTX 2080 と NVIDIA ドライバー 610.88 の組み合わせで、既定モデル `htdemucs_ft` による分離を確認済みです。[PyTorch のインストール情報](https://pytorch.org/get-started/previous-versions/#v222)

**分離の速さと初回ダウンロード。** 参考として、8 コアの Intel Mac では 173 秒の曲を `htdemucs_ft` で分離するのに約 4.5 分かかりました。初回の分離にはインターネット接続が必要です。保存先の既定値は次のとおりです。

- Demucs のモデル `$env:USERPROFILE\.cache\torch\hub\checkpoints\`
- 分離・解析結果 `$env:USERPROFILE\.cache\wav2video\`
- ブラウザの設定 `$env:USERPROFILE\.config\wav2video\settings.json`

分離・解析をやり直したいときは、`wav2video` のキャッシュフォルダーを削除してください。ブラウザ版の「止める」ボタンは Windows では未確認です。
