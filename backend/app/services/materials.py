from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile, ZipFile
import zlib
from xml.etree import ElementTree

from app.adapters.engine.materials import transfer
from app.repositories.project import now
from app.repositories.requirements import Requirements, require, encode, found

MEDIA = {"text": "text/plain", "txt": "text/plain", "md": "text/markdown",
         "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "pdf": "application/pdf",
         "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def check_content(kind, data):
    try:
        if kind in ("text", "md", "txt"):
            valid = bool(data.decode("utf-8-sig").strip()) and b"\0" not in data
        elif kind == "pdf":
            valid = data.startswith(b"%PDF-") and b"%%EOF" in data[-1024:]
        elif kind == "png":
            valid = (data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
                     and data.endswith(b"IEND\xaeB`\x82"))
        elif kind in ("jpeg", "jpg"):
            valid = len(data) > 12 and data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")
        else:
            with ZipFile(BytesIO(data)) as doc:
                files = doc.infolist()
                require(len(files) <= 2048 and sum(f.file_size for f in files) <= 64 * 1024**2
                        and all(not f.flag_bits & 1 and not f.filename.endswith("vbaProject.bin") for f in files),
                        "文档超限或含有加密、宏内容", 422)
                main = doc.read("word/document.xml")
                valid = ("[Content_Types].xml" in doc.namelist() and len(main) <= 8*1024**2
                         and b"<!" not in main and b"\0" not in main and ElementTree.fromstring(main).tag.endswith("}document"))
    except (UnicodeError, KeyError, BadZipFile, zlib.error, ValueError, RuntimeError, OSError, ElementTree.ParseError):
        valid = False
    require(valid, "资料内容无效，请核对文件格式和编码", 422)


class Materials:
    def __init__(self, projects, engine, settings):
        self.projects = projects
        self.engine = engine
        self.repo = Requirements(projects.database_path)
        self.limits = dict(count=settings.material_count, size=settings.material_bytes,
                           total=settings.material_total, formats=list(MEDIA))

    def begin(self, pid, data):
        key = str(data.request_id)
        signature = sha256(encode(data.model_dump(mode="json")).encode()).hexdigest()
        require(len(data.items) <= self.limits["count"] and sum(x.size for x in data.items) <= self.limits["total"],
                "批次数量或总容量超过限制", 413)
        with self.repo.transaction(pid, True) as db:
            old = db.execute("SELECT * FROM requirement_uploads WHERE project_id=? AND request_id=?",
                             (pid, key)).fetchone()
            if old:
                require(old["signature"] == signature, "请求标识对应其他资料")
                return json.loads(old["plan"])
            bid = str(data.batch_id or uuid4())
            previous = self.repo.manifest(db, pid, bid) if data.batch_id else None
            sources = {item["id"]: item for item in previous["sources"]} if previous else {}
            require(not previous or previous["version"] == data.base)
            additions = []
            for i, item in enumerate(data.items, 1):
                require(item.size <= self.limits["size"], f"第 {i} 项超限", 413)
                require(item.kind == "text" or Path(item.name).suffix.lower() == "."+item.kind,
                        f"第 {i} 项文件类型不匹配", 422)
                sid = str(item.replaces or uuid4())
                if item.replaces:
                    require(sid in sources and all(src["id"] != sid for src in additions), "更正来源不匹配")
                source = dict(id=sid, asset_id=str(uuid4()), name=item.name, note=item.note,
                              kind=item.kind, size=item.size, digest=item.digest)
                sources[sid] = source
                additions.append(source)
            manifest = dict(id=bid, version=data.base+1, title=data.title, origin=data.origin,
                            sources=list(sources.values()))
            plan = dict(request_id=key, manifest=manifest, uploads=additions)
            db.execute("INSERT INTO requirement_uploads VALUES (?,?,?,?,?,?,NULL)",
                       (pid, key, signature, bid, data.base, encode(plan)))
            return plan

    def upload(self, pid, key, aid, body):
        with self.repo.transaction(pid) as db:
            op = self.repo.operation(db, pid, key)
            item = found(next((x for x in json.loads(op["plan"])["uploads"] if x["asset_id"] == aid), None))
            ready = db.execute("SELECT digest FROM requirement_assets WHERE project_id=? AND id=?",
                               (pid, aid)).fetchone()
        digest = sha256(body).hexdigest()
        require(digest == item["digest"] and len(body) == item["size"], "上传内容与清单不符", 422)
        if not ready:
            check_content(item["kind"], body)
            ref = transfer(self.engine, self.projects.get(pid), dict(id=aid, size=len(body), digest=digest), body)
            with self.repo.transaction(pid, True) as db:
                db.execute("INSERT OR IGNORE INTO requirement_assets VALUES (?,?,?,?,?,?)",
                           (pid, aid, key, ref, len(body), digest))
        return {"asset_id": aid}

    def publish(self, pid, key):
        with self.repo.transaction(pid, True) as db:
            op = self.repo.operation(db, pid, key)
            plan = json.loads(op["plan"])
            manifest = plan["manifest"]
            if op["published"]:
                return manifest
            current = db.execute("SELECT max(version) FROM requirement_manifests WHERE project_id=? AND batch=?",
                                 (pid, op["batch"])).fetchone()[0] or 0
            require(current == op["base"], "资料已更新，请对比后补充")
            stored = {r[0] for r in db.execute("SELECT id FROM requirement_assets WHERE project_id=? AND request_id=?",
                                              (pid, key))}
            require(stored == {item["asset_id"] for item in plan["uploads"]}, "仍有资料需要上传，请重试")
            db.execute("INSERT INTO requirement_manifests VALUES(?,?,?,?,?,?)",
                       (pid, op["batch"], current+1, key, encode(manifest), now()))
            db.execute("UPDATE requirement_uploads SET published=? WHERE project_id=? AND request_id=?",
                       (current+1, pid, key))
            return manifest

    def read(self, pid, bid, version, aid):
        with self.repo.transaction(pid) as db:
            manifest = self.repo.manifest(db, pid, bid, version)
            source = found(next((s for s in manifest["sources"] if s["asset_id"] == aid), None))
            asset = self.repo.asset(db, pid, aid)
        return source, transfer(self.engine, self.projects.get(pid), asset)

    def batches(self, pid):
        with self.repo.transaction(pid) as db:
            rows = db.execute("""SELECT content,updated FROM requirement_manifests m WHERE project_id=?
                AND version=(SELECT max(version) FROM requirement_manifests
                WHERE project_id=m.project_id AND batch=m.batch) ORDER BY updated DESC""", (pid,))
            return [json.loads(r["content"]) | {"updated": r["updated"]} for r in rows]
