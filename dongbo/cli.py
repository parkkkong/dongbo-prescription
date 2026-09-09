"""dongbo CLI — build / show / herbs / symptoms / similar / stats / eval."""
from __future__ import annotations

import argparse
import json
import sys


def _cmd_build(args):
    import time
    from dataclasses import asdict

    from .pipeline import build
    from .vector import build_and_save
    from .buildlog import write_build_log

    t0 = time.time()
    st = build()
    herb, sym = build_and_save()
    dt = time.time() - t0
    from .evaluate import self_rank_eval
    ev = self_rank_eval()
    write_build_log(st, ev, dt)
    print(json.dumps({**asdict(st), "eval": ev, "seconds": round(dt, 1)},
                     ensure_ascii=False, indent=2))


def _cmd_show(args):
    from .search import Store
    d = Store().get_prescription(args.ident)
    if not d:
        print("(없음)")
        return
    print(f"[{d['id']}] {d['name_ko']} {d['name_hanja'] or ''}  《{d['mun']}ː{d['jeung']}》")
    print(f"  적응증: {d['indication_text']}")
    print(f"  조제법: {d['prep_method']}")
    print(f"  출전: {d['source_ref']}   원문위치: {d['source_location']} (line {d['source_md_line']})")
    print("  약재:")
    for h in d["herbs"]:
        tag = f" [{h['category']}]" if h.get("category") else ""
        hj = f"({h['hanja']})" if h.get("hanja") else ""
        print(f"    - {h['herb_id']:10s} {hj:8s} {h['surface']:8s} susi={h['susi'] or '-':10s} "
              f"{h['dose_text'] or '-':8s} ratio={h['dose_ratio']}{tag}")
    print("  병증/변증:", ", ".join(f"{s['surface']}→{s['term_id']}({s['source']})" for s in d["symptoms"]))
    if d["links"]:
        print("  링크:", ", ".join(f"{l['relation']}→{l['to_ref']}" for l in d["links"]))
    if d["backlinks"]:
        print("  역링크:", ", ".join(f"{b['from_id']} ({b['relation']})" for b in d["backlinks"]))


def _cmd_herbs(args):
    from .search import Store
    hits, unresolved, q = Store().by_herbs(args.tokens, k=args.k)
    if unresolved:
        print(f"(해석 실패: {unresolved})", file=sys.stderr)
    print(f"쿼리 term: {list(q)}")
    for h in hits:
        print(f"  {h.score:.4f}  {h.name_ko} {h.name_hanja or ''}  《{h.mun}ː{h.jeung}》  [{h.presc_id}]")


def _cmd_symptoms(args):
    from .search import Store
    hits, unresolved, q = Store().by_symptoms(args.tokens, k=args.k)
    if unresolved:
        print(f"(해석 실패: {unresolved})", file=sys.stderr)
    print(f"쿼리 term: {list(q)}")
    for h in hits:
        print(f"  {h.score:.4f}  {h.name_ko} {h.name_hanja or ''}  《{h.mun}ː{h.jeung}》  [{h.presc_id}]")


def _cmd_similar(args):
    from .search import Store
    for h in Store().similar_to(args.ident, space=args.space, k=args.k):
        print(f"  {h.score:.4f}  {h.name_ko} {h.name_hanja or ''}  《{h.mun}ː{h.jeung}》  [{h.presc_id}]")


def _cmd_stats(args):
    from .search import Store
    print(json.dumps(Store().stats(), ensure_ascii=False, indent=2))


def _cmd_herb(args):
    from .search import Store
    d = Store().herb_info(args.token)
    if not d:
        print("(없음)")
        return
    print(json.dumps(d, ensure_ascii=False, indent=2))


def _cmd_eval(args):
    from .evaluate import self_rank_eval
    print(json.dumps(self_rank_eval(sample=args.sample), ensure_ascii=False, indent=2))


def _cmd_serve(args):
    import uvicorn
    print(f"http://{args.host}:{args.port}  (Ctrl+C 종료)")
    uvicorn.run("dongbo.api:app", host=args.host, port=args.port, reload=args.reload)


def main(argv=None):
    p = argparse.ArgumentParser(prog="dongbo", description="동의보감 처방 벡터 DB")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("build", help="XML→DB→벡터 전체 빌드").set_defaults(fn=_cmd_build)

    s = sub.add_parser("show", help="처방 상세")
    s.add_argument("ident")
    s.set_defaults(fn=_cmd_show)

    s = sub.add_parser("herbs", help="약재→처방 검색")
    s.add_argument("tokens", nargs="+")
    s.add_argument("-k", type=int, default=10)
    s.set_defaults(fn=_cmd_herbs)

    s = sub.add_parser("symptoms", help="병증→처방 검색")
    s.add_argument("tokens", nargs="+")
    s.add_argument("-k", type=int, default=10)
    s.set_defaults(fn=_cmd_symptoms)

    s = sub.add_parser("similar", help="유사 처방")
    s.add_argument("ident")
    s.add_argument("--space", choices=["herbs", "symptoms"], default="herbs")
    s.add_argument("-k", type=int, default=10)
    s.set_defaults(fn=_cmd_similar)

    sub.add_parser("stats", help="DB 통계").set_defaults(fn=_cmd_stats)

    s = sub.add_parser("herb", help="약재 메타데이터")
    s.add_argument("token")
    s.set_defaults(fn=_cmd_herb)

    s = sub.add_parser("eval", help="self-rank 회귀 평가")
    s.add_argument("--sample", type=int, default=0)
    s.set_defaults(fn=_cmd_eval)

    s = sub.add_parser("serve", help="웹 UI + REST API 서버")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--reload", action="store_true")
    s.set_defaults(fn=_cmd_serve)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
