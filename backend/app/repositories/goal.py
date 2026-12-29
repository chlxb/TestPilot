import json
import hmac
from contextlib import contextmanager
from app.core.errors import ProjectError
from app.repositories.regression import checksum
from app.repositories.scenario import check_event
from app.schemas.goal import SECRET, origin


def freeze(db, pid, config, data):
    goal = data.goal.model_dump()
    try:
        same = origin(config["url"]) == origin(goal["url"])
    except ValueError:
        same = False
    if not same:
        raise ProjectError(422, "goal_origin", "起始地址须与配置同源", "url")
    for ref in goal["standards"]:
        row = db.execute("""SELECT v.content FROM requirements r JOIN requirement_versions v
            ON v.project_id=r.project_id AND v.rid=r.id AND v.version=r.current_version
            WHERE r.project_id=? AND r.id=? AND v.version=? AND r.stage!='archived'""",
                         (pid, ref["rid"], ref["version"])).fetchone()
        doc = json.loads(row[0]) if row else {}
        criterion = next((c for c in doc.get("criteria", []) if c["id"] == ref["criterion"]), None)
        if not criterion or not criterion["expected"] or not criterion["condition"]:
            raise ProjectError(409, "stale_standard", "请重新核对当前版本的标准")
        ref.update(condition=criterion["condition"], expected=criterion["expected"])
    # Scan user-controlled material before adding generated UUIDs. A numeric
    # substring inside a random configuration ID is not a mobile number.
    fields = [data.name,goal["identity"],*goal["auth_actions"]]
    fields.extend(ref[k] for ref in goal["standards"] for k in ("condition","expected"))
    if goal["grant"]:
        fields.extend(goal["grant"].values())
    if SECRET.search(" ".join(fields)):
        raise ProjectError(422, "goal_secret", "请移除敏感信息")
    goal.update(execution_protocol="local-skill-v1", configuration_url=config["url"], original_auth=config["auth_mode"],
                auth_mode="anonymous" if goal["anonymous"] else config["auth_mode"],
                configuration_id=config["id"], browser_channel=config["browser_channel"], headed=data.headed)
    return goal


def save(db, tid, goal):
    db.execute("INSERT INTO goal_sessions(task_id,snapshot,version) VALUES(?,?,?)",
               (tid, json.dumps(goal, ensure_ascii=False), checksum([tid, goal])))


def details(db, tid):
    session = db.execute("SELECT * FROM goal_sessions WHERE task_id=?", (tid,)).fetchone()
    info = json.loads(session["proof"] or "{}")
    return dict(json.loads(session["snapshot"]), version=session["version"],
                progress=session["next_seq"]-1, plan=scenarios(db,tid),
                stop=info.get("stop"), elapsed=info.get("elapsed"), used=info.get("operations"),
                live=json.loads(session["observation"] or "null"))




def conflict(message):
    raise ProjectError(409, "goal_conflict", message)


def session(db, pid, tid):
    row = db.execute("""SELECT g.*, t.state FROM goal_sessions g JOIN test_tasks t ON t.id=g.task_id
                        WHERE t.project_id=? AND g.task_id=?""", (pid, tid)).fetchone()
    if not row:
        raise ProjectError(404, "goal_missing", "找不到目标任务")
    return row


def bind(repo, pid, tid, version, key):
    with repo.connection() as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = session(db,pid,tid)
        if (row["state"] != "running" or row["version"] != version or row["owner"]
                or json.loads(row["snapshot"]).get("execution_protocol") != "local-skill-v1"):
            conflict("任务已停止或执行身份冲突")
        db.execute("UPDATE goal_sessions SET owner=? WHERE task_id=?", (checksum(key),tid))


@contextmanager
def owned(repo,pid,tid,version,key):
    with repo.connection() as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = session(db,pid,tid)
        if (row["state"] != "running" or row["version"] != version or not row["owner"]
                or not hmac.compare_digest(row["owner"],checksum(key))):
            conflict("执行身份或版本已失效")
        yield db,row


def progress(repo,pid,tid,version,key):
    with owned(repo,pid,tid,version,key) as (db,row):
        last = db.execute("SELECT seq,response FROM goal_events WHERE task_id=? ORDER BY seq DESC LIMIT 1",
                          (tid,)).fetchone()
        return {"state":row["state"],"next_seq":row["next_seq"], "snapshot_version":version,
                "observation":json.loads(row["observation"] or "null"),
                "pending":last["seq"] if last and last["response"] is None else None,
                "scenarios":scenarios(db,tid)}


