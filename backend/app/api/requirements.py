from urllib.parse import quote

from fastapi import APIRouter, Request, Response
from starlette.concurrency import run_in_threadpool

from app.repositories.requirements import require
from app.schemas.requirements import Batch, Draft, Edit, Decision
from app.services.requirement import ReviewService
from app.services.materials import MEDIA


def requirement_router(service):
    router = APIRouter(prefix="/projects/{pid}", tags=["需求管理"])
    batches = "/requirement-batches"

    @router.get(batches)
    def index(pid: str):
        return {"items": service.batches(pid), "limits": service.limits}

    @router.post(batches + "/uploads")
    def prepare(pid: str, data: Batch):
        return service.begin(pid, data)

    @router.put(batches + "/uploads/{key}/{aid}")
    async def put(pid: str, key: str, aid: str, request: Request):
        body = bytearray()
        async for piece in request.stream():
            require(len(body)+len(piece) <= service.limits["size"], "资料过大", 413)
            body.extend(piece)
        return await run_in_threadpool(service.upload, pid, key, aid, bytes(body))

    @router.post(batches + "/uploads/{key}/publish")
    def publish(pid: str, key: str):
        return service.publish(pid, key)

    @router.get(batches + "/{bid}")
    def manifest(pid: str, bid: str, version: int | None = None):
        with service.repo.transaction(pid) as db:
            return service.repo.manifest(db, pid, bid, version)

    def original(pid, bid, version, aid):
        source, data = service.read(pid, bid, version, aid)
        kind = source["kind"]
        disposition = "attachment" if kind == "docx" else "inline"
        return Response(data, media_type=MEDIA[kind], headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(source['name'], safe='')}",
            "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
            "Content-Security-Policy": "sandbox; default-src 'none'"})

    @router.get(batches + "/{bid}/versions/{version}/sources/{aid}")
    def get_file(pid: str, bid: str, version: int, aid: str):
        return original(pid, bid, version, aid)

    from app.services.drafting import handoff, Drafting, decide
    from app.schemas.requirements import Submission, Adopt
    drafts = Drafting(service.repo)
    drafting = batches + "/{bid}/drafting/{version}"

    @router.get(drafting)
    def manifest_for_dialogue(pid: str, bid: str, version: int):
        return handoff(service.repo,pid,bid,version)

    @router.get(drafting + "/sources/{aid}")
    def source_for_dialogue(pid: str, bid: str, version: int, aid: str):
        handoff(service.repo,pid,bid,version)
        return original(pid,bid,version,aid)

    @router.post(drafting + "/submissions")
    def submit(pid: str, bid: str, version: int, data: Submission):
        return drafts.submit(pid,bid,version,data)

    @router.get(batches + "/{bid}/suggestions")
    def history(pid: str, bid: str):
        return drafts.history(pid,bid)

    reviews = ReviewService(service)
    path = "/requirements"

    @router.get(path)
    def requirements(pid: str, q: str = "", module: str = "", stage: str = "", gap: str = ""):
        return coverage.aggregate(service,pid,reviews.list(pid, q, module, stage),gap)

    @router.post(path)
    def create(pid: str, data: Draft):
        return reviews.create(pid, data)

    @router.get(path + "/{rid}")
    def detail(pid: str, rid: str):
        return reviews.detail(pid, rid)

    @router.put(path + "/{rid}")
    def update(pid: str, rid: str, data: Edit):
        return reviews.update(pid, rid, data)

    @router.post(path + "/{rid}/reviews")
    def review(pid: str, rid: str, data: Decision):
        return reviews.review(pid, rid, data)

    @router.post(batches + "/{bid}/suggestions/{sid}")
    def adopt(pid: str, bid: str, sid: str, data: Adopt):
        return decide(reviews,pid,bid,sid,data)

    from app.services import coverage
    from app.schemas.requirements import Link
    coverage_url = path + "/{rid}/versions/{version}/coverage"

    @router.get("/requirement-cases")
    def official(pid: str, q: str = "", module: str = "", kind: str = ""):
        return coverage.search(service.repo,pid,q,module,kind)

    @router.get(coverage_url)
    def coverage_detail(pid: str, rid: str, version: int):
        return coverage.coverage(service,pid,rid,version)

    @router.post(coverage_url)
    def associate(pid: str, rid: str, version: int, data: Link):
        return coverage.link(service.repo,pid,rid,version,data)

    return router
