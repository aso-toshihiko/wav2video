#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
ブラウザの画面（notevideo_web.py）が裏で起動する、動画作りの本体。人が直接使うものではない。

画面とは別のプロセスで動くので、画面の「止める」ボタンでいつでも止められ、
画面の設定を変えても、作っている途中の動画には影響しない。

  python notevideo_job.py run <作業フォルダ>     # 本番。<作業フォルダ>/job.pkl の設定で動画を作る

進み具合は <作業フォルダ>/status.json に、表示は <作業フォルダ>/log.txt に書く。
引数が違うときは、この説明を表示して何もしない。
"""
import contextlib
import json
import os
import pickle
import sys
import time
import traceback


def put(jobdir, _must=False, **kw):
    """進み具合を書く（書きかけを画面が読まないよう、別名で書いてから置き換える）。
    Windows では、画面がちょうど読んでいる最中だと置き換えに失敗する（別のプロセスが使用中）。そのときは少し待ってやり直す。
    進み具合（_must が偽）は表示のためだけなので、やり直しても駄目ならその回は書かずに進む。終わりの知らせ（_must が真）は長めに粘る。"""
    path = os.path.join(jobdir, "status.json")
    tries, last = (100 if _must else 10), None
    for k in range(tries):
        try:
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(kw, f)
            os.replace(path + ".tmp", path)
            return True
        except OSError as e:
            last = e
            time.sleep(0.05)
    if _must:
        raise last
    return False


def main():
    if len(sys.argv) != 3 or sys.argv[1] != "run":
        print(__doc__)
        return 2
    jobdir = sys.argv[2]
    with open(os.path.join(jobdir, "job.pkl"), "rb") as f:
        job = pickle.load(f)
    cfg, dst = job["cfg"], job["dst"]
    put(jobdir, stage="starting")
    import notevideo as nv
    tempo = None

    def update(**status):
        put(jobdir, tempo=tempo, **status)

    on_frames = lambda i, n: update(stage="frames", i=int(i), n=int(n))
    try:
        with open(os.path.join(jobdir, "log.txt"), "w", encoding="utf-8") as log, contextlib.redirect_stdout(log):
            if job["mode"] == "keys":
                import keyvideo as kv
                update(stage="detecting_tempo")
                beat_grid = kv.detect_tempo(cfg.input, include_repeat=True)
                tempo = beat_grid[0]
                stems = None
                if job["use_sep"]:
                    update(stage="separating", f=0.0)
                    stems = kv.separate_cached(cfg.input, job["sep_model"], job["demucs_py"],
                                               on_progress=lambda f: update(stage="separating", f=float(f)))
                phases = ["key_reading_audio", "key_tracking_bass", "key_reading_chords"]
                if stems:
                    phases.insert(1, "key_reading_stems")
                    phases.append("key_tracking_melody")
                steps = [("key_checking_cache", 0)] + [(phase, 0) for phase in phases]
                if stems:
                    steps += [("key_matching_repeats", 0)] + [(phase, 1) for phase in phases]

                def on_key_stage(phase, pass_index=0):
                    update(stage="key_analysis", phase=phase,
                           i=steps.index((phase, pass_index)), n=len(steps))

                est = kv.estimate(cfg.input, stems, on_stage=on_key_stage, beat_grid=beat_grid)
                kv.show(est)
                update(stage="analyzing")
                ok = kv.render(cfg, dst, est, on_progress=on_frames, progress=False)
            else:
                update(stage="detecting_tempo")
                beat_grid = nv.detect_beats(cfg.input)
                tempo = beat_grid[0]
                update(stage="analyzing")
                ok = nv.render(cfg, dst, progress=False, on_progress=on_frames, beat_grid=beat_grid)["ok"]
        update(_must=True, stage="done", ok=bool(ok))
        return 0
    except nv.NoteVideoError as e:
        put(jobdir, _must=True, stage="error", message=str(e))
    except Exception as e:      # 想定外の失敗も画面に出す。どこで止まったかは err.txt に残す（画面の「詳細」に出る）
        traceback.print_exc(file=sys.stderr)
        sys.stderr.flush()
        put(jobdir, _must=True, stage="error", message=repr(e))
    return 1


if __name__ == "__main__":
    sys.exit(main())