def scenarios(db,tid):
    return [json.loads(r[0]) for r in db.execute(
        "SELECT content FROM goal_scenarios WHERE task_id=? ORDER BY rowid",(tid,))]


def event(repo,pid,tid,version,key,seq,command):
    payload = json.dumps(command, sort_keys=True, ensure_ascii=False, allow_nan=False)
    if len(payload.encode())>50000 or SECRET.search(payload):
        raise ProjectError(422,"goal_event","回传过长或包含敏感信息")
    with owned(repo,pid,tid,version,key) as (db,row):
        previous = db.execute("SELECT * FROM goal_events WHERE task_id=? ORDER BY seq DESC LIMIT 1",(tid,)).fetchone()
        old = db.execute("SELECT * FROM goal_events WHERE task_id=? AND seq=?",(tid,seq)).fetchone()
        if old and old["payload"] == payload:
            return {"seq":seq, "response":json.loads(old["response"] or "null"), "state":row["state"]}
        if (row["state"]!="running" or row["next_seq"]!=seq or row["observation"] is None
                or previous and (not previous["response"] or json.loads(previous["payload"])["op"]=="finish")):
            conflict(f"任务或步骤冲突，下一序号 {row['next_seq']}")
        if command.get("op") == "finish" and not scenarios(db,tid):
            raise ProjectError(422,"goal_scope","请先为目标记录场景或缺口")
        check_event(db,row,command)
        db.execute("INSERT INTO goal_events(task_id,seq,payload) VALUES(?,?,?)",(tid,seq,payload))
        db.execute("UPDATE goal_sessions SET next_seq=next_seq+1 WHERE task_id=?",(tid,))
        return {"seq":seq,"response":None,"state":"running"}

def dispatch(repo, task, observation):
    tid = task["id"]
    with repo.connection() as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = session(db,task["project_id"],tid)
        if (row["state"] != "running" or row["version"] != task["goal"]["version"]
                or not row["owner"] or not hmac.compare_digest(row["owner"], checksum(task["session_key"]))):
            conflict("执行已撤销")
        if observation is not None:
            raw = json.dumps(observation,ensure_ascii=False)
            if observation["seq"] != row["next_seq"] - 1:
                conflict("观察步骤不匹配")
            if observation["seq"]:
                changed = db.execute("UPDATE goal_events SET response=? WHERE task_id=? AND seq=? AND dispatched=1 AND response IS NULL",
                           (raw,tid,observation["seq"]))
                if not changed.rowcount:
                    conflict("动作已确认或尚未派发")
            elif row["observation"]:
                conflict("入口已记录")
            else:
                db.execute("""INSERT INTO goal_events(task_id,seq,payload,response,dispatched)
                              VALUES(?,0,'{"op":"open"}',?,1)""",(tid,raw))
            db.execute("UPDATE goal_sessions SET observation=? WHERE task_id=?",(raw,tid))
            return None
        event = db.execute("SELECT * FROM goal_events WHERE task_id=? AND dispatched=0 ORDER BY seq LIMIT 1",
                           (tid,)).fetchone()
        if event and row["observation"]:
            db.execute("UPDATE goal_events SET dispatched=1 WHERE task_id=? AND seq=?",(tid,event["seq"]))
            command = json.loads(event["payload"])
            if command["op"] in ("plan","judge"):
                command = {"op":"sync","scenarios":scenarios(db,tid)}
            return {"version":3,"seq":event["seq"],"command":command}


def retry_input(db,old,request_id,config):
    from app.schemas.task import TaskCreate
    from app.schemas.goal import Goal
    frozen = details(db,old["id"])
    fields = {k:frozen[k] for k in Goal.model_fields}
    if fields["url"]==frozen["configuration_url"]:
        fields["url"]=config["url"]
    fields["standards"] = [{k:s[k] for k in ("rid","version","criterion")} for s in fields["standards"]]
    return TaskCreate(request_id=request_id, name=old["name"], headed=bool(old["headed"]),
                      mode="goal_explore", configuration_id=config["id"], goal=fields)

def proof(repo,tid):
    with repo.connection() as db:
        row = db.execute("SELECT proof FROM goal_sessions WHERE task_id=?",(tid,)).fetchone()
        return json.loads(row["proof"] or "{}")
