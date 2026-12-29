#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
keyvideo: 音楽ファイルから、ベース・和音・主旋律を鍵盤に表示する mp4 を作る。音声は再エンコードしない。

画面: 4 オクターブの鍵盤を中央に置く。左の 1 オクターブがベース（黄）、その右の 2 オクターブが和音（水色）、
      いちばん右の 1 オクターブのあたりが主旋律（赤）。
      鍵盤の下に、ベースの音名とコード名（ベースが根音と違えば G/B のような分数コード）を出す。
      鍵の明るさは音の強さに合わせて変わり、音が消えるにつれて暗くなる。鍵盤の下の文字も、鍵に合わせて薄くなる。
      動画の最後は、鍵の光と文字を消して終わる。音符は鍵盤の前で拍に合わせて揺れる（--note-behind で鍵盤の後ろ）。
      鍵盤は、右端と上の辺（鍵の奥）が遠くなるように、奥へ倒して描く。

使い方:
  python keyvideo.py dry <入力> [オプション]               試し（解析の結果を表示するだけ。何も書かない）
  python keyvideo.py run <入力> [<出力.mp4>] [オプション]   本番（mp4 を書き出す）

  出力を省くと、入力と同じフォルダに <入力の名前>_keyvideo.mp4 を作る。既にあるときは上書きせずに止まる。

主なオプション:
  --separate            音源分離（Demucs）で歌・ベース・ドラム・伴奏に分けてから読む。精度が上がるが、時間がかかる
                        （追加の部品が要る。requirements-keys.txt）。主旋律（赤）は、分けたときだけ表示する。
  --stems <フォルダ>    既に分けてある音（bass.wav, other.wav, vocals.wav）を使う。
  --model <名前>        分離のモデル（既定 htdemucs_ft。htdemucs は速いが、ベースの分かれが劣る）。
  --demucs-python <パス>  Demucs を入れた Python（既定は、このプログラムを動かしている Python）。
  --keep-stems <フォルダ>  --separate で分けた音を、このフォルダに残す（保存場所を自分で決めたいとき）。
  --no-cache            分けた音と解析の結果を、保存も使い回しもしない。
  --note-behind         音符を鍵盤の後ろに置く（既定は鍵盤の前）。
  --title, --text, --font, --text-color, --title-color, --bg, --bg-image, --bg-fit, --bg-dim, --aspect, --fps, --lead-ms は notevideo.py と同じ。

保存と使い回し: --separate で分けた音と、解析の結果は ~/.cache/wav2video/ に保存し、同じ曲では次から使い回す
  （色や文字を変えて作り直すときに、分離と解析を飛ばせる）。曲は中身で見分けるので、場所や名前が変わってもよい。
  要らなくなったら、このフォルダを消せばよい。置き場所は、環境変数 WAV2VIDEO_CACHE で変えられる。

処理の流れ:
  1. 拍を求める。キック（低音の打撃）を引き、打楽器の成分を除いて、音の高さ別の強さを測る。
  2. ベースの高さを 1 本追う (pYIN)。高さの範囲と音色は、その曲から決める。
  3. 3 小節以上が似ている箇所を探してセクションを決め（最初にコーラス）、同じセクションの箇所の音を重ねて平均する。
     分けた音を使うときは、小節単位で 3 回以上繰り返す部分を探し、その箇所どうしで分けた音の波を平均してから読み直す。
  4. 半小節（2 拍）ごとに、鳴っている音名（オクターブに関係なく）と、いちばんよく合うコードを決める。
     コードは「構成音 + ベースの倍音」で説明し、ベースが根音でない形（分数コード）も同じ土俵で比べる。

限界: コードの推定は当たらないことがある。7th は、7 度の音が 3 度・5 度より強いときだけ付く。add9 や sus4 などは出ない。
      古い録音などで音源分離がうまくいかない曲では、--separate を付けないほうが良いことがある。
