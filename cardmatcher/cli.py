"""Command line: python -m cardmatcher <command>"""
import argparse
import queue
import shutil
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

import cv2

from . import config as cfgmod
from . import regions
from .library import imread


def cmd_scrape(a, cfg):
    from . import scrape

    if a.list_categories:
        return scrape.list_categories()
    if a.index:
        return scrape.download_index(cfgmod.resolve(cfg, "references"))
    if not a.category and not a.all_images:
        raise SystemExit("Use --index (cards + skins), --category NAME or --all-images")
    scrape.download(cfgmod.resolve(cfg, "references"), a.category, a.all_images, a.limit)


def cmd_build(a, cfg):
    """(Re)build the match index from data/references. Normally automatic."""
    from . import library

    refs, idx = cfgmod.resolve(cfg, "references"), cfgmod.resolve(cfg, "index")
    t = time.time()
    lib = library.build(refs, cfg, lambda i, n: print(f"{i}/{n}", end="\r"))
    lib.save(idx, cfg["blur_sigmas"])
    print(f"Index built: {len(lib.names)} images, {len(lib.unique)} card names, {time.time() - t:.1f}s")


def cmd_add(a, cfg):
    """Add/replace one reference image: python -m cardmatcher add "Red Pilot" file.png"""
    dest = cfgmod.resolve(cfg, "references")
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy(a.image, dest / f"{a.name}.png")
    print(f"Added '{a.name}'. The index rebuilds automatically on the next start.")


def _parse_client(s, img):
    if not s:
        return img
    x, y, w, h = (int(v) for v in s.split(","))
    return img[y:y + h, x:x + w]


def _load(cfg):
    from . import library
    from .matcher import Matcher
    from .ocr import OptionReader

    lib = library.ensure(cfg, cfgmod.resolve(cfg, "index"), cfgmod.resolve(cfg, "references"),
                         lambda i, n: print(f"building library {i}/{n}", end="\r"))
    return lib, Matcher(cfg, lib), OptionReader(lib.unique, cfg["ocr"]["min_match"])


def cmd_match(a, cfg):
    """Offline: run the full pipeline on a screenshot file."""
    lib, matcher, reader = _load(cfg)
    frame = _parse_client(a.client, imread(a.screenshot))
    card = regions.get_card(frame, cfg)
    q, scores = matcher.query(card)
    hint = matcher.hint(scores, 5)
    print("Closest cards in the whole library:", ", ".join(f"{n} {s:.2f}" for n, s in hint))
    if a.options:
        names = [(t.strip(), reader.snap(t.strip())) for t in a.options.split(",")]
    else:
        reader.load()
        if reader.error:
            raise SystemExit(f"OCR unavailable: {reader.error}")
        names = reader.read_options(regions.get_options(frame, cfg))
    _print(matcher.rank(scores, names, hint))


def _print(res):
    for i, o in enumerate(res.options):
        s = f"{o.score:.3f}" if o.score is not None else "  ?  "
        print(f"{'>>' if i == res.best else '  '} {s}  {o.name or o.text or '-'}")
    if res.best is not None:
        print(f"\nSuggestion: {res.options[res.best].name} (button {res.best + 1}, margin {res.margin:.3f})")


def cmd_debug_crops(a, cfg):
    """Save the card + option crops from a screenshot so you can check the regions."""
    frame = _parse_client(a.client, imread(a.screenshot))
    cv2.imwrite("debug_card.png", regions.get_card(frame, cfg))
    for i, o in enumerate(regions.get_options(frame, cfg)):
        cv2.imwrite(f"debug_option{i + 1}.png", o)
    print("Wrote debug_card.png and debug_option1-4.png")


def cmd_calibrate(a, cfg):
    """Draw the card box, then the 4 option boxes, on a screenshot of the quiz."""
    from .capture import Grabber

    frame = imread(a.screenshot) if a.screenshot else Grabber(cfg).grab()
    h, w = frame.shape[:2]

    def pick(title):
        x, y, bw, bh = cv2.selectROI(title, frame, showCrosshair=False)
        cv2.destroyAllWindows()
        return [round(x / w, 4), round(y / h, 4), round((x + bw) / w, 4), round((y + bh) / h, 4)]

    cfg["regions"]["card"] = pick("Select the BLURRED CARD, press ENTER")
    cfg["regions"]["options"] = [pick(f"Select option {i}, press ENTER (1=top-left, 2=top-right, 3=bottom-left, 4=bottom-right)")
                                 for i in range(1, 5)]
    cfgmod.save(cfg)
    print(f"Saved regions to {cfgmod.CONFIG_PATH}")


def cmd_live(a, cfg):
    from .matcher import Result

    latest = queue.Queue(maxsize=1)

    def publish(res):
        if latest.full():
            try:
                latest.get_nowait()
            except queue.Empty:
                pass
        latest.put(res)

    def worker():
        try:
            run_worker(cfg, publish, a.console)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            publish(Result(status="Error - see the console window"))

    state = {"res": Result(status="Starting...")}

    def poll():
        try:
            state["res"] = latest.get_nowait()
        except queue.Empty:
            pass
        return state["res"]

    threading.Thread(target=worker, daemon=True).start()
    if a.console:
        while True:
            time.sleep(1)
    from .overlay import Overlay

    Overlay().run(poll)          # window appears immediately; everything else loads in the background


