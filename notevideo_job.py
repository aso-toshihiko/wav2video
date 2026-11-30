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


def put(jobdir, **kw):
    """進み具合を書く（書きかけを画面が読まないよう、別名で書いてから置き換える）。"""
    path = os.path.join(jobdir, "status.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(kw, f)
    os.replace(path + ".tmp", path)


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
    on_frames = lambda i, n: put(jobdir, stage="frames", i=int(i), n=int(n))
    try:
        with open(os.path.join(jobdir, "log.txt"), "w", encoding="utf-8") as log, contextlib.redirect_stdout(log):
            if job["mode"] == "keys":
                import keyvideo as kv
                stems = None
                if job["use_sep"]:
                    put(jobdir, stage="separating", f=0.0)
                    stems = kv.separate_cached(cfg.input, job["sep_model"], job["demucs_py"],
                                               on_progress=lambda f: put(jobdir, stage="separating", f=float(f)))
                put(jobdir, stage="estimating")
                est = kv.estimate(cfg.input, stems)
                kv.show(est)
                put(jobdir, stage="analyzing")
                ok = kv.render(cfg, dst, est, on_progress=on_frames, progress=False)
            else:
                put(jobdir, stage="analyzing")
                ok = nv.render(cfg, dst, progress=False, on_progress=on_frames)["ok"]
        put(jobdir, stage="done", ok=bool(ok))
        return 0
    except nv.NoteVideoError as e:
        put(jobdir, stage="error", message=str(e))
    except Exception as e:      # 想定外の失敗も画面に出す
        put(jobdir, stage="error", message=repr(e))
    return 1


if __name__ == "__main__":
    sys.exit(main())
