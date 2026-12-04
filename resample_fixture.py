import argparse
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from desk.http_app import build_handler, open_workspace
from tests.http_fixture import WALL, Workshop, checked


SAMPLE = Path(__file__).resolve().with_name("resample-sample.json")


def serve(host, port, yi_port, directory):
    workspace = open_workspace(directory, SAMPLE)
    with (ThreadingHTTPServer((host, port), build_handler(workspace, "jia")) as jia,
          ThreadingHTTPServer((host, yi_port), build_handler(workspace, "yi")) as yi):
        thread = Thread(target=yi.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            for desk, server in (("jia", jia), ("yi", yi)):
                print(f"{desk} http://{host}:{server.server_port}/walls/{WALL}", flush=True)
            jia.serve_forever(poll_interval=0.1)
        except KeyboardInterrupt:
            pass
        finally:
            yi.shutdown()
            thread.join()


def demo():
    with TemporaryDirectory(prefix="mural-resample-") as directory, Workshop(directory, SAMPLE) as wall:
        for cell in ("A", "B", "C"):
            checked(wall.source.edit(cell, {"black": 2, "blue": 1}), 201)
        checked(wall.declare(("B",)), 200)
        transfer = checked(wall.deliver(wall.material("B")), 200).value
        if transfer["status"] != "taken_over":
            raise AssertionError("乙台未接手 B")
        proof = checked(wall.freeze(), 201).value
        proof_path = "/proofs/" + proof["number"]
        readback = checked(wall.target.request(proof_path), 200).value
        rows = {row["cell"]: row for row in readback["cells"]}
        if (readback != proof or rows["A"]["desk"] != "jia" or rows["B"]["desk"] != "yi"
                or any(rows[cell]["rgb"] != [0, 0, 60] for cell in ("A", "B"))
                or rows["B"]["origin"] != transfer["receipt"]["bases"]["B"]["origin"]):
            raise AssertionError("复样用原定稿的格色、责任台或出处不符")
        inputs = {
            "proof": proof["number"],
            "cups": {"jia": {"cell": "A", "base": {"black": 1}},
                     "yi": {"cell": "B", "base": {"pale": 1}}},
            "stock": {"black": 1, "blue": 1, "pale": 3},
        }
        opened = checked(wall.source.request("/resample-rounds", data=inputs), 201).value
        number = opened["round"]
        rejected = wall.source.request(f"/resample-rounds/{number}/mixes", data={
            "desk": "jia", "operation": "J1", "add": {"black": 1, "blue": 1}})
        if rejected.status != 409:
            raise AssertionError("甲的越界追加应被挡下")
        held = checked(wall.source.request(f"/resample-rounds/{number}"), 200).value
        if held["remaining"] != opened["remaining"]:
            raise AssertionError("挡办不应耗用共料")
        jia = checked(wall.source.request(f"/resample-rounds/{number}/mixes", data={
            "desk": "jia", "operation": "J1", "add": {"pale": 2}}), 201).value
        early = wall.source.request("/resamples", data={"round": number})
        if early.status != 409:
            raise AssertionError("只办一杯时不应出复样")
        yi = checked(wall.target.request(f"/resample-rounds/{number}/mixes", data={
            "desk": "yi", "operation": "Y1", "add": {"black": 1, "pale": 1}}), 201).value
        signed = checked(wall.source.request("/resamples", data={"round": number}), 201).value
        read = checked(wall.target.request(f"/resamples/{signed['number']}"), 200).value
        if read != signed:
            raise AssertionError("复样读回与原号不符")
        print(json.dumps({"proof": readback, "round_input": inputs, "round": opened,
                          "jia_mix": jia, "yi_mix": yi, "resample": read},
                        ensure_ascii=False, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description="松柏共绘墙复样样例")
    commands = parser.add_subparsers(dest="command", required=True)
    server = commands.add_parser("serve", help="启动两台工作台")
    server.add_argument("--host", choices=("127.0.0.1",), default="127.0.0.1")
    server.add_argument("--port", type=int, default=8761)
    server.add_argument("--yi-port", type=int, default=0)
    server.add_argument("--data-dir", type=Path, default=Path(".pointwise-resample"))
    commands.add_parser("demo", help="用原网页流程生成复样用定稿")
    args = parser.parse_args(argv)
    if args.command == "serve":
        serve(args.host, args.port, args.yi_port, args.data_dir)
    else:
        demo()


if __name__ == "__main__":
    main()