def _green_index(opt_imgs):
    """Index of the single green (= correct) button on the reveal screen, else None."""
    import numpy as np

    greens = []
    for i, o in enumerate(opt_imgs):
        h, w = o.shape[:2]
        edge = np.concatenate([o[int(h * .12):int(h * .20), int(w * .1):int(w * .9)].reshape(-1, 3),
                               o[int(h * .80):int(h * .88), int(w * .1):int(w * .9)].reshape(-1, 3)])
        b, g, r = edge.mean(0)
        if g > r + 35 and g > b + 35:
            greens.append(i)
    return greens[0] if len(greens) == 1 else None


def _save_png(path, img):
    ok, buf = cv2.imencode(".png", img)
    if ok:
        buf.tofile(str(path))


def run_worker(cfg, publish, console):
    import re

    from . import features, library
    from .capture import Grabber
    from .library import squash
    from .matcher import Matcher, Result
    from .ocr import OptionReader

    t_start = time.time()
    publish(Result(status="Loading cards..."))
    refs_dir, idx_dir = cfgmod.resolve(cfg, "references"), cfgmod.resolve(cfg, "index")
    lib = library.ensure(cfg, idx_dir, refs_dir,
                         lambda i, n: publish(Result(status=f"Building library {i}/{n} (first run only)...")))
    matcher = Matcher(cfg, lib)
    reader = OptionReader(lib.unique, cfg["ocr"]["min_match"])
    threading.Thread(target=reader.load, daemon=True).start()   # OCR loads while card matching already works
    print(f"Library ready: {len(lib.names)} images / {len(lib.unique)} names in {time.time() - t_start:.1f}s", flush=True)

    grab = Grabber(cfg)             # mss must be created in the thread that uses it
    box = regions.union_box(cfg)    # only grab the part of the screen we need
    lcfg = regions.localize(cfg, box)
    sharp_thr, thr = cfg["sharp_threshold"], cfg["change_threshold"]
    ocr_exec = ThreadPoolExecutor(max_workers=1)     # OCR never blocks the screen loop
    learn_exec = ThreadPoolExecutor(max_workers=1)   # reveal screen: accuracy + learning new cards
    stats = {"right": 0, "total": 0}

    last_card = last_masks = prev_fp = None
    scores = hint = opt_names = last_res = None
    round_opt_imgs = None
    round_id = learned_round = 0
    need_ocr = False
    pending = None                                   # (future, round id, start time)
    t_change = None                                  # when the card first changed (for honest latency)
    green_since = None
    q_sharp = 4.0
    loading_shown = False
    publish(Result(status="Waiting for a round..."))

    def lat_text():
        parts = []
        if t_change:
            parts.append(f"+{time.perf_counter() - t_change:.1f}s")
        if stats["total"]:
            parts.append(f"{stats['right']}/{stats['total']} right")
        return "  ".join(parts)

    def learn_job(green, q_imgs, card_full, res, hint_top):
        try:
            reader.ready.wait(60)
            names = reader.read_options(q_imgs)
            text, name = names[green]
            correct = name or re.sub(r"[^A-Za-z0-9 '()\-]", "", text).strip()
            if len(correct) < 3:
                return
            if res is not None and res.best is not None:
                right = res.best == green
            else:
                right = bool(hint_top) and squash(hint_top) == squash(correct)
            stats["total"] += 1
            stats["right"] += int(right)
            if not name:
                reader.remember(q_imgs[green], text, correct)
            score = res.options[green].score if res is not None and res.options else None
            in_lib = matcher.library.index_of(correct) is not None
            added = ""
            if card_full is not None and ((not in_lib) or (not right) or score is None or score < 0.7):
                safe = re.sub(r'[\\/:*?"<>|]', "", correct).strip()
                seen = [f for f in library.list_files(refs_dir) if f.startswith(f"{safe}__seen")]
                if len(seen) < 3:
                    fname = f"{safe}__seen{len(seen) + 1}.png"
                    _save_png(refs_dir / fname, card_full)
                    new_lib = library.add_image(matcher.library, refs_dir, fname, cfg)
                    matcher.swap_library(new_lib)
                    reader.add_name(correct)
                    new_lib.save(idx_dir, cfg["blur_sigmas"])
                    added = f" | learned {fname}"
            print(f"[learn] correct={correct} | ours={hint_top if res is None else ((res.options[res.best].name or res.options[res.best].text) if res.best is not None else None)} "
                  f"| {'RIGHT' if right else 'WRONG'} | session {stats['right']}/{stats['total']}{added}", flush=True)
        except Exception:  # noqa: BLE001
            traceback.print_exc()

    while True:
        now = time.perf_counter()
        frame = grab.grab(box)
        card = regions.get_card(frame, lcfg)
        opt_imgs = regions.get_options(frame, lcfg)
        masks = [regions.text_mask(o) for o in opt_imgs]
        sharp = features.sharpness(card)
        fp_any = regions.fingerprint(card)
        if prev_fp is not None and regions.changed(fp_any, prev_fp, thr) and t_change is None:
            t_change = now
        prev_fp = fp_any
        green = _green_index(opt_imgs)
        quiz = sum(float(m.mean()) > 0.01 for m in masks) >= 3      # >=3 buttons with white text = question phase

        if green is not None:                                       # ---- reveal screen: the game tells us the answer
            green_since = green_since or now
            t_change = None
            last_masks = None                                       # whatever comes next is a new round
            sharp_enough = sharp > max(40.0, 8 * q_sharp)
            if round_id > learned_round and round_opt_imgs is not None and (sharp_enough or now - green_since > 1.5):
                learned_round = round_id
                full = None
                if sharp_enough:
                    full = regions.inset(regions.crop(frame, lcfg["regions"]["card"]), cfg["card_inset"]).copy()
                learn_exec.submit(learn_job, green, round_opt_imgs, full, last_res, hint[0][0] if hint else None)
        else:
            green_since = None

        if green is None and quiz and sharp < sharp_thr:            # ---- question screen: blurred card
            card_ok = float(card.std()) > 8                         # not an empty / still-loading card
            card_fp = fp_any
            text_new = last_masks is None or any(regions.text_changed(x, y) for x, y in zip(masks, last_masks))
            if text_new:                                            # a new round: forget the old one completely
                round_id += 1
                scores = hint = opt_names = last_res = None
                round_opt_imgs = [o.copy() for o in opt_imgs]
                need_ocr, pending, loading_shown = True, None, False
                q_sharp = max(sharp, 1.0)
            card_new = regions.changed(card_fp, last_card, thr)
            if not card_ok:
                if not loading_shown:
                    publish(Result(status="Card loading..."))
                    loading_shown = True
            elif text_new or card_new or scores is None:
                _, scores = matcher.query(card)
                hint = matcher.hint(scores)
                q_sharp = max(sharp, 1.0)
                res = matcher.rank(scores, opt_names, hint) if opt_names else Result(hint=hint)
                res.ms = lat_text()
                last_res = res if res.options else last_res
                publish(res)
                if not opt_names and hint[0][1] >= 0.6:             # repeat card? its button picture may be cached
                    cached = reader.cached(opt_imgs)
                    sq = squash(hint[0][0])
                    if any(c and squash(c[1]) == sq for c in cached):
                        quick = matcher.rank(scores, [c or ("", None) for c in cached], hint)
                        if quick.best is not None and squash(quick.options[quick.best].name or "") == sq:
                            quick.ms = lat_text()
                            last_res = quick
                            publish(quick)
            if need_ocr and reader.ready.is_set():
                pending = (ocr_exec.submit(reader.read_options, opt_imgs), round_id, time.perf_counter())
                need_ocr = False
            last_card, last_masks = card_fp, masks

        if pending is not None and pending[0].done():
            fut, rid, ts = pending
            pending = None
            if rid == round_id:                                     # drop results that belong to an older round
                opt_names = fut.result()
                if scores is not None:
                    res = matcher.rank(scores, opt_names, hint)
                    res.ms = lat_text()
                    last_res = res
                    publish(res)
                    if console:
                        _print(res)
        time.sleep(cfg["poll_seconds"])


