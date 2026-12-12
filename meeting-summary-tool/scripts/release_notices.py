"""설치된 배포본의 고지문을 모은다. 네트워크에 연결하거나 모듈을 실행하지 않는다."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from importlib import metadata
from pathlib import Path

# 고지문을 포함하지 않은 두 Windows wheel의 배포 태그 원본이다.
SUPPLEMENTS = {
    ("ctranslate2", "4.9.2"): (
        "CTranslate2.LICENSE",
        "54aa79d9fe3c09e67a16dcd95b9e88676405a6ec174efda31036983cf7672ecb",
        "https://github.com/OpenNMT/CTranslate2/blob/v4.9.2/LICENSE",
    ),
    ("tokenizers", "0.23.3"): (
        "tokenizers.LICENSE",
        "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4",
        "https://github.com/huggingface/tokenizers/blob/v0.23.3/LICENSE",
    ),
}


def notice(entry):
    path = Path(entry)
    name = path.name.lower()
    return (
        not path.is_absolute()
        and ".." not in path.parts
        and name.endswith(
            (
                ".txt",
                ".md",
                ".rst",
                ".terms",
                ".python",
                "license",
                "licence",
                "copying",
                "notice",
                "copyright",
            )
        )
        and (
            name.startswith(("licen", "notice", "copying", "authors", "copyright"))
            or "thirdpartynotice" in name
        )
    )


def write(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError("기존 고지문과 다릅니다. 새 출력 경로를 지정하세요.")
    else:
        with path.open("xb") as file:
            file.write(data)


def collect(destination, site=None):
    dest = Path(destination)
    extras = Path(__file__).resolve().parent / "upstream"
    inventory = []
    installed = (
        metadata.distributions(path=[str(site)]) if site else metadata.distributions()
    )
    for d in sorted(installed, key=lambda item: item.name.casefold()):
        key = d.name.lower().replace("_", "-")
        if not re.fullmatch("[a-z0-9_.-]+", key):
            raise ValueError("배포 이름 확인 필요")
        files = []
        for entry in d.files or []:
            if not notice(entry):
                continue
            resource = Path(d.locate_file(entry))
            if not resource.is_file():
                continue
            data = resource.read_bytes()
            if b"\0" in data:
                continue
            relative = Path("Lib/site-packages") / entry
            write(dest / relative, data)
            files.append(relative.as_posix())
        row = {"name": d.name, "version": d.version, "notices": sorted(files)}
        fallback = SUPPLEMENTS.get((key, d.version))
        if fallback:
            name, digest, link = fallback
            content = (extras / name).read_bytes().replace(b"\r\n", b"\n")
            if hashlib.sha256(content).hexdigest() != digest:
                raise ValueError("동봉한 원본 고지문의 체크섬이 다릅니다.")
            write(dest / "upstream" / name, content)
            row["notices"].append("upstream/" + name)
            row["upstream"] = link
        if not row["notices"]:
            print(f"별도 고지 확인 필요 · {key} {d.version}", file=sys.stderr)
        inventory.append(row)
    if site is None:
        for rel in [
            "LICENSE.txt",
            "tcl/tcl8.6/license.terms",
            "tcl/tk8.6/license.terms",
        ]:
            original = Path(sys.base_prefix) / rel
            if original.is_file():
                write(dest / rel, original.read_bytes())
    write(
        dest / "build-environment.json",
        (json.dumps(inventory, indent=2, ensure_ascii=False) + "\n").encode(),
    )
    return inventory


def main():
    ap = argparse.ArgumentParser(
        description="빌드 환경의 고지문을 새 배포 폴더에 수집합니다."
    )
    ap.add_argument("destination", type=Path)
    ap.add_argument("--site", type=Path, help="오프라인 검증용 패키지 폴더")
    opt = ap.parse_args()
    if opt.site and not opt.site.is_dir():
        ap.error("패키지 폴더를 확인하세요.")
    data = collect(opt.destination, opt.site)
    print(f"빌드 환경 {len(data)}개 패키지의 고지 목록을 작성했습니다.")


if __name__ == "__main__":
    main()