"""
from __future__ import print_function

import argparse
import hashlib
import os
import pickle
import re
import shutil
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notevideo as nv              # noqa: E402

# ---- 設定 -------------------------------------------------------------
NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
NOTE_LETTERS = "CDEFGAB"
NATURAL_PCS = (0, 2, 4, 5, 7, 9, 11)
SHARP_NAMES = ("C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B")
FLAT_NAMES = ("C", "D♭", "D", "E♭", "E", "F", "G♭", "G", "A♭", "A", "B♭", "B")
DEFAULT_NAMES = tuple(name.replace("#", "♯").replace("b", "♭") for name in NAMES)
# 長調・短調それぞれで、調号の臨時記号が少ない主音の綴りを使う。
KEY_TONICS = (("C", "D♭", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"),
              ("C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "G♯", "A", "B♭", "B"))
KEY_SCALES = ((0, 2, 4, 5, 7, 9, 11), (0, 2, 3, 5, 7, 8, 10))
# Krumhansl–Kessler の調性プロファイル（主音から半音順）。
KEY_PROFILES = ((6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88),
                (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17))
SR = 22050                # 解析用の標本化周波数
HOP = 512                 # 解析の刻み（標本数）
FMIN_MIDI = 24            # 測るいちばん低い音 (C1)
N_BINS = 96               # 測る音の数（半音刻み、8 オクターブ。C1〜B8）
UPPER_LO = 48             # 和音の判定に使ういちばん低い音 (C3)
STAY = 0.25               # 隣の区間と同じコードが続く確率（滑らかにするとき）

# コードの型（名前の後ろに付ける記号, 根音からの半音数）
KINDS = (("", (0, 4, 7)), ("m", (0, 3, 7)), ("5", (0, 7)),
         ("m7", (0, 3, 7, 10)), ("M7", (0, 4, 7, 11)), ("7", (0, 4, 7, 10)))
CHORD_DEGREES = {0: 0, 3: 2, 4: 2, 7: 4, 10: 6, 11: 6}  # 根音から音名の文字をいくつ進めるか
# ベースの倍音が、ベースの音名から何半音上の音名に、どれだけの重みで現れるか
# （2・4・8 倍 → 同じ音名、3・6 倍 → 7 半音上、5・10 倍 → 4 半音上、7 倍 → 10 半音上、9 倍 → 2 半音上）
BASS_HARM_PC = {0: 0.875, 7: 0.5, 4: 0.3, 10: 0.14, 2: 0.11}
GAMMAS = (0.0, 0.25, 0.5, 1.0)                       # 試すベースの倍音の量
ROOT_BONUS, TONE_BONUS, SIZE_PENALTY = 0.04, 0.015, 0.01     # 内部の判断用（ベースの持ち越し）の加点・減点

KICK_BAND = (35.0, 110.0)   # キックの立ち上がりを探す帯域 (Hz)
KICK_LEN_S = 0.4            # 1 打ぶんとして引く長さ（秒）
KICK_MAX_HZ = 1000.0        # これより下の周波数だけから引く
KICK_MIN_HITS = 16          # 打撃がこれより少ない曲では、何も引かない

VOCAL_BAND = (800.0, 1200.0)        # 歌の影響を下げるために弱める帯域 (Hz)
VOCAL_GAIN = 0.25                   # 弱める量（強さを何倍にするか）
Q = 2                               # 1 拍を何個に刻むか。この 1 個を「刻み」と呼ぶ
SEC_MIN, SEC_MAX = 12, 64           # セクションの長さの範囲（拍）。12 拍 = 3 小節
SEC_THR = 0.7                       # セクションの長さぶん並べて比べた似かたの平均が、これ以上なら「同じ」とする
SEC_LIMIT = 8                       # セクションの種類の上限
# 分けた音を使うとき: 小節単位で 3 回以上の繰り返しを探し、その箇所どうしで分けた音の波を平均してから読む
REP_BARS = (3, 16)                  # 繰り返しの長さの範囲（小節）
REP_MIN = 3                         # これ以上の回数の繰り返しだけを平均する
REP_OPEN_BARS = 1                   # 曲の最初の 1 小節に始まる繰り返しは使わない（イントロは繰り返さない）
AVG_SR = 44100                      # 平均した音を書くときの標本化周波数
AVG_MAXLAG_S = 0.030                # 箇所どうしの位置を合わせるときに探すずれの範囲（秒）

NOTE_ON_REL = 0.35                  # 刻みごとに、いちばん強い音名のこの割合以上の音名を「鳴っている」とする
NOTE_COVER = 0.35                   # 区間のこの割合以上の時間「鳴っている」音名だけを鍵盤に出す
NOTE_MAX = 5                        # 同時に出す和音の音名の数の上限

HIGH_LO = 60                        # 「高いレンジ」の下端 (C4)。コードの構成音の強さは、ここから上だけで測る
HIGH_PRESENT = 0.7                  # 高いレンジで、12 音名の強さの中央値のこの倍以下の音名は「無い」とする
SEVENTH_RULE = "both"               # 7 を付ける条件。"both" = 7 度が 3 度と 5 度の両方より強い、"either" = どちらかより強い
WIDE_ROOT_BONUS = 0.07              # ベースが根音のコードへの加点（近さの点数は 0〜1）
WIDE_SIZE_PENALTY = 0.03            # 4 音のコード（7th）への減点
SLASH_ODD_PENALTY = 0.04            # ベースが構成音でもなく、SLASH_OK の形でもない分数コードへの減点
SLASH_BONUS = 0.02                  # SLASH_OK の形の分数コードへの加点
THIRD_RATIO = 1.2                   # 選んだコードの 3 度が、反対側の 3 度のこの倍以上あるときだけ表示する
# よくある分数コードの形（上の和音の型 → ベースが根音から何半音上か）
#   メジャー: 3 度 (G/B)、長 2 度上 = IV/V (F/G)、短 7 度 = V/IV (A/G)、長 7 度 (C/B)
#   マイナー・m7: 短 7 度 (Am7/G)、4 度上 = IIm7/V (Bm7/E)。M7: 長 2 度上 = IVM7/V
SLASH_OK = {"": (2, 4, 10, 11), "m": (5, 10), "m7": (5, 10), "M7": (2,), "7": (), "5": ()}

BASS_FMIN = 29.0                    # 単音追跡で探すいちばん低い高さ（Hz）。5 弦ベースの B0（30.9 Hz）や、半音下げた D#1（38.9 Hz）まで入れる
BASS_CONF = 0.5                  # 高さの範囲を曲から決めるときに使う、単音追跡の確からしさの下限
BASS_RANGE_PCT, BASS_RANGE_PAD = (5, 95), 2    # 確かな追跡の高さの 5〜95 百分位に、上下 2 半音の余裕を付けた範囲だけを採る
BASS_OFF_CENTS, BASS_OFF_W = 25, 0.3           # 半音の真ん中から 25 セントより外れた瞬間は、重み 0.3 で数える
BASS_PRIOR_POW = 0.0                # その曲でよく使われる音名の優先の強さ。0 = 優先しない
BASS_HARM_OFF = (0, 12, 19, 24)     # 基音・2 倍・3 倍・4 倍音の位置（半音）
BASS_CLEAR = 0.25                   # 区間のこの割合以上を 1 つの音名が占めていれば、追跡の結果を採る。満たなければ、音色に合う音を採る
SAME_COS = 0.9                      # 前の区間と和音が「同じ」とする、12 音名の強さの似かた

BASS_COLOR = (255, 200, 60)         # ベースの鍵の色
NOTE_COLOR = (90, 225, 255)         # 和音の鍵の色
VOCAL_COLOR = (255, 70, 70)         # 主旋律の鍵の色
KB2_PITCH, KB2_WHITE_W, KB2_BLACK_W = 50, 44, 30
KB2_WHITE_H, KB2_BLACK_H = 136, 82
KB2_BODY, KB2_PANEL, KB2_WHEELS = 14, 105, 110  # 筐体の縁、操作パネル、左のホイール部分
KB2_FAR, KB2_FORE = 0.62, 0.92
KB2_BODY_COLOR, KB2_PANEL_COLOR = (45, 47, 50), (57, 59, 62)
LABEL2_SIZE, LABEL2_GAP = 64, 16    # 鍵盤の下の文字の大きさと、鍵盤とのすき間
K3_GEO = dict(P=54, WW=48, BW=32, WH=134, BH=82, FAR=0.60, FORE=0.95,   # 鍵の間隔・白い鍵の幅・黒い鍵の幅・長さ、遠近感
              TILT=0.78, TOP=0.90)  # 奥へ倒す: 鍵盤の高さをこの倍に縮め、上の辺（奥）の長さを下の辺のこの倍にする
K3_ANGLE = 12.0                     # 鍵盤の傾き（度）。右上がり、右端が奥
K3_CX, K3_CY = 960, 530             # 鍵盤の中心
K3_NOTE_Y = 540                     # 音符の中心の高さ
K3_NKEYS = 49                       # 鍵の数（4 オクターブ）。0〜11 = ベース（音名）、12〜35 = 和音の 2 オクターブ、36〜48 = 主旋律の中心
VOCAL_CENTER_KEY = 42               # 主旋律の高さの範囲の中央を、この鍵（いちばん上のオクターブの中央）の近くに置く
VOCAL_RANGE_PCT = (10, 90)          # 主旋律の高さの「範囲」とする百分位。これより外の少数の音（読み違いが多い）には合わせない
CHORD_LABEL_POS = 19.5              # コード名を置く位置（左端から白い鍵いくつぶんか）。画面の中央の音符と重ならないよう、右に寄せる
NOTE_RELEASE, BASS_RELEASE = 0.35, 0.20     # 音が弱まったあと、鍵の明るさが 1/e に落ちるまでの秒数（和音・ベース）
NOTE_ENV_FLOOR = 0.15               # その区間で拾えている音名の鍵は、音が弱い瞬間でも、この明るさは残す
VOCAL_FMIN, VOCAL_FMAX = 98.0, 1047.0       # 主旋律を追う高さの範囲 (Hz。G2〜C6)
VOCAL_CONF = 0.5                    # 主旋律の単音追跡の確からしさの下限
VOCAL_RELEASE = 0.12                # 主旋律の鍵が消えるまでの秒数
LABEL_FULL = 0.4                    # 鍵の明るさがこれ以上なら、鍵盤の下の文字を濃く出す。これより暗くなるにつれて、文字も薄くする
END_FADE_S = 1.5                    # 動画の最後のこの秒数で、鍵の光と鍵盤の下の文字を消す（最後のコマに残さない）
DEMUCS_MODEL = "htdemucs_ft"        # 音源分離のモデルの既定
DEMUCS_PASSES = {"htdemucs_ft": 4}  # 進み具合を出すとき: いくつのモデルを順に動かすか（書いていないモデルは 1）
CACHE_VERSION = "16"            # 保存した解析の結果の版。解析のしかたを変えたら上げる（古い結果を使わないように）


# ---- コードの型 --------------------------------------------------------
def templates():
    t, names = [], []
    for r in range(12):
        for kind, iv in KINDS:
            v = np.zeros(12)
            v[[(r + i) % 12 for i in iv]] = 1.0
            t.append(v / np.linalg.norm(v))
            names.append(NAMES[r] + kind)
    return np.array(t), names


ROOTS = np.repeat(np.arange(12), len(KINDS))          # 各コードの根音の音名 (0-11)
TONES = templates()[0] > 0                            # 各コードの構成音


def chroma_from(C, lo_midi):
    """C (84 x nbeat) の lo_midi より上を 12 音名にまとめる。"""
    ch = np.zeros((12, C.shape[1]))
    for b in range(max(0, lo_midi - FMIN_MIDI), N_BINS):
        ch[(b + FMIN_MIDI) % 12] += C[b]
    return ch


def decide_with_bass(ch, bass_pc, T):
    """方法 2: 上の音域の 12 音名の強さを、「コードの構成音 + ベースの倍音（量は自由）」で説明する。
    各コードの候補について、ベースの倍音の量を何通りか試し、いちばんよく合う量での近さをそのコードの点数とする。
    ベースの倍音を「引く」と、ベースが根音のとき和音の 3 度・5 度まで消えるので、引かずに「混ざっているもの」として扱う。"""
    import librosa
    x = np.log1p(10.0 * ch / (ch.max() + 1e-9))
    x = x / (np.linalg.norm(x, axis=0, keepdims=True) + 1e-9)
    nb = ch.shape[1]
    score = np.zeros((len(T), nb))
    Tb = (T > 0).astype(float)
    for j in range(nb):
        H = np.zeros(12)
        for off, w in BASS_HARM_PC.items():
            H[(bass_pc[j] + off) % 12] += w
        best = np.full(len(T), -1.0)
        for g in GAMMAS:
            M = Tb + g * H[None, :]
            M = M / np.linalg.norm(M, axis=1, keepdims=True)
            best = np.maximum(best, M.dot(x[:, j]))
        # ベースの倍音はそれだけでメジャーの和音になるので、ベースが根音のとき、和音が何であっても説明がついてしまう。
        # ほかに差がなければ、ベースが根音のコード（次いで、ベースが 3 度・5 度のコード）を優先する。
        is_root = ROOTS == bass_pc[j]
        best = best + ROOT_BONUS * is_root + TONE_BONUS * (TONES[:, bass_pc[j]] & ~is_root)
        # 同じくらい合うなら、音の少ない型を選ぶ（ベースの倍音を和音の音に数えて G/F を G7/F としないように）
        best = best - SIZE_PENALTY * (TONES.sum(axis=1) - 3)
        score[:, j] = best
    p = np.exp(20.0 * score)
    p = p / p.sum(axis=0, keepdims=True)
    trans = librosa.sequence.transition_loop(len(T), STAY)
    return librosa.sequence.viterbi(p, trans), score


# ---- 解析 --------------------------------------------------------------
def remove_kick(y, sr):
    """キック（低音の打撃）を引く。
    キックは曲の中でいちばん繰り返しの多い音なので、低い帯域の立ち上がりで打撃の位置を拾い、各打撃の前後
    KICK_LEN_S 秒の振幅スペクトルを全部の打撃で重ねて中央値を取ったものを「型」とし、打撃ごとに大きさを合わせて引く。
    回ごとに違う音（ベースや和音）は中央値で消えるので、型には入らない。毎回キックと同時に同じ高さで鳴る音は型に入り、
    一緒に引かれる。戻り値は (引いた後の音, 情報の dict)。"""
    import librosa
    nf, hop = 4096, 256
    D = librosa.stft(y, n_fft=nf, hop_length=hop)
    S = np.abs(D)
    f = librosa.fft_frequencies(sr=sr, n_fft=nf)
    low = (f >= KICK_BAND[0]) & (f <= KICK_BAND[1])
    env = np.log1p(S[low]).sum(axis=0)
    flux = np.maximum(0, np.diff(env, prepend=env[0]))
    on = librosa.onset.onset_detect(onset_envelope=flux, sr=sr, hop_length=hop, units="frames", backtrack=False,
                                    delta=0.3, wait=int(0.2 * sr / hop))
    L, pre = int(KICK_LEN_S * sr / hop), 3
    on = np.array([o for o in on if o - pre >= 0 and o - pre + L <= S.shape[1]], dtype=int)
    info = dict(hits=int(len(on)), interval=float("nan"), corr=float("nan"), left={})
    if len(on) < KICK_MIN_HITS:
        return y, info
    sub = np.where(f <= KICK_MAX_HZ)[0]
    P = np.stack([S[sub][:, o - pre:o - pre + L] for o in on])
    K = np.median(P, axis=0)
    lowsub = low[sub]
    k = K[lowsub].ravel()
    info["interval"] = float(np.median(np.diff(on)) * hop / float(sr))
    info["corr"] = float(np.median([np.corrcoef(p[lowsub].ravel(), k)[0, 1] for p in P]))
    S2 = S.copy()
    kk = float((K * K).sum()) + 1e-12
    for o in on:
        seg = S2[sub[0]:sub[-1] + 1, o - pre:o - pre + L]
        g = min(1.2, max(0.0, float((seg * K).sum()) / kk))
        S2[sub[0]:sub[-1] + 1, o - pre:o - pre + L] = np.maximum(seg - g * K, 0.0)
    for lo, hi in ((35, 70), (70, 110), (110, 300), (300, 1000)):
        m = (f >= lo) & (f < hi)
        info["left"]["%d-%d" % (lo, hi)] = float((S2[m] ** 2).sum() / ((S[m] ** 2).sum() + 1e-12))
    y2 = librosa.istft(S2 * np.exp(1j * np.angle(D)), hop_length=hop, length=len(y))
    return y2.astype(np.float32), info


def kick_text(k):
    if k["hits"] < KICK_MIN_HITS:
        return "キック: 打撃 %d 回（%d 回未満なので、何も引いていない）" % (k["hits"], KICK_MIN_HITS)
    return "キック: 打撃 %d 回, 間隔の中央値 %.3f 秒, 型との相関の中央値 %.2f, 引いた後に残ったエネルギー %s" % (
        k["hits"], k["interval"], k["corr"],
        ", ".join("%s Hz %.0f%%" % (b, v * 100) for b, v in k["left"].items()))


def mmss(t):
    return "%d:%04.1f" % (int(t // 60), t % 60)


def detect_tempo(path, *, include_repeat=False):
    """分離前の音源全体から拍を求め、その場でテンポを表示する。"""
    grid, repeat = nv.detect_beats_with_repeat(path)
    tempo, beats, note = grid
    print("テンポ: %.1f BPM（%s）" % (tempo, note) if tempo > 0
          else "テンポ: 検出できませんでした", flush=True)
    if len(beats) < 2:
        raise nv.NoteVideoError("鍵盤の解析に必要な拍を検出できませんでした")
    return (*grid, repeat) if include_repeat else grid


def spectrum(path, check=True, *, beat_grid=None):
    """1 本の音の解析。拍、キックを引いた音、音の高さ（半音刻み、C1〜B8）別の強さを求める。
    戻り値は dict(dur, tempo, tuning, phase, tbeat, kick, y_nokick, sr, C, beat_note)。C は (高さの数 x コマ数)。
    phase は、2 拍を 1 組（半小節）にするときの組み方（0 = 偶数拍始まり、1 = 奇数拍始まり）で、コードの型によく合うほうを選ぶ。
    beat_grid は元の曲について分離前に求めた拍。分けた音の解析では check を偽にする。"""
    import librosa
    y0, sr = librosa.load(path, sr=SR, mono=True)
    dur = len(y0) / float(sr)
    # 拍は元の音（キックが入っているほうが取りやすい）で、高さ別の強さはキックを引いた音で測る。
    if beat_grid is not None or check:
        tempo, tbeat, beat_note = nv.detect_beats(path) if beat_grid is None else beat_grid[:3]
        # 音符の揺れには元の時刻を使い、高さの集計だけを CQT のフレームに丸める。
        beats = np.rint(tbeat * sr / HOP).astype(int)
    else:
        y_p = librosa.effects.percussive(y0)
        tempo, beats = librosa.beat.beat_track(y=y_p, sr=sr, hop_length=HOP)
        beat_note = None
        tbeat = librosa.frames_to_time(beats, sr=sr, hop_length=HOP)
    y, kick = remove_kick(y0, sr)
    y_h = librosa.effects.harmonic(y)
    tuning = librosa.estimate_tuning(y=y_h, sr=sr)
    # 半音を 3 分割して測り、各半音の中央の 1 本だけを採る（半音 1 本で測ると、隣の半音に半分ほどの強さが漏れる）。
    C36 = np.abs(librosa.cqt(y_h, sr=sr, hop_length=HOP, fmin=librosa.midi_to_hz(FMIN_MIDI - 1.0 / 3.0),
                             n_bins=N_BINS * 3, bins_per_octave=36, tuning=tuning))
    C = C36[1::3]
    Cbeat = librosa.util.sync(C, beats, aggregate=np.median)[:, 1:]     # 拍ごと（最初の拍より前は捨てる）
    tbeat = tbeat[:Cbeat.shape[1]]
    T0, _ = templates()
    best = None
    for phase in (0, 1):
        n2 = (Cbeat.shape[1] - phase) // 2
        a, b = Cbeat[:, phase:phase + 2 * n2:2], Cbeat[:, phase + 1:phase + 2 * n2:2]
        ch = chroma_from((a + b) / 2.0, UPPER_LO)
        x = np.log1p(10.0 * ch / (ch.max() + 1e-9))
        x = x / (np.linalg.norm(x, axis=0, keepdims=True) + 1e-9)
        fit = float(np.mean(np.max(T0.dot(x), axis=0)))
        if best is None or fit > best[0]:
            best = (fit, phase)
    return dict(dur=dur, tempo=float(np.atleast_1d(tempo)[0]), tuning=float(tuning), phase=best[1], tbeat=tbeat,
                kick=kick, y_nokick=y, sr=sr, C=C, beat_note=beat_note)

def grid(r):
    """拍を Q 個に刻んだ、刻みの境目の時刻（長さ 拍数 x Q + 1）。"""
    tb = np.asarray(r["tbeat"], dtype=float)
    end = min(r["dur"], tb[-1] + float(np.median(np.diff(tb))))
    e = np.concatenate([tb, [end]])
    return np.concatenate([np.linspace(e[i], e[i + 1], Q, endpoint=False) for i in range(len(tb))] + [[end]])


def step_spectrum(r, bnotes, st):
    """刻みごとの材料（判定はまだしない）。戻り値は (Cs, bass, loud)。
    Cs (高さの数 x 刻み数): 高さ（半音刻み、C1〜B8）別の強さの、刻みの中の平均。
    bass (12 x 刻み数): ベースの単音追跡が、各音名を示していた秒数。
    loud (刻み数): 音の大きさ。"""
    import librosa
    G = len(st) - 1
    C = r["C"]
    rms = librosa.feature.rms(y=r["y_nokick"], hop_length=HOP)[0]
    nfr = min(C.shape[1], len(rms))
    fa = np.clip(librosa.time_to_frames(st, sr=r["sr"], hop_length=HOP), 0, nfr)
    Cs, loud, bass = np.zeros((C.shape[0], G)), np.zeros(G), np.zeros((12, G))
    for g in range(G):
        a, b = int(fa[g]), int(min(max(fa[g + 1], fa[g] + 1), nfr))
        if b > a:
            Cs[:, g], loud[g] = C[:, a:b].mean(axis=1), rms[a:b].mean()
    for s, e, m in bnotes:
        for g in range(max(0, int(np.searchsorted(st, s, side="right")) - 1), min(G, int(np.searchsorted(st, e, side="left")))):
            ov = min(e, st[g + 1]) - max(s, st[g])
            if ov > 0:
                bass[m % 12, g] += ov
    return Cs, bass, loud


def chorus_match(starts, length, anchors):
    """以前見つけた2つの開始位置が、同じ反復のほぼ同じ位置にあるか。"""
    if anchors is None:
        return False
    first, second = anchors
    for a in starts:
        if a - 1 <= first < a + length:
            for b in starts:
                if b > a and b - 1 <= second < b + length and abs((b - a) - (second - first)) <= 1:
                    return True
    return False


def find_sections(Cs, bass, loud, anchors=None):
    """セクションを決める。拍ごとの「ベースの音名」と「和音の音名」を並べ、SEC_MIN 拍（3 小節）以上の長さで似ている箇所を探す。
    長さ L 拍の区間 a と区間 s の似かたは、L 拍ぶんを 1 拍ずつ並べて比べた似かたの平均。SEC_THR 以上なら同じとする。
    最初にコーラスを決める: (繰り返しの回数 - 1) x 長さ x 音の大きさ がいちばん大きい区間とその繰り返し。
    次に、まだどのセクションにも入っていない部分だけを対象に、(回数 - 1) x 長さ がいちばん大きいものを順に決める。
    4 小節の区切りは仮定しない（区間の始まりも長さも自由。長さは 2 拍刻み）。
    戻り値は [dict(L=長さ(拍), starts=[始まりの拍, ...]), ...]。先頭がコーラス。"""
    G = Cs.shape[1]
    nb = G // Q
    bb = bass.reshape(12, nb, Q).sum(axis=2)
    ch = np.zeros((12, G))
    for b in range(UPPER_LO - FMIN_MIDI, Cs.shape[0]):      # C3 から上の全部のオクターブを 12 音名にまとめる
        ch[(b + FMIN_MIDI) % 12] += Cs[b]
    cb = ch.reshape(12, nb, Q).sum(axis=2)
    cb = np.maximum(cb - cb.mean(axis=1, keepdims=True), 0.0)      # 曲全体でいつも鳴っている音名は、区別の役に立たないので引く
    nrm = lambda x: x / (np.linalg.norm(x, axis=0, keepdims=True) + 1e-9)
    F = nrm(np.vstack([nrm(bb), nrm(cb)]))
    S = F.T.dot(F)
    lb = loud.reshape(nb, Q).mean(axis=1)
    lb = lb / (np.median(lb) + 1e-9)
    lens = [L for L in range(SEC_MIN, SEC_MAX + 1, 2) if L <= nb // 2]
    ML, acc = {}, np.zeros((nb, nb))
    for d in range(max(lens) if lens else 0):
        acc[:nb - d, :nb - d] += S[d:, d:]
        if d + 1 in lens:
            ML[d + 1] = acc / (d + 1.0)
    free, secs = np.ones(nb, dtype=bool), []
    while len(secs) < SEC_LIMIT:
        used = np.concatenate([[0], np.cumsum(~free)])
        best = None
        for L in lens:
            m = nb - L + 1
            okst = (used[L:L + m] - used[:m]) == 0
            for a in np.where(okst)[0]:
                row = ML[L][a, :m]
                cand = np.where((row >= SEC_THR) & okst)[0]
                if len(cand) < 2:
                    continue
                chosen = [int(a)]
                for s in cand[np.argsort(-row[cand])]:
                    if all(abs(int(s) - c) >= L for c in chosen):
                        chosen.append(int(s))
                if len(chosen) < 2:
                    continue
                sc = (len(chosen) - 1) * L
                if not secs:
                    sc *= float(np.mean([lb[c:c + L].mean() for c in chosen]))
                rank = (not secs and chorus_match(chosen, L, anchors), sc)
                if best is None or rank > best[0]:
                    best = (rank, L, sorted(chosen))
        if best is None:
            break
        secs.append(dict(L=best[1], starts=best[2]))
        for c in best[2]:
            free[c:c + best[1]] = False
    return secs


def find_repeats(Cs, bass, phase, anchors=None):
    """分けた音を使うときのセクション。小節を単位に、REP_MIN 回以上繰り返す部分を、(回数 - 1) x 長さ が大きいものから順に決める。
    小節ごとに、小節全体の和音（C3 から上の音名）とベースの音名をまとめて比べる。小節の頭は、半小節の区切り（phase）と同じ側とする。
    境目（ブリッジとコーラスがつながるなど）は気にしない。曲の最初の REP_OPEN_BARS 小節に始まるものは使わない。
    戻り値は find_sections と同じ形（長さと始まりは拍）。"""
    G = Cs.shape[1]
    nb = G // Q
    p = phase % 4
    nbar = (nb - p) // 4
    lens = [L for L in range(REP_BARS[0], REP_BARS[1] + 1) if L * (2 if anchors is not None else REP_MIN) <= nbar]
    if not lens:
        return []
    sl = lambda k: slice((p + 4 * k) * Q, (p + 4 * k + 4) * Q)
    ch = np.zeros((12, G))
    for b in range(UPPER_LO - FMIN_MIDI, Cs.shape[0]):
        ch[(b + FMIN_MIDI) % 12] += Cs[b]
    cb = np.array([ch[:, sl(k)].sum(axis=1) for k in range(nbar)]).T
    cb = np.maximum(cb - cb.mean(axis=1, keepdims=True), 0.0)
    bb = np.array([bass[:, sl(k)].sum(axis=1) for k in range(nbar)]).T
    nrm = lambda x: x / (np.linalg.norm(x, axis=0, keepdims=True) + 1e-9)
    F = nrm(np.vstack([nrm(bb), nrm(cb)]))
    S = F.T.dot(F)
    ML, acc = {}, np.zeros((nbar, nbar))
    for d in range(max(lens)):
        acc[:nbar - d, :nbar - d] += S[d:, d:]
        if d + 1 in lens:
            ML[d + 1] = acc / (d + 1.0)
    if anchors is not None:
        anchors = [(a - p) / 4 for a in anchors]
    used, secs = np.zeros(nbar, dtype=bool), []
    while len(secs) < SEC_LIMIT:
        cum = np.concatenate([[0], np.cumsum(used)])
        best = None
        for L in lens:
            m = nbar - L + 1
            okst = (cum[L:L + m] - cum[:m]) == 0
            okst[:REP_OPEN_BARS] = False
            for a in np.where(okst)[0]:
                row = ML[L][a, :m]
                cand = np.where((row >= SEC_THR) & okst)[0]
                chosen = [int(a)]
                for s in cand[np.argsort(-row[cand])]:
                    if all(abs(int(s) - c) >= L for c in chosen):
                        chosen.append(int(s))
                seeded = not secs and chorus_match(chosen, L, anchors)
                if len(chosen) < REP_MIN and not seeded:
                    continue
                sc = (len(chosen) - 1) * L
                rank = (seeded, sc)
                if best is None or rank > best[0]:
                    best = (rank, L, sorted(chosen))
        if best is None:
            break
        _, L, C = best
        secs.append(dict(L=4 * L, starts=[p + 4 * c for c in C]))
        for c in C:
            used[c:c + L] = True
    return secs


def average_stems(stems, secs, st, outdir):
    """同じセクションの箇所どうしで、分けた音（bass・other・vocals）の波を 1 拍ずつ平均し、各箇所に書き戻して outdir に書く。
    箇所どうしの位置は、ベースの音で ±AVG_MAXLAG_S の範囲のずれを探して合わせる。戻り値は outdir。"""
    import librosa
    import soundfile as sf
    from scipy.signal import correlate
    names = [n for n in ("bass.wav", "other.wav", "vocals.wav") if os.path.exists(os.path.join(stems, n))]
    X = {}
    for n in names:
        x = librosa.load(os.path.join(stems, n), sr=AVG_SR, mono=False)[0]
        X[n] = x if x.ndim == 2 else np.stack([x, x])
    Y = {n: x.copy() for n, x in X.items()}
    ref = X["bass.wav"].mean(axis=0)
    maxlag = int(AVG_MAXLAG_S * AVG_SR)
    smp = lambda t: int(round(t * AVG_SR))
    tot = {n: [0.0, 0.0] for n in names}
    for sc in secs:
        for j in range(sc["L"]):
            beg = [smp(st[(s + j) * Q]) for s in sc["starts"]]
            end = [smp(st[(s + j + 1) * Q]) for s in sc["starts"]]
            r0 = ref[beg[0]:end[0]]
            lags = [0]
            for m in range(1, len(beg)):
                a, b = beg[m] - maxlag, end[m] + maxlag
                if a < 0 or b > len(ref) or len(r0) < 10:
                    lags.append(0)
                    continue
                lags.append(int(np.argmax(correlate(ref[a:b], r0, mode="valid", method="fft"))) - maxlag)
            for n, x in X.items():
                for t in range(len(beg)):
                    nt = end[t] - beg[t]
                    segs = [x[:, beg[m] + lags[m] - lags[t]:beg[m] + lags[m] - lags[t] + nt] for m in range(len(beg))
                            if 0 <= beg[m] + lags[m] - lags[t] and beg[m] + lags[m] - lags[t] + nt <= x.shape[1]]
                    mean = np.mean(segs, axis=0)
                    Y[n][:, beg[t]:end[t]] = mean
                    tot[n][0] += float((mean ** 2).sum())
                    tot[n][1] += float(np.mean([(g ** 2).sum() for g in segs]))
    for n in names:
        sf.write(os.path.join(outdir, n), Y[n].T, AVG_SR, subtype="PCM_16")
    print("繰り返しの箇所の音を平均しました。平均した音の強さ / 元の強さ（小さいほど打ち消し合っている）: " +
          ", ".join("%s %.2f" % (n[:-4], tot[n][0] / tot[n][1]) for n in names if tot[n][1] > 0))
    return outdir


def unify(secs, arrays):
    """同じセクションの箇所どうしで、材料を重ねて平均する（arrays の各配列を書き換える）。
    戻り値は、刻みごとの「手本の刻み」の番号（同じセクションの最初の箇所の、同じ位置の刻み。セクション外は自分自身）。"""
    G = arrays[0].shape[-1]
    canon = np.arange(G)
    for sc in secs:
        n = sc["L"] * Q
        idx = [np.arange(s * Q, s * Q + n) for s in sc["starts"]]
        for A in arrays:
            mean = np.mean([A[..., i] for i in idx], axis=0)
            for i in idx:
                A[..., i] = mean
        for i in idx[1:]:
            canon[i] = idx[0]
    return canon


# ---- ベース ------------------------------------------------------------
def track_bass(r):
    """ベースの単音追跡（本体の bass_notes と同じ方法を、キックを引いた音に直接かける）。瞬間ごとの高さも返す。
    高さの範囲は曲から決める: 確からしさ BASS_CONF 以上の瞬間の高さの分布から範囲を作り、範囲の外の読みは捨てる。
    戻り値は dict(t=時刻, mf=高さ (MIDI、小数。追えない瞬間は nan), lo, hi=範囲 (MIDI), notes=[(始まり, 終わり, MIDI), ...])。"""
    import librosa
    import scipy.signal
    sr, hop = r["sr"], HOP
    yh = librosa.effects.harmonic(r["y_nokick"])
    sos = scipy.signal.butter(6, nv.BASS_LP_HZ, btype="low", fs=sr, output="sos")
    yl = scipy.signal.sosfiltfilt(sos, yh).astype(np.float32)
    f0, voiced, vp = librosa.pyin(yl, fmin=BASS_FMIN, fmax=nv.BASS_FMAX, sr=sr, frame_length=4096, hop_length=hop)
    t = librosa.times_like(f0, sr=sr, hop_length=hop)
    rms = librosa.feature.rms(y=yl, frame_length=4096, hop_length=hop)[0][:len(f0)]
    pos = rms[rms > 0]
    ok = voiced & (rms > 0.1 * (np.median(pos) if len(pos) else 0.0))
    mf = librosa.hz_to_midi(np.where(ok, f0, 440.0))
    sure = ok & (vp >= BASS_CONF)
    base = mf[sure] if sure.sum() >= 20 else mf[ok]
    lo = int(np.floor(np.percentile(base, BASS_RANGE_PCT[0]))) - BASS_RANGE_PAD
    hi = int(np.ceil(np.percentile(base, BASS_RANGE_PCT[1]))) + BASS_RANGE_PAD
    ok &= (mf >= lo - 0.5) & (mf <= hi + 0.5)
    midi = np.where(ok, np.round(mf), -1).astype(int)
    runs, i = [], 0
    while i < len(midi):
        j = i
        while j + 1 < len(midi) and midi[j + 1] == midi[i]:
            j += 1
        if midi[i] >= 0:
            runs.append([float(t[i]), float(t[j]) + hop / float(sr), int(midi[i])])
        i = j + 1
    merged = []
    for x in runs:
        if merged and merged[-1][2] == x[2] and x[0] - merged[-1][1] <= nv.BASS_GAP_S:
            merged[-1][1] = x[1]
        else:
            merged.append(x)
    notes = [(a, b, m) for a, b, m in merged if b - a >= nv.BASS_MIN_S]
    # その曲のベースの音色（基音・2 倍・3 倍・4 倍音の強さの並び）を、確かな追跡の瞬間から学ぶ。
    C = r["C"]
    rows = []
    for i in np.where(sure & ok)[0]:
        b = int(round(mf[i])) - FMIN_MIDI
        if i < C.shape[1] and b >= 0 and b + BASS_HARM_OFF[-1] < C.shape[0]:
            v = np.array([C[b + o, i] for o in BASS_HARM_OFF])
            rows.append(v / (v.max() + 1e-9))
    prof = np.median(np.array(rows), axis=0) if len(rows) >= 20 else np.array([1.0, 0.5, 0.33, 0.25])
    return dict(t=t, mf=np.where(ok, mf, np.nan), lo=lo, hi=hi, notes=notes, dt=hop / float(sr), prof=prof)


def bass_steps(bf, st):
    """刻みごとの、ベースの音名別の秒数 (12 x 刻み数)。半音の真ん中から外れた瞬間は、重みを下げて数える
    （2 つの低音が重なって中間の高さが出ている瞬間を、当てにしすぎないため）。"""
    G = len(st) - 1
    out = np.zeros((12, G))
    g = np.searchsorted(st, bf["t"], side="right") - 1
    for i in np.where(~np.isnan(bf["mf"]) & (g >= 0) & (g < G))[0]:
        m = bf["mf"][i]
        w = 1.0 if abs(m - round(m)) * 100 <= BASS_OFF_CENTS else BASS_OFF_W
        out[int(round(m)) % 12, g[i]] += w * bf["dt"]
    return out


def bass_per_segment(bw, seg_len, Cs, bounds, lo, hi, prof):
    """区間ごとのベースの音名（-1 は決めない）と、音色から決めた区間の数。
    その曲でよく使われる音名を優先する（曲全体の秒数の比の BASS_PRIOR_POW 乗を掛ける）。
    1 つの音名が区間の BASS_CLEAR 以上を占めていれば追跡の結果を採り、そうでなければ、曲から決めた高さの範囲の中で、
    その曲のベースの音色 prof（基音・2・3・4 倍音の強さの並び）にいちばん合う音の音名を採る
    （2 つの低音が重なって追跡が当てにならない区間のため。いちばん強い峰をそのまま採ると、3 倍音を拾うことがある）。"""
    g = bw.sum(axis=1)
    prior = (g / (g.max() + 1e-9)) ** BASS_PRIOR_POW
    a, b = max(0, lo - FMIN_MIDI), min(Cs.shape[0] - BASS_HARM_OFF[-1], hi - FMIN_MIDI + 1)
    P = np.array([sum(w * Cs[a + o:b + o, bounds[i]:bounds[i + 1]].mean(axis=1) for w, o in zip(prof, BASS_HARM_OFF))
                  for i in range(len(seg_len))]).T
    pmed = float(np.median(P.max(axis=0))) + 1e-9
    out, npeak = [], 0
    for i in range(len(seg_len)):
        if bw[:, i].max() >= BASS_CLEAR * seg_len[i]:
            out.append(int(np.argmax(bw[:, i] * prior)))
        elif P[:, i].max() >= 0.25 * pmed:
            pc = (np.arange(a, b) + FMIN_MIDI) % 12
            out.append(int(pc[np.argmax(P[:, i] * prior[pc])]))
            npeak += 1
        else:
            out.append(-1)
    return np.array(out), npeak


def hold_chord_tone_bass(bpc, chw):
    """コードが同じ間は、ベースがコードの構成音（3 度や 5 度）へ動いても、ベースの音名を変えない（C の間に G を弾く、など）。
    「コードが同じ」= 前の区間と 12 音名の強さの似かたが SAME_COS 以上。「構成音」= 前の区間について、ベースの倍音を説明に
    含める方法（decide_with_bass）で求めたコードの構成音。このコードは内部の判断にだけ使い、表示しない。
    戻り値は (直した後のベースの音名, 直した区間の数)。"""
    T, _ = templates()
    nk = len(KINDS)
    five = np.array([KINDS[c % nk][0] == "5" for c in range(len(T))])
    out, n = bpc.copy(), 0
    nrm = chw / (np.linalg.norm(chw, axis=0, keepdims=True) + 1e-9)
    for i in range(1, len(bpc)):
        if out[i - 1] < 0 or bpc[i] < 0 or bpc[i] == out[i - 1]:
            continue
        if float(nrm[:, i].dot(nrm[:, i - 1])) < SAME_COS:
            continue
        _, s = decide_with_bass(chw[:, [i - 1, i]], np.array([out[i - 1], out[i - 1]]), T)
        s = s[:, 0] - 10.0 * five
        if TONES[int(np.argmax(s)), bpc[i]]:
            out[i], n = out[i - 1], n + 1
    return out, n


# ---- 和音 --------------------------------------------------------------
def wide_chroma(Cs, lo=None):
    """刻みごとの 12 音名の強さ。歌の帯域を弱めてから、C3（lo を指定すればその高さ）から上の全部のオクターブを 12 音名にまとめる。"""
    import librosa
    C = Cs.copy()
    f = librosa.midi_to_hz(FMIN_MIDI + np.arange(C.shape[0]))
    C[(f >= VOCAL_BAND[0]) & (f <= VOCAL_BAND[1])] *= VOCAL_GAIN
    ch = np.zeros((12, C.shape[1]))
    for b in range((lo or UPPER_LO) - FMIN_MIDI, C.shape[0]):
        ch[(b + FMIN_MIDI) % 12] += C[b]
    return ch


def chords_wide(chw, bpc, chh=None):
    """区間ごとのコードの番号（-1 は表示しない）。
    chw は、歌の帯域を弱めて C3 から上の全部のオクターブを 12 音名にまとめた強さ (12 x 区間数)。
    「コードの構成音 + ベースの倍音（量は自由）」でいちばんよく説明できるコードを選ぶ（decide_with_bass と同じ考え方）。
    ベースが根音のコードに WIDE_ROOT_BONUS、SLASH_OK の形（よくある分数コード）に SLASH_BONUS を加える。
    5 度だけの「5」は候補にしない。長 3 度と短 3 度は、強いほうのコードが自然に勝つ。
    選んだコードの 3 度が、反対側の 3 度の THIRD_RATIO 倍以上ないときは、長短がはっきりしないので表示しない。"""
    T, names = templates()
    nk = len(KINDS)
    Tb = (T > 0).astype(float)
    x = np.log1p(10.0 * chw / (chw.max() + 1e-9))
    x = x / (np.linalg.norm(x, axis=0, keepdims=True) + 1e-9)
    lin = chw / (chw.max(axis=0, keepdims=True) + 1e-9)
    tot = chw.sum(axis=0)
    out = np.full(chw.shape[1], -1)
    for j in range(chw.shape[1]):
        if tot[j] <= 0:                   # まったく音が無い区間だけ除く（音が小さいだけの区間は除かない。
            continue
        H = np.zeros(12)
        if bpc[j] >= 0:
            for off, w in BASS_HARM_PC.items():
                H[(bpc[j] + off) % 12] += w
        best = None
        for c in range(len(T)):
            kind = KINDS[c % nk][0]
            if kind == "5":
                continue
            s = -1.0
            for g in (GAMMAS if bpc[j] >= 0 else (0.0,)):
                M = Tb[c] + g * H
                s = max(s, float(M.dot(x[:, j]) / np.linalg.norm(M)))
            if bpc[j] >= 0:
                iv = int((bpc[j] - ROOTS[c]) % 12)
                if iv == 0:
                    s += WIDE_ROOT_BONUS
                elif iv in SLASH_OK[kind]:
                    s += SLASH_BONUS
                elif not TONES[c, bpc[j]]:
                    s -= SLASH_ODD_PENALTY          # ベースが構成音でもなく、よくある形でもない分数コード
            s -= WIDE_SIZE_PENALTY * (int(TONES[c].sum()) - 3)
            if best is None or s > best[0]:
                best = (s, c)
        c = best[1]
        r0 = int(ROOTS[c])
        kind = KINDS[c % nk][0]
        minor = kind in ("m", "m7")
        t, t2 = (r0 + (3 if minor else 4)) % 12, (r0 + (4 if minor else 3)) % 12
        if lin[t, j] < THIRD_RATIO * lin[t2, j]:
            continue
        if chh is not None:
            # 構成音の強さは高いレンジ (HIGH_LO から上) だけで測る。
            h = chh[:, j]
            floor = HIGH_PRESENT * float(np.median(h))          # これより弱い音名は、高いレンジに「無い」とする
            fifth = (r0 + 7) % 12
            if kind in ("m7", "M7", "7"):
                sev = (r0 + (11 if kind == "M7" else 10)) % 12
                ref = min(h[t], h[fifth]) if SEVENTH_RULE == "either" else max(h[t], h[fifth])
                # 7 度の音が、3 度か 5 度の音より強いときだけ 7 を付ける。満たさなければトライアドで表示する。
                if not (h[sev] > ref and h[sev] > floor):
                    c = r0 * nk + [k[0] for k in KINDS].index("m" if minor else "")
            if min(h[r0], h[t], h[fifth]) <= floor:             # トライアドの 3 音のどれかが高いレンジに無ければ、表示しない
                continue
        out[j] = c
    return out, names


def spell_pitch(pc, letter):
    """音高クラス pc を、指定した文字（C=0 … B=6）で綴る。"""
    offset = (pc - NATURAL_PCS[letter] + 6) % 12 - 6
    return NOTE_LETTERS[letter] + "♯" * max(0, offset) + "♭" * max(0, -offset)


def key_spellings(chroma):
    """曲全体のクロマから調を推定し、調名、12 音の基本の綴り、音階内の音高クラスを返す。"""
    centered = chroma - chroma.mean()
    norm = np.linalg.norm(centered)
    if not norm or np.count_nonzero(chroma > 0.2 * chroma.max()) < 3:
        return "", DEFAULT_NAMES, set()
    profiles = np.asarray(KEY_PROFILES)
    profiles = profiles - profiles.mean(axis=1, keepdims=True)
    profiles = profiles / np.linalg.norm(profiles, axis=1, keepdims=True)
    scores = np.array([[np.dot(centered, np.roll(profile, pc)) / norm for pc in range(12)]
                       for profile in profiles])
    mode, tonic_pc = np.unravel_index(scores.argmax(), scores.shape)
    if scores[mode, tonic_pc] < 0.55:
        return "", DEFAULT_NAMES, set()
    tonic = KEY_TONICS[mode][tonic_pc]
    first = NOTE_LETTERS.index(tonic[0])
    scale = {(tonic_pc + interval) % 12: spell_pitch((tonic_pc + interval) % 12, (first + degree) % 7)
             for degree, interval in enumerate(KEY_SCALES[mode])}
    sharps = sum(name.count("♯") for name in scale.values())
    flats = sum(name.count("♭") for name in scale.values())
    names = SHARP_NAMES if sharps else FLAT_NAMES if flats else DEFAULT_NAMES
    key = tonic + (" メジャー" if mode == 0 else " マイナー")
    return key, tuple(scale.get(pc, name) for pc, name in enumerate(names)), set(scale)


def chord_spellings(chord, key_names, scale_pcs):
    """コードの構成音は、根音から数えた度数の文字で綴る（D7 の 3 度は F♯）。"""
    if chord < 0:
        return key_names
    root, kind = divmod(chord, len(KINDS))
    intervals = KINDS[kind][1]
    root_names = (key_names[root],)
    if root not in scale_pcs:
        root_names = dict.fromkeys((key_names[root], SHARP_NAMES[root], FLAT_NAMES[root]))
    # 音階外の根音は、構成音に必要な臨時記号が少ない綴りを選ぶ。同点なら調の綴りを優先。
    def tones(name):
        first = NOTE_LETTERS.index(name[0])
        return [spell_pitch((root + interval) % 12, (first + CHORD_DEGREES[interval]) % 7)
                for interval in intervals]

    chord_names = min(map(tones, root_names), key=lambda names: sum(len(name) - 1 for name in names))
    names = list(key_names)
    for interval, name in zip(intervals, chord_names):
        names[(root + interval) % 12] = name
    return tuple(names)


def vocal_track(stems, sr):
    """主旋律の高さ（解析の刻みごとの MIDI 番号。追えないところは -1）。分けた vocals.wav を単音追跡 (pYIN) する。
    vocals.wav が無いか、ほとんど無音なら None。"""
    import librosa
    path = os.path.join(stems, "vocals.wav") if stems else None
    if not path or not os.path.exists(path):
        return None
    y, _ = librosa.load(path, sr=sr, mono=True)
    f0, voiced, vp = librosa.pyin(y, fmin=VOCAL_FMIN, fmax=VOCAL_FMAX, sr=sr, frame_length=2048, hop_length=HOP)
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=HOP)[0][:len(f0)]
    pos = rms[rms > 0]
    ok = voiced & (vp >= VOCAL_CONF) & (rms > 0.1 * (np.median(pos) if len(pos) else 0.0))
    m = np.where(ok, np.round(librosa.hz_to_midi(np.where(ok, f0, 440.0))), -1).astype(int)
    return m if np.any(m >= 0) else None


def vocal_keys(m, frame_t, sr):
    """コマごとの、主旋律の鍵の番号（-1 は無し）と、置き方の説明。m は vocal_track の戻り値。
    鍵への置き方は、曲を通して同じ（途中で折り返さないので、旋律が下がれば鍵も必ず下がる）: 先に曲全体の高さの分布を調べ、
    高さの範囲 (VOCAL_RANGE_PCT) の中央が VOCAL_CENTER_KEY の近くに来るように、オクターブ単位でずらす（音名は変えない）。
    範囲の上端が鍵盤の上端を越えるなら、もう 1 オクターブ下げる。伴奏との実際の高さの関係は保たない。範囲の広い旋律の低い音は、
    和音のオクターブにはみ出す。鍵盤からはみ出す音と、ベースのオクターブにかかる音は出さない。"""
    import librosa
    out = np.full(len(frame_t), -1, dtype=int)
    if m is None:
        return out, ""
    med = float(np.median(m[m >= 0]))
    lo5, top = [float(x) for x in np.percentile(m[m >= 0], VOCAL_RANGE_PCT)]
    n = int(round(((lo5 + top) / 2.0 - VOCAL_CENTER_KEY) / 12.0))         # 鍵の番号 = MIDI 番号 - 12 n（音名はそのまま）
    while top - 12 * n > K3_NKEYS - 1:
        n += 1
    fi = np.clip(librosa.time_to_frames(frame_t, sr=sr, hop_length=HOP), 0, len(m) - 1)
    mm = m[fi]
    key = mm - 12 * n
    good = (mm >= 0) & (key >= 12) & (key <= K3_NKEYS - 1)
    out[good] = key[good]
    info = "主旋律の高さ: 中央値 %s、%d〜%d 百分位 %s〜%s。中央値を、左から %d 番目の鍵に置く（鍵盤に入らずに出さないコマ %.1f%%）" % (
        librosa.midi_to_note(int(round(med))), VOCAL_RANGE_PCT[0], VOCAL_RANGE_PCT[1], librosa.midi_to_note(int(round(lo5))), librosa.midi_to_note(int(round(top))),
        int(round(med)) - 12 * n + 1, 100.0 * np.mean((mm >= 0) & ~good) / max(1e-9, np.mean(mm >= 0)))
    return out, info


# ---- 画面 --------------------------------------------------------------
def kb_sprite(lit, color, nkeys, angle, geo=None, scale=1.0):
    """斜めの鍵盤 1 つの絵 (RGBA, float32, 不透明度 0〜1)。黒い本体と操作パネルの帯を付けて、angle 度だけ回す（正 = 反時計回り）。
    lit は ((鍵の番号, 強さ 0〜1), ...)。color は光る色（鍵の番号を受け取って色を返す関数でもよい）。
    geo で鍵の大きさと遠近感を変えられる（省けば KB2_* の値）。
    戻り値は (絵, 絵の中での鍵盤の中心, 鍵盤の中心での高さ, 下の辺の傾き)。"""
    from PIL import Image, ImageDraw
    gg = dict(P=KB2_PITCH, WW=KB2_WHITE_W, BW=KB2_BLACK_W, WH=KB2_WHITE_H, BH=KB2_BLACK_H, FAR=KB2_FAR, FORE=KB2_FORE,
              TILT=1.0, TOP=1.0)
    gg.update(geo or {})
    KB2_WHITE_W_, KB2_BLACK_W_, KB2_WHITE_H_, KB2_BLACK_H_ = gg["WW"], gg["BW"], gg["WH"], gg["BH"]
    P, s = gg["P"], nv.SS
    naturals = [k for k in range(nkeys) if k % 12 in (0, 2, 4, 5, 7, 9, 11)]
    pos = {k: i for i, k in enumerate(naturals)}
    w = len(naturals) * P + 2 * KB2_BODY + KB2_WHEELS
    h = KB2_PANEL + KB2_WHITE_H_ + 2 * KB2_BODY
    lit = dict(lit)

    def col(k, base):
        a = lit.get(k, 0.0)
        cc = color(k) if callable(color) else color
        return tuple(int(round(base[c] * (1 - a) + cc[c] * a)) for c in range(3)) + (255,)
    img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=12 * s, fill=KB2_BODY_COLOR + (255,))
    d.rounded_rectangle([KB2_BODY * s, (KB2_BODY // 2) * s, (w - KB2_BODY) * s, (KB2_BODY // 2 + KB2_PANEL) * s],
                        radius=5 * s, fill=KB2_PANEL_COLOR + (255,))
    # V50 の操作面を思わせる液晶、スイッチ群、ピッチ／モジュレーションホイール。
    def rect(box, fill, outline=None, radius=0):
        d.rounded_rectangle(tuple(int(v * s) for v in box), radius=radius * s,
                            fill=fill, outline=outline, width=max(1, s))
    rect((w * .31, 24, w * .50, 72), (18, 23, 17, 255), (105, 110, 100, 255), 3)
    rect((w * .315, 29, w * .495, 67), (173, 192, 115, 255), radius=2)
    from PIL import ImageFont
    try:
        font = ImageFont.truetype('DejaVuSans.ttf', 12 * s)
    except OSError:
        font = ImageFont.load_default()
    model_font = ImageFont.truetype(os.path.join(nv.FONT_DIR, 'BarlowCondensed-Bold.ttf'), 76 * s)
    d.text((25 * s, 13 * s), 'V50', font=model_font, fill=(220, 220, 211, 255), anchor='lt')
    d.text((int(w * .33 * s), 39 * s), 'PLAY  /  VOICE', font=font, fill=(46, 66, 32, 255))
    for start, count in ((.09, 7), (.53, 10), (.77, 8)):
        for i in range(count):
            x = w * start + i * 25
            rect((x, 35, x + 16, 48), (27, 29, 31, 255), (102, 104, 105, 255), 2)
            rect((x + 2, 57, x + 14, 59), (145, 146, 142, 255))
    for x in (30, 68):
        rect((x, KB2_BODY + KB2_PANEL + 12, x + 25, KB2_BODY + KB2_PANEL + 95), (18, 19, 20, 255), (102, 103, 104, 255), 8)
        for y in range(KB2_BODY + KB2_PANEL + 25, KB2_BODY + KB2_PANEL + 85, 8):
            rect((x + 4, y, x + 21, y + 2), (83, 85, 86, 255))
    y0 = KB2_BODY + KB2_PANEL
    edge = nv.PEDAL_EDGE + (255,)
    for k in naturals:
        xa = KB2_BODY + KB2_WHEELS + pos[k] * P + (P - KB2_WHITE_W_) // 2
        d.rounded_rectangle([xa * s, y0 * s, (xa + KB2_WHITE_W_) * s, (y0 + KB2_WHITE_H_) * s], radius=5 * s,
                            fill=col(k, nv.PEDAL_NATURAL), outline=edge, width=2 * s)
    for k in range(nkeys):
        if k in pos:
            continue
        xc = KB2_BODY + KB2_WHEELS + (pos[k - 1] + 1) * P
        d.rounded_rectangle([(xc - KB2_BLACK_W_ // 2) * s, y0 * s, (xc + KB2_BLACK_W_ // 2) * s, (y0 + KB2_BLACK_H_) * s],
                            radius=4 * s, fill=col(k, nv.PEDAL_SHARP), outline=edge, width=2 * s)
    # 遠近感: 高いほうの端（画面の外側）を奥に見立て、奥の端の高さを KB2_FAR 倍に縮め、
    # 長さを KB2_FORE 倍に詰めた台形にしてから、angle 度だけ回す。右の鍵盤（angle > 0）は右端が奥、左の鍵盤は左端が奥。
    # さらに、上の辺（鍵の奥の側）を遠ざけて奥へ倒す: 高さを TILT 倍に縮め、上の辺の長さを下の辺の TOP 倍にする。
    W, H, k, f = w * s, h * s, gg["FAR"], gg["FORE"]
    V, T = gg["TILT"], gg["TOP"]
    if angle > 0:
        quad = [(-W * f * T / 2, -H * V / 2), (W * f * T / 2, -H * k * V / 2), (W * f / 2, H * k * V / 2), (-W * f / 2, H * V / 2)]
    else:
        quad = [(-W * f * T / 2, -H * k * V / 2), (W * f * T / 2, -H * V / 2), (W * f / 2, H * V / 2), (-W * f / 2, H * k * V / 2)]
    th = np.radians(angle)
    pts = [(x * np.cos(th) + y * np.sin(th), -x * np.sin(th) + y * np.cos(th)) for x, y in quad]
    minx, miny = min(p[0] for p in pts), min(p[1] for p in pts)
    maxx, maxy = max(p[0] for p in pts), max(p[1] for p in pts)
    dst = [(x - minx, y - miny) for x, y in pts]
    A, B = [], []
    for (x, y), (u, v) in zip(dst, [(0, 0), (W, 0), (W, H), (0, H)]):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        B += [u, v]
    coeffs = np.linalg.solve(np.array(A, dtype=float), np.array(B, dtype=float)).tolist()
    img = img.transform((int(np.ceil(maxx - minx)), int(np.ceil(maxy - miny))), Image.PERSPECTIVE, coeffs, Image.BICUBIC)
    img = img.resize((max(1, int(img.width * scale / s)), max(1, int(img.height * scale / s))), Image.LANCZOS)
    a = np.asarray(img, dtype=np.float32).copy()
    a[:, :, 3] /= 255.0
    # 戻り値: 絵、絵の中での鍵盤の中心の位置 (x, y)、鍵盤の中心での高さ、下の辺の傾き（度。文字をこの辺に平行に置くため）
    edge = float(np.degrees(np.arctan2(h * V * (1 - k) / 2.0, w * f)))
    return a, (-minx * scale / s, -miny * scale / s), h * V * (1 + k) / 2.0, (angle + edge) if angle > 0 else (angle - edge)


def k3_layers(scale=1.0):
    """4 オクターブの鍵盤の、光っていない絵と、鍵ごとの「光ったときとの差」。コマごとに 絵 + Σ 明るさ x 差 で合成する。
    戻り値は dict(rgb=絵, a=不透明度, deltas=[(y0, y1, x0, x1, 差) ...], anchor, w, h)。"""
    colf = lambda k: BASS_COLOR if k < 12 else NOTE_COLOR
    base, anchor, _, _ = kb_sprite((), colf, K3_NKEYS, K3_ANGLE, K3_GEO, scale)
    deltas = []
    for k in range(K3_NKEYS):
        d = kb_sprite(((k, 1.0),), colf, K3_NKEYS, K3_ANGLE, K3_GEO, scale)[0][:, :, :3] - base[:, :, :3]
        ys, xs = np.where(np.abs(d).sum(axis=2) > 0.5)
        if len(ys) == 0:
            deltas.append((0, 1, 0, 1, np.zeros((1, 1, 3), dtype=np.float32)))
            continue
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        deltas.append((int(y0), int(y1), int(x0), int(x1), d[y0:y1, x0:x1].copy()))
    # 歌（主旋律）用: ベースのオクターブより上の鍵を、赤で光らせたときとの差。同じ鍵の範囲 (y0..x1) を使う。
    deltas_v = {}
    for k in range(12, K3_NKEYS):
        y0, y1, x0, x1, _ = deltas[k]
        dv = kb_sprite(((k, 1.0),), VOCAL_COLOR, K3_NKEYS, K3_ANGLE, K3_GEO, scale)[0][:, :, :3] - base[:, :, :3]
        deltas_v[k] = dv[y0:y1, x0:x1].copy()
    L_extra = dict(deltas_v=deltas_v)
    nwhite =len([k for k in range(K3_NKEYS) if k % 12 in (0, 2, 4, 5, 7, 9, 11)])
    return dict(rgb=base[:, :, :3].copy(), a=base[:, :, 3:4].copy(), deltas=deltas, anchor=anchor,
                w=nwhite * K3_GEO["P"] + 2 * KB2_BODY + KB2_WHEELS, h=KB2_PANEL + K3_GEO["WH"] + 2 * KB2_BODY, **L_extra)


_LAYERS = {}


def layers(scale=1.0):
    if scale not in _LAYERS:
        _LAYERS[scale] = k3_layers(scale)
    return _LAYERS[scale]


def preview_image(cfg, scale=1.1, level=0.6):
    """設定の見た目を確かめるための 1 枚（RGB）。鍵と文字は見本（E のベース、E のコード、主旋律 1 音）。"""
    bg = nv.apply_patches(nv.base_background(cfg), nv.text_patches(cfg))
    arr = bg.copy()
    crop, oy, ox = nv.make_shape(cfg).crop(scale * nv.frame_size(cfg)[0] / nv.WIDTH, cfg.swing)
    note = lambda a: np.asarray(nv.paste_shape(a, crop, oy, ox, nv.level_to_rgb(np.array([level]), cfg.note_colors)[0], cfg.note_y))
    front = getattr(cfg, "note_front", True)
    if not front:
        arr = note(arr)
    width, height = nv.frame_size(cfg)
    keyboard_scale = width / nv.WIDTH
    center = (width / 2, height * K3_CY / nv.HEIGHT)
    L = layers(keyboard_scale)
    comp = L["rgb"].copy()
    for k, b in ((4, 1.0), (12 + 4, 1.0), (12 + 8, 0.7), (12 + 11, 0.5)):
        y0, y1, x0, x1, d = L["deltas"][k]
        comp[y0:y1, x0:x1] += b * d
    y0, y1, x0, x1, _ = L["deltas"][40]
    comp[y0:y1, x0:x1] += L["deltas_v"][40]
    paste_layer(arr, comp, L["a"], *center, L["anchor"])
    if front:
        arr = note(arr)
    lum = float((bg.reshape(-1, 3).astype(np.float32) * np.array([0.299, 0.587, 0.114], dtype=np.float32)).sum(axis=1).mean())
    color = [255, 255, 255] if lum < 140 else [0, 0, 0]
    bx, by, brot = k3_edge_point(3.5, L, center, keyboard_scale)
    cx2, cy2, crot = k3_edge_point(CHORD_LABEL_POS, L, center, keyboard_scale)
    nv.apply_patches(arr, label_at("E", bx, by, brot, color, cfg))
    nv.apply_patches(arr, label_at("E", cx2, cy2, crot, color, cfg))
    return arr


def k3_edge_point(white_pos, L, center=(K3_CX, K3_CY), scale=1.0):
    """鍵盤の下の辺の上の点（画面の座標）と、そこでの辺の傾き（度）。white_pos は、左端から白い鍵いくつぶんの位置か。"""
    w, h, f, k, V = L["w"], L["h"], K3_GEO["FORE"], K3_GEO["FAR"], K3_GEO.get("TILT", 1.0)
    u = (KB2_BODY + KB2_WHEELS + white_pos * K3_GEO["P"]) / float(w)
    xq, yq = (u - 0.5) * w * f, h * V / 2.0 * (1 - (1 - k) * u)
    th = np.radians(K3_ANGLE)
    edge = float(np.degrees(np.arctan2(h * V * (1 - k) / 2.0, w * f)))
    return (center[0] + scale * (xq * np.cos(th) + yq * np.sin(th)),
            center[1] + scale * (-xq * np.sin(th) + yq * np.cos(th)), K3_ANGLE + edge)


def label_at(label, px, py, rot, color, cfg):
    """点 (px, py) のすぐ下に、rot 度だけ回した文字を置く部品（文字の上端の中央が、点から LABEL2_GAP だけ下）。"""
    from PIL import Image, ImageDraw
    width, height = nv.frame_size(cfg)
    img = Image.new("L", (width, height), 0)
    runs = []
    for part in re.findall(r"[♯♭]+|[^♯♭]+", label):
        spec = ((nv.SYMBOL_FONT, 0, None) if part[0] in "♯♭"
                else nv.font_for(part, cfg.font, cfg.font_index, cfg.font_weight))
        font = nv.load_font(*nv._spec_size(spec, round(LABEL2_SIZE * width / nv.WIDTH)))
        runs.append((part, font, font.getlength(part)))
    if not runs:
        return []
    x = round(px) - sum(width for _, _, width in runs) / 2
    baseline = round(py + LABEL2_GAP) - min(font.getbbox(part, anchor="ls")[1] for part, font, _ in runs)
    draw = ImageDraw.Draw(img)
    for part, font, width in runs:
        draw.text((x, baseline), part, font=font, fill=255, anchor="ls")
        x += width
    img = img.rotate(rot, center=(px, py), resample=Image.BICUBIC)
    bb = img.getbbox()
    if bb is None:
        return []
    x0, y0, x1, y1 = bb
    a = np.asarray(img.crop(bb), dtype=np.float32)[:, :, None] / 255.0
    return [(y0, y1, x0, x1, a, np.asarray(color, dtype=np.float32))]


def paste_layer(arr, rgb, a, cx, cy, anchor):
    """絵 (rgb, 不透明度 a) を、絵の中の点 anchor が (cx, cy) に来るように貼る（画面からはみ出す部分は切る）。"""
    h, w = rgb.shape[:2]
    y0, x0 = int(round(cy - anchor[1])), int(round(cx - anchor[0]))
    ya, yb, xa, xb = max(0, y0), min(arr.shape[0], y0 + h), max(0, x0), min(arr.shape[1], x0 + w)
    al = a[ya - y0:yb - y0, xa - x0:xb - x0]
    arr[ya:yb, xa:xb] = (arr[ya:yb, xa:xb].astype(np.float32) * (1 - al) + np.clip(rgb[ya - y0:yb - y0, xa - x0:xb - x0], 0, 255) * al
                         + 0.5).astype(np.uint8)


# ---- 保存と使い回し ----------------------------------------------------
def cache_root():
    """分けた音と解析の結果を保存するフォルダ。"""
    return os.environ.get("WAV2VIDEO_CACHE") or os.path.join(os.path.expanduser("~"), ".cache", "wav2video")


def file_hash(path):
    """ファイルの中身から作る番号（同じ曲なら、場所や名前が違っても同じ）。"""
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def stems_signature(stems):
    """分けた音のフォルダの中身を表す文字列（解析の結果を見分けるのに使う）。"""
    if not stems:
        return "none"
    out = []
    for name in ("bass.wav", "other.wav", "vocals.wav"):
        p = os.path.join(stems, name)
        out.append("%s:%d:%d" % (name, os.path.getsize(p), int(os.path.getmtime(p))) if os.path.exists(p) else name + ":-")
    return "|".join(out)


def analysis_path(src, stems):
    """この曲・この分けた音・今の設定での、解析の結果の保存先。"""
    params = repr((CACHE_VERSION, REP_BARS, REP_MIN, REP_OPEN_BARS, AVG_SR, AVG_MAXLAG_S, SR,HOP, N_BINS, Q, KINDS, VOCAL_BAND, VOCAL_GAIN, SEC_MIN, SEC_MAX, SEC_THR, SEC_LIMIT,
                   NOTE_ON_REL, NOTE_COVER, NOTE_MAX, HIGH_LO, HIGH_PRESENT, SEVENTH_RULE, WIDE_ROOT_BONUS, WIDE_SIZE_PENALTY,
                   SLASH_ODD_PENALTY, SLASH_BONUS, THIRD_RATIO, sorted(SLASH_OK.items()), BASS_CONF, BASS_RANGE_PCT,
                   BASS_RANGE_PAD, BASS_OFF_CENTS, BASS_OFF_W, BASS_PRIOR_POW, BASS_HARM_OFF, BASS_CLEAR, SAME_COS,
                   KICK_BAND, KICK_LEN_S, KICK_MAX_HZ, KICK_MIN_HITS, VOCAL_FMIN, VOCAL_FMAX, VOCAL_CONF))
    key = hashlib.sha1((file_hash(src) + "|" + stems_signature(stems) + "|" + params).encode("utf-8")).hexdigest()
    return os.path.join(cache_root(), "analysis", key[:24] + ".pkl")


# ---- 音源分離 ----------------------------------------------------------
def separate(src, model, py, outdir, on_progress=None):
    """Demucs で歌・ベース・ドラム・伴奏に分ける。戻り値は、分けた wav のあるフォルダ。
    入力は一度 44.1 kHz のステレオ wav に直す（Demucs が mp3 や m4a を読めない環境があるため）。"""
    import librosa
    import soundfile as sf
    wav = os.path.join(outdir, "input.wav")
    y, sr = librosa.load(src, sr=44100, mono=False)
    if y.ndim == 1:
        y = np.stack([y, y])
    sf.write(wav, y.T, sr, subtype="PCM_16")
    print("音源分離（%s）を実行中。曲の長さの 1〜2 倍ほどかかります ..." % model)
    sys.stdout.flush()
    try:
        proc = subprocess.Popen([py, "-m", "demucs", "-n", model, "-o", outdir, wav],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as e:
        raise nv.NoteVideoError("音源分離を起動できません（%s）: %s" % (py, e))
    # Demucs は「済んだ秒数/全体の秒数 [...]」という進み具合を出す。いくつかのモデルを順に動かすものは、それがモデルの数だけ繰り返す。
    npass, done_pass, last, shown, buf, log = DEMUCS_PASSES.get(model, 1), 0, -1.0, -1, b"", []
    pat = re.compile(r"([0-9.]+)/([0-9.]+) \[")
    while True:
        chunk = proc.stdout.read(256)
        if not chunk:
            break
        buf += chunk
        parts = re.split(rb"[\r\n]", buf)
        buf = parts.pop()
        for line in parts:
            text = line.decode("utf-8", "replace")
            if text.strip():
                log.append(text)
            m = pat.search(text)
            if not m:
                continue
            x, n = float(m.group(1)), max(1e-9, float(m.group(2)))
            if x < last - 1e-6:                     # 次のモデルの進み具合が始まった
                done_pass += 1
            last = x
            frac = min(1.0, (min(done_pass, npass - 1) + x / n) / npass)
            if on_progress is not None:
                on_progress(frac)
            elif int(frac * 10) > shown:
                shown = int(frac * 10)
                print("音源分離 %d%%" % (shown * 10))
                sys.stdout.flush()
    proc.wait()
    d = os.path.join(outdir, model, "input")
    if proc.returncode != 0 or not os.path.exists(os.path.join(d, "other.wav")):
        tail = (log + [buf.decode("utf-8", "replace")])[-3:]
        raise nv.NoteVideoError("音源分離に失敗しました。Demucs が入っているか確かめてください"
                                "（README の keyvideo.py の節を参照）。\n" + "\n".join(tail))
    return d


def separate_cached(src, model, py, on_progress=None):
    """分けた音を保存場所から使い回す。無ければ分けて保存する。戻り値は、bass.wav・other.wav・vocals.wav のあるフォルダ。"""
    d = os.path.join(cache_root(), "stems", file_hash(src)[:16] + "_" + model)
    if os.path.exists(os.path.join(d, "other.wav")) and os.path.exists(os.path.join(d, "bass.wav")):
        print("前に分けた音を使います: " + d)
        return d
    work = d + ".work"
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    try:
        got = separate(src, model, py, work, on_progress)
        os.makedirs(d, exist_ok=True)
        # 使う 3 本だけ残す（ドラムと、変換した入力は残さない）。「前に分けた音がある」の目印にする other.wav を最後に置き、
        # 途中で止められても、歌の無い半端なものを使い回さないようにする
        for name in ("vocals.wav", "bass.wav", "other.wav"):
            if os.path.exists(os.path.join(got, name)):
                shutil.move(os.path.join(got, name), os.path.join(d, name))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("分けた音を保存しました: " + d)
    return d


# ---- 全体の流れ --------------------------------------------------------
def estimate(src, stems=None, cache=True, *, on_stage=None, beat_grid=None):
    """解析して、刻みごとの表示（ベースの音名・コード名・和音の鍵）を決める。stems は、分けた音のフォルダ（無ければ None）。
    cache が真なら、前に同じ曲・同じ分けた音で解析した結果があれば、それを使う。無ければ解析して保存する。
    on_stage(phase, pass_index=0) は、解析工程の開始を通知する関数（画面用）。"""
    if beat_grid is None:
        beat_grid = detect_tempo(src, include_repeat=True)
    if on_stage is not None:
        on_stage("key_checking_cache")
    path = analysis_path(src, stems) if cache else None
    if path and os.path.exists(path):
        try:
            with open(path, "rb") as f:
                e = pickle.load(f)
            e["stems"] = stems
            print("前の解析の結果を使います: " + path)
            return e
        except Exception:
            pass                                    # 壊れていたら、解析し直す
    e = (_estimate_separated(src, stems, beat_grid, on_stage=on_stage) if stems
         else _estimate(src, beat_grid=beat_grid, on_stage=on_stage))
    if path:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "wb") as f:
                pickle.dump(e, f, protocol=4)
            os.replace(path + ".tmp", path)
        except Exception as err:                    # 保存できなくても、動画は作る
            print("解析の結果を保存できませんでした: %s" % (err,))
    return e


def _estimate_separated(src, stems, beat_grid, *, on_stage=None):
    """分けた音を使うときの解析。1) 小節単位で 3 回以上の繰り返しを探す。2) その箇所どうしで分けた音の波を平均する。
    3) 平均した音から全部を読み直す。分けた音ではベースがはっきり取れるので、「コードが同じ間は構成音へ動いたベースを無視する」処理は使わない。"""
    e1 = _estimate(src, stems, repeats=True, on_stage=on_stage, beat_grid=beat_grid)
    if on_stage is not None:
        on_stage("key_matching_repeats")
    to_average = [sec for sec in e1["secs"] if len(sec["starts"]) >= REP_MIN]
    if not to_average:
        return _estimate(src, stems, secs=e1["secs"], hold=False, on_stage=on_stage, pass_index=1, beat_grid=beat_grid)
    tmp = tempfile.mkdtemp(prefix="keyvideo_avg_")
    try:
        average_stems(stems, to_average, e1["st"], tmp)
        e = _estimate(src, tmp, secs=e1["secs"], hold=False, on_stage=on_stage, pass_index=1, beat_grid=beat_grid)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    e["stems"] = stems
    return e


def _estimate(src, stems=None, secs=None, hold=True, repeats=False, *, on_stage=None, pass_index=0, beat_grid=None):
    """secs: セクションを外から与えるとき。hold: 構成音へ動いたベースを無視する処理を使うか。repeats: セクションを find_repeats で決めるか。"""
    if on_stage is not None:
        on_stage("key_reading_audio", pass_index)
    import librosa
    r = spectrum(src, beat_grid=beat_grid)
    rb = r                                          # ベースを読むための材料（分けた音が無ければ、元の音と同じ）
    if stems:
        if on_stage is not None:
            on_stage("key_reading_stems", pass_index)
        # 和音は other.wav（歌・ベース・ドラムを除いた伴奏）から、ベースは bass.wav から読む。拍と音の大きさは元の音から。
        ra = spectrum(os.path.join(stems, "other.wav"), check=False)
        rs = spectrum(os.path.join(stems, "bass.wav"), check=False)
        nfr = min(r["C"].shape[1], ra["C"].shape[1], rs["C"].shape[1])
        yb, _ = librosa.load(os.path.join(stems, "bass.wav"), sr=r["sr"], mono=True)
        rb = dict(r, C=rs["C"][:, :nfr], y_nokick=yb)
        r = dict(r, C=ra["C"][:, :nfr])
    if on_stage is not None:
        on_stage("key_tracking_bass", pass_index)
    bf = track_bass(rb)
    if on_stage is not None:
        on_stage("key_reading_chords", pass_index)
    st = grid(r)                                    # 刻みの境目の時刻
    G = len(st) - 1
    Cs, _, loud_s = step_spectrum(r, [], st)
    Cs_b = step_spectrum(rb, [], st)[0] if stems else Cs      # ベースの音色からの判定に使う、高さ別の強さ
    bass_s = bass_steps(bf, st)
    if secs is None:
        anchors = None
        if beat_grid is not None and len(beat_grid) > 3 and beat_grid[3] is not None:
            start, _, offset, _, _ = beat_grid[3]
            times = r["tbeat"]
            if times[0] <= start and start + offset <= times[-1]:
                anchors = [int(np.argmin(np.abs(times - t))) for t in (start, start + offset)]
        secs = (find_repeats(Cs, bass_s, r["phase"], anchors) if repeats
                else find_sections(Cs, bass_s, loud_s, anchors))
    secs = [dict(x) for x in secs]
    canon = unify(secs, [Cs, bass_s] + ([Cs_b] if stems else []))   # 同じセクションの箇所の音を重ねて平均する
    # 音の大きさは考えない: 刻みごとに 12 音名の強さの合計を 1 にそろえてから、区間で平均する。
    chw_s = wide_chroma(Cs)
    chw_s = chw_s / (chw_s.sum(axis=0, keepdims=True) + 1e-9)
    chh_s = wide_chroma(Cs, HIGH_LO)
    chh_s = chh_s / (chh_s.sum(axis=0, keepdims=True) + 1e-9)
    # 区間 = 半小節（2 拍）
    nbeat = len(r["tbeat"])
    bounds = sorted(set([0] + [b * Q for b in range(r["phase"], nbeat, 2)])) + [G]
    nseg = len(bounds) - 1
    seg = lambda A: np.array([A[:, bounds[i]:bounds[i + 1]].mean(axis=1) for i in range(nseg)]).T
    bw = np.array([bass_s[:, bounds[i]:bounds[i + 1]].sum(axis=1) for i in range(nseg)]).T
    chw, chh = seg(chw_s), seg(chh_s)
    seg_len = np.array([st[bounds[i + 1]] - st[bounds[i]] for i in range(nseg)])
    bpc_raw, npeak = bass_per_segment(bw, seg_len, Cs_b, bounds, bf["lo"], bf["hi"], bf["prof"])
    # コードが同じ間は、構成音へ動いたベースを無視する（分けた音を使うときは使わない）
    bpc, nhold = hold_chord_tone_bass(bpc_raw, chw) if hold else (bpc_raw.copy(), 0)
    cc, _ = chords_wide(chw, bpc, chh)
    key, key_names, scale_pcs = key_spellings(chw @ seg_len)
    names_by_chord = {c: chord_spellings(c, key_names, scale_pcs) for c in set(cc)}
    seg_names = [names_by_chord[c] for c in cc]
    seg_bass = [names[p] if p >= 0 else "" for p, names in zip(bpc, seg_names)]
    # 和音の鍵: オクターブに関係なく、鳴っている音名を拾う。鍵の位置は、その音名が主に C5 より下で鳴っていれば下のオクターブ、
    # C5 から上なら上のオクターブ（鍵の番号 0〜11 / 12〜23）。
    on12 = (chw_s >= NOTE_ON_REL * chw_s.max(axis=0, keepdims=True)).astype(float)
    cov12 = seg(on12)
    hi_s = wide_chroma(Cs, 72)
    lo12, hi12 = seg(wide_chroma(Cs) - hi_s), seg(hi_s)
    notes_g = []
    for i in range(nseg):
        v = cov12[:, i]
        pcs = [p for p in np.argsort(-v)[:NOTE_MAX] if v[p] >= NOTE_COVER]
        notes_g.append(tuple(sorted((int(p) + (12 if hi12[p, i] > lo12[p, i] else 0),
                                     round(0.55 + 0.45 * float((v[p] - NOTE_COVER) / (1 - NOTE_COVER)), 2)) for p in pcs)))

    def chord_label(i):          # コード名。ベースの音名が根音と違えば「/ベース」を付ける。はっきりしなければ空
        if cc[i] < 0:
            return ""
        root, kind = divmod(cc[i], len(KINDS))
        label = seg_names[i][root] + KINDS[kind][0]
        return label if bpc[i] < 0 or bpc[i] == root else label + "/" + seg_bass[i]
    seg_label = [chord_label(i) for i in range(nseg)]
    seg_of = np.repeat(np.arange(nseg), np.diff(bounds))[canon]      # 刻みごとの区間の番号（同じセクションは手本の箇所の区間）
    # 保存するので、あとで使わない大きな配列（波形）は外し、高さ別の強さは単精度にする。
    r = dict(dur=r["dur"], tempo=r["tempo"], tuning=r["tuning"], phase=r["phase"], tbeat=r["tbeat"], kick=r["kick"],
             sr=r["sr"], C=r["C"].astype(np.float32), beat_note=r.get("beat_note"))
    bf = dict(notes=bf["notes"], lo=bf["lo"], hi=bf["hi"], prof=bf["prof"])
    if stems and on_stage is not None:
        on_stage("key_tracking_melody", pass_index)
    return dict(r=r, bf=bf, st=st, G=G, bounds=bounds, nseg=nseg, secs=secs, stems=stems, vocal_m=vocal_track(stems, r["sr"]),
                notes=[notes_g[i] for i in seg_of], chords=[seg_label[i] for i in seg_of],
                seg_label=seg_label, seg_bass=seg_bass,
                key=key, key_names=key_names, bass_names=[seg_names[i] for i in seg_of],
                notes_g=notes_g, npeak=npeak, nhold=nhold)


def show(e):
    """解析の結果を表示する。"""
    r, bf = e["r"], e["bf"]
    print("長さ %.1f 秒, テンポ %.1f BPM, 拍 %d 個, 半小節 %d 個" % (r["dur"], r["tempo"], len(r["tbeat"]), e["nseg"]))
    print("推定した調: " + (e["key"] or "不明"))
    if r.get("beat_note"):
        print(r["beat_note"])
    if e["stems"]:
        print("分けた音を使う: " + e["stems"])
    print(kick_text(r["kick"]))
    in_sec = np.zeros(len(r["tbeat"]), dtype=bool)
    for i, sc in enumerate(e["secs"]):
        for s in sc["starts"]:
            in_sec[s:s + sc["L"]] = True
        print("セクション %s: 長さ %d 拍（%.1f 小節）, %d 回, 始まり %s" % (
            "コーラス" if i == 0 else chr(ord("A") + i - 1), sc["L"], sc["L"] / 4.0, len(sc["starts"]),
            ", ".join(mmss(r["tbeat"][s]) for s in sc["starts"])))
    print("どれかのセクションに入った拍: %.0f%%" % (in_sec.mean() * 100))
    nn = np.array([len(x) for x in e["notes_g"]])
    lab = e["seg_label"]
    print("ベースの音（単音追跡）: %d 個、合計 %.1f 秒。高さの範囲 MIDI %d〜%d。音色から決めた区間 %d 個、構成音として無視した区間 %d 個" % (
        len(bf["notes"]), sum(b - a for a, b, m in bf["notes"]), bf["lo"], bf["hi"], e["npeak"], e["nhold"]))
    print("コード名を表示する区間: %d / %d。そのうち分数コード %d 個。和音の鍵は平均 %.1f 個" % (
        sum(1 for s in lab if s), e["nseg"], sum(1 for s in lab if "/" in s), nn.mean()))
    print("ベース（半小節ごと）: " + " ".join(s or "-" for s in e["seg_bass"]))
    print("コード（半小節ごと）: " + " ".join(s or "-" for s in lab))


def render(cfg, dst, e, on_progress=None, progress=True):
    """mp4 を書き出す。戻り値は、音声データが元と一致したかどうか。on_progress(i, n) は、進み具合を受け取る関数（画面用）。"""
    import librosa
    src, r, st, G, bounds, nseg = cfg.input, e["r"], e["st"], e["G"], e["bounds"], e["nseg"]
    notes, chords = e["notes"], e["chords"]
    shape = nv.make_shape(cfg)
    bg = nv.apply_patches(nv.base_background(cfg), nv.text_patches(cfg))
    nv.preflight(src, bg, cfg.fps)
    res = nv.analyze(src, cfg.hf_lo, beat_grid=(r["tempo"], r["tbeat"], r["beat_note"]))
    nframes, frame_t, level = nv.report(res, cfg)
    theta = nv.swing_angle(frame_t, res["beats"], cfg.swing, res["tempo"])
    scale = nv.loudness_scale(frame_t, res["rms_t"], res["rms"], cfg.scale_min, cfg.scale_max)
    rgb = nv.level_to_rgb(level, cfg.note_colors)
    cidx = np.searchsorted(st, frame_t, side="right") - 1       # コマごとの刻みの番号（-1 は最初の拍より前）
    cidx[cidx >= G] = G - 1
    # 鍵盤の下の文字の色: 背景が暗ければ白、明るければ黒。背景の明るさは、画面全体の平均の輝度で見る。
    lum = float((bg.reshape(-1, 3).astype(np.float32) * np.array([0.299, 0.587, 0.114], dtype=np.float32)).sum(axis=1).mean())
    label_color = [255, 255, 255] if lum < 140 else [0, 0, 0]
    # ベースの鍵: オクターブは区別せず、音名の鍵を光らせる。ベースの文字は、光っている鍵の音名（鍵と文字が必ず一致する）。
    pstate, base = nv.pedal_states(e["bf"]["notes"], frame_t)
    pstate = np.where(pstate >= 0, (base + pstate) % 12, -1)
    width, height = nv.frame_size(cfg)
    keyboard_scale = width / nv.WIDTH
    center = (width / 2, height * K3_CY / nv.HEIGHT)
    L = layers(keyboard_scale)
    bx, by, brot = k3_edge_point(3.5, L, center, keyboard_scale)           # ベースの 1 オクターブの中央の、下の辺の上の点
    cx2, cy2, crot = k3_edge_point(CHORD_LABEL_POS, L, center, keyboard_scale)
    p_chord = {c: label_at(c, cx2, cy2, crot, label_color, cfg) for c in set(chords) if c}
    # 鍵の明るさ（鍵 x コマ）。和音の鍵は、その音名の実際の強さ（C3 から上の合計）に合わせて変える。強さは、その区間での最大を 1 とする。
    # 音が弱まると鍵も暗くなり、消えるときは NOTE_RELEASE 秒かけて消える。ベースの鍵は、追跡が切れたら BASS_RELEASE 秒で消える。
    Cf = r["C"]
    chf = np.zeros((12, Cf.shape[1]))
    fq = librosa.midi_to_hz(FMIN_MIDI + np.arange(Cf.shape[0]))
    vg = np.where((fq >= VOCAL_BAND[0]) & (fq <= VOCAL_BAND[1]), VOCAL_GAIN, 1.0)
    for b in range(UPPER_LO - FMIN_MIDI, Cf.shape[0]):
        chf[(b + FMIN_MIDI) % 12] += vg[b] * Cf[b]
    fi = np.clip(librosa.time_to_frames(frame_t, sr=r["sr"], hop_length=HOP), 0, chf.shape[1] - 1)
    sb = np.clip(librosa.time_to_frames(st[np.array(bounds)], sr=r["sr"], hop_length=HOP), 0, chf.shape[1])
    peak = np.array([chf[:, sb[a]:max(sb[a] + 1, sb[a + 1])].max(axis=1) for a in range(nseg)]).T + 1e-9
    seg_act = np.searchsorted(np.array(bounds), np.arange(G), side="right") - 1
    B = np.zeros((K3_NKEYS, nframes), dtype=np.float32)
    dn, db = np.exp(-1.0 / (cfg.fps * NOTE_RELEASE)), np.exp(-1.0 / (cfg.fps * BASS_RELEASE))
    prev = np.zeros(K3_NKEYS, dtype=np.float32)
    for i in range(nframes):
        tgt = np.zeros(K3_NKEYS, dtype=np.float32)
        if pstate[i] >= 0:
            tgt[int(pstate[i])] = 1.0
        j = int(cidx[i])
        if j >= 0:
            a = int(seg_act[j])
            for key_, inten in notes[j]:
                env = min(1.0, float(chf[key_ % 12, fi[i]] / peak[key_ % 12, a]))
                tgt[12 + key_] = inten * max(NOTE_ENV_FLOOR, env)
        prev[:12] = np.maximum(tgt[:12], prev[:12] * db)
        prev[12:] = np.maximum(tgt[12:], prev[12:] * dn)
        B[:, i] = prev
    # 主旋律の鍵: 分けた音があるときだけ。赤で光らせ、同じ鍵の和音の色より優先する。
    vkey, vinfo = vocal_keys(e.get("vocal_m"), frame_t, r["sr"])
    if vinfo:
        print(vinfo)
    Bv = np.zeros((K3_NKEYS, nframes), dtype=np.float32)
    dv_, prevv = np.exp(-1.0 / (cfg.fps * VOCAL_RELEASE)), np.zeros(K3_NKEYS, dtype=np.float32)
    for i in range(nframes):
        prevv *= dv_
        if vkey[i] >= 0:
            prevv[vkey[i]] = 1.0
        Bv[:, i] = prevv
    # 動画の最後は、鍵の光も文字も消していく（再生が終わったあと、最後のコマにコード名などが残らないように）。
    ramp = np.clip((nframes - 1 - np.arange(nframes)) / float(cfg.fps * END_FADE_S), 0.0, 1.0).astype(np.float32)
    B *= ramp[None, :]
    Bv *= ramp[None, :]
    # 鍵盤の下の文字の濃さ: 鍵の明るさに合わせる（鍵が暗くなると、文字も薄くなる）。
    chord_a = np.minimum(1.0, B[12:36].max(axis=0) / LABEL_FULL)
    bass_k = np.argmax(B[:12], axis=0)
    bass_a = np.minimum(1.0, B[:12].max(axis=0) / LABEL_FULL)
    bass_labels = [(e["bass_names"][j] if j >= 0 else e["key_names"])[k]
                   if alpha > 0.02 else "" for j, k, alpha in zip(cidx, bass_k, bass_a)]
    p_bass = {name: label_at(name, bx, by, brot, label_color, cfg) for name in set(bass_labels) if name}
    fade = lambda patches, al: [(y0, y1, x0, x1, pa * al, col) for y0, y1, x0, x1, pa, col in patches]
    print("ベースの鍵が光っているコマ: %.0f%%, 主旋律の鍵が光っているコマ: %.0f%%。鍵盤の下の文字は%s" % (
        np.mean(pstate >= 0) * 100, np.mean(vkey >= 0) * 100, "白" if lum < 140 else "黒"))

    front = getattr(cfg, "note_front", True)        # 音符を鍵盤の前に出すか（偽なら鍵盤の後ろで揺れる）

    def frames():
        for i in range(nframes):
            arr = bg.copy()
            crop, oy, ox = shape.crop(scale[i] * keyboard_scale, theta[i])
            if not front:
                arr = np.asarray(nv.paste_shape(arr, crop, oy, ox, rgb[i], cfg.note_y))
            comp = L["rgb"].copy()
            for k in np.where((B[:, i] > 0.02) | (Bv[:, i] > 0.02))[0]:
                y0, y1, x0, x1, d = L["deltas"][k]
                v = float(Bv[k, i])
                comp[y0:y1, x0:x1] += B[k, i] * (1.0 - v) * d
                if v > 0.02:
                    comp[y0:y1, x0:x1] += v * L["deltas_v"][k]
            paste_layer(arr, comp, L["a"], *center, L["anchor"])
            if front:
                arr = np.asarray(nv.paste_shape(arr, crop, oy, ox, rgb[i], cfg.note_y))
            if bass_labels[i]:
                nv.apply_patches(arr, fade(p_bass[bass_labels[i]], float(bass_a[i])))
            j = int(cidx[i])
            if j >= 0 and chords[j] and chord_a[i] > 0.02:
                nv.apply_patches(arr, fade(p_chord[chords[j]], float(chord_a[i])))
            yield arr

    try:
        md5_written = nv.write_mp4(src, dst, nframes, frames(), cfg.fps, progress=progress, on_progress=on_progress, size=nv.frame_size(cfg))
    except Exception:
        if os.path.exists(dst):
            os.remove(dst)
        raise
    adts = nv.is_adts(src)
    md5_src, md5_dst = nv.audio_md5(src, strip_adts=adts), nv.audio_md5(dst)
    ok = (nv.audio_md5(src) == md5_written) and (md5_src == md5_dst)
    print("書き出し: " + dst)
    print("音声データの md5  元: %s  出力: %s" % (md5_src, md5_dst))
    print("音声データは元と一致（再エンコードなし）" if ok else "音声データが元と一致しません")
    return ok


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("dry", "run"):
        print(__doc__)
        sys.exit(1)
    d = nv.default_config()
    ap = argparse.ArgumentParser(prog="keyvideo.py " + sys.argv[1])
    ap.add_argument("mode", choices=("dry", "run"))
    ap.add_argument("input")
    if sys.argv[1] == "run":
        ap.add_argument("output", nargs="?", default=None)
    ap.add_argument("--separate", action="store_true")
    ap.add_argument("--stems", default=None)
    ap.add_argument("--model", default=DEMUCS_MODEL)
    ap.add_argument("--demucs-python", default=sys.executable)
    ap.add_argument("--keep-stems", default=None)
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--title", default=None)
    ap.add_argument("--text", default=d.text)
    ap.add_argument("--font", default=d.font)
    ap.add_argument("--font-index", type=int, default=d.font_index)
    ap.add_argument("--font-weight", type=int, default=d.font_weight)
    ap.add_argument("--font-size", type=int, default=d.font_size)
    ap.add_argument("--title-size", type=int, default=d.title_size)
    ap.add_argument("--text-color", type=nv.rgb_arg, default=d.text_color)
    ap.add_argument("--title-color", type=nv.rgb_arg, default=d.title_color)
    ap.add_argument("--note-colors", type=nv.rgb_list_arg, default=d.note_colors)
    ap.add_argument("--bg", type=nv.rgb_arg, default=d.bg)
    ap.add_argument("--bg-image", default=None)
    ap.add_argument("--bg-fit", choices=nv.BG_FIT_MODES, default=d.bg_fit)
    ap.add_argument("--bg-dim", type=float, default=d.bg_dim)
    ap.add_argument("--aspect", choices=nv.FRAME_SIZES, default=d.aspect)
    ap.add_argument("--fps", type=int, default=d.fps)
    ap.add_argument("--lead-ms", type=float, default=d.lead_ms)
    ap.add_argument("--note-behind", action="store_true")
    a = ap.parse_args()
    if not os.path.exists(a.input):
        sys.exit("入力が見つからないので止めます: " + a.input)
    if a.separate and a.stems:
        sys.exit("--separate と --stems は、どちらか一方だけにしてください。")
    if a.stems and not (os.path.exists(os.path.join(a.stems, "other.wav")) and os.path.exists(os.path.join(a.stems, "bass.wav"))):
        sys.exit("--stems のフォルダに other.wav と bass.wav が見つからないので止めます: " + a.stems)
    dst = None
    if a.mode == "run":
        dst = a.output or (os.path.splitext(a.input)[0] + "_keyvideo.mp4")
        if os.path.exists(dst):
            sys.exit("出力が既にあるので止めます（上書きしません）: " + dst)
    kw = {k: v for k, v in vars(a).items() if k in vars(d)}
    kw["title"] = a.title if a.title is not None else os.path.splitext(os.path.basename(a.input))[0]
    kw["note_y"] = K3_NOTE_Y
    cfg = nv.default_config(**kw)
    cfg.note_front = not a.note_behind
    tmp = None
    try:
        beat_grid = detect_tempo(a.input, include_repeat=True)
        stems = a.stems
        if a.separate:
            if a.keep_stems:
                os.makedirs(a.keep_stems, exist_ok=True)
                stems = separate(a.input, a.model, a.demucs_python, a.keep_stems)
            elif a.no_cache:
                tmp = tempfile.mkdtemp(prefix="keyvideo_")
                stems = separate(a.input, a.model, a.demucs_python, tmp)
            else:
                stems = separate_cached(a.input, a.model, a.demucs_python)
        e = estimate(a.input, stems, cache=not a.no_cache, beat_grid=beat_grid)
        show(e)
        if a.mode == "dry":
            print("（試し実行。何も書いていません）")
            return
        if not render(cfg, dst, e):
            sys.exit(2)
        print("KEYVIDEO_DONE")
    except nv.NoteVideoError as err:
        sys.exit("止めます: %s" % (err,))
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