def main():
    cfg = cfgmod.load()
    p = argparse.ArgumentParser(prog="cardmatcher", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scrape", help="download card images from the wiki")
    s.add_argument("--index", action="store_true", help="every card (Card Index) and skin (Skin Index page)")
    s.add_argument("--category")
    s.add_argument("--all-images", action="store_true")
    s.add_argument("--list-categories", action="store_true")
    s.add_argument("--limit", type=int)
    s.set_defaults(fn=cmd_scrape)

    s = sub.add_parser("build", help="rebuild the match index (normally automatic)")
    s.set_defaults(fn=cmd_build)

    s = sub.add_parser("add", help="add one reference card image")
    s.add_argument("name")
    s.add_argument("image")
    s.set_defaults(fn=cmd_add)

    s = sub.add_parser("match", help="offline: suggest an answer from a screenshot file")
    s.add_argument("screenshot")
    s.add_argument("--client", help="x,y,w,h of the game area inside the screenshot (default: whole image)")
    s.add_argument("--options", help="skip OCR: comma-separated option names")
    s.set_defaults(fn=cmd_match)

    s = sub.add_parser("debug-crops", help="save the crops the tool would use")
    s.add_argument("screenshot")
    s.add_argument("--client")
    s.set_defaults(fn=cmd_debug_crops)

    s = sub.add_parser("calibrate", help="pick the screen regions with the mouse")
    s.add_argument("--screenshot")
    s.set_defaults(fn=cmd_calibrate)

    s = sub.add_parser("live", help="watch the screen and show suggestions")
    s.add_argument("--console", action="store_true", help="print instead of the overlay")
    s.set_defaults(fn=cmd_live)

    a = p.parse_args()
    a.fn(a, cfg)
