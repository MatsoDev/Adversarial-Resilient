"""Read-only research artifact API. All file identifiers are allowlisted by the store."""

from fastapi import APIRouter, HTTPException
from src.evaluation.artifacts import ArtifactStore, ArtifactUnavailable
from src.evaluation.threat_context import threat_context


def artifact_router(store: ArtifactStore) -> APIRouter:
    router = APIRouter(prefix="/v1", tags=["Research artifacts"])

    def serve(method, name=None):
        try:
            return method() if name is None else method(name)
        except KeyError as error:
            raise HTTPException(404, "Unknown artifact identifier") from error
        except ArtifactUnavailable as error:
            raise HTTPException(503, "Artifact is unavailable or invalid") from error

    @router.get("/datasets/{name}")
    def dataset(name: str):
        return serve(store.dataset, name)

    @router.get("/runs")
    def runs():
        return serve(store.runs)

    @router.get("/status")
    def status():
        return serve(store.status)

    @router.get("/demo")
    def demo():
        return serve(store.demo)

    @router.get("/training-demo")
    def training_demo():
        return serve(store.training_demo)

    @router.get("/attacks")
    def attacks():
        return serve(store.attacks)

    @router.get("/defenses")
    def defenses():
        return serve(store.defenses)

    @router.get("/phase2-cicids")
    def phase2_cicids():
        return serve(store.phase2_cicids)

    @router.get("/phase2-cicids/{split}/{stage}")
    def phase2_cicids_stage(split: str, stage: str):
        try:
            return store.phase2_cicids_stage(split, stage)
        except KeyError as error:
            raise HTTPException(404, "Unknown artifact identifier") from error
        except ArtifactUnavailable as error:
            raise HTTPException(503, "Artifact is unavailable or invalid") from error

    @router.get("/latency")
    def latency():
        return serve(store.latency)

    @router.get("/transfers")
    def transfers():
        data = dict(serve(store.attacks))
        data["experiments"] = [
            report for report in data["experiments"] if "transfer_source" in report["identity"]
        ]
        data["status"] = "completed" if data["experiments"] else "pending"
        data["pending_reason"] = (
            "Requires distinct verified bundles and compatible cohorts; candidate transfer "
            "needs explicit Sprint 6 authorization. M1 and technical review remain separate."
        )
        return data

    @router.get("/threat-context")
    def context():
        return serve(threat_context)

    @router.get("/reports/{name}")
    def report(name: str):
        return serve(store.report, name)

    @router.get("/figures/{name}")
    def figure(name: str):
        return serve(store.figure, name)

    return router
