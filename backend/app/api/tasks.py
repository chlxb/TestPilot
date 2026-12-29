from fastapi import APIRouter, Response
from app.schemas.task import RerunRequest, TaskCreate, TaskResponse


def task_router(repository, worker):
    router = APIRouter(prefix="/projects/{project_id}/test-tasks", tags=["test-tasks"])

    @router.get("", response_model=list[TaskResponse])
    def list_tasks(project_id: str):
        return [repository.details(item) for item in repository.list(project_id)]

    @router.get("/{task_id}", response_model=TaskResponse)
    def get_task(project_id: str, task_id: str):
        return repository.details(repository.get(project_id, task_id))

    @router.post("", status_code=201, response_model=TaskResponse)
    def create(project_id: str, data: TaskCreate, response: Response):
        task, created = repository.submit(project_id, data)
        if not created:
            response.status_code = 200
        worker.start()
        return repository.details(task)

    @router.post("/{task_id}/cancel", response_model=TaskResponse)
    def cancel(project_id: str, task_id: str):
        task = repository.cancel(project_id, task_id)
        worker.wake.set()
        return repository.details(task)

    @router.get("/{task_id}/rerun-preview")
    def preview(project_id: str, task_id: str):
        return repository.preview(project_id, task_id)

    @router.post("/{task_id}/rerun", status_code=201, response_model=TaskResponse)
    def rerun(project_id: str, task_id: str, data: RerunRequest, response: Response):
        task, created = repository.rerun(project_id, task_id, data.request_id, data.confirmation)
        if not created:
            response.status_code = 200
        worker.start()
        return repository.details(task)

    return router
