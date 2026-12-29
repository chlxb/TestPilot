"""Check scenario claims against the immutable task and engine observations."""
import json
from app.core.errors import ProjectError


def require(ok, message):
    if not ok:
        raise ProjectError(422,"goal_scope",message)


def check_event(db, session, command):
    task = session["task_id"]
    snapshot = json.loads(session["snapshot"])
    op = command.get("op")
    require(isinstance(op,str), "动作缺失")
    if op in ("observe","reload","back","finish"):
        require(set(command)=={"op"}, "参数无效")
        return
    if op in ("click","fill","credential","select"):
        fields = {"op","ref"}
        if op in ("fill","select"):
            fields.add("value")
        if op == "credential":
            fields.add("field")
            require(command.get("field") in ("username","password"),"仅允许引用本机身份字段")
        require(set(command)==fields and all(type(v) is str and len(v)<=120 for v in command.values()),"动作无效")
        return
    require(op in ("plan","judge") and set(command)=={"op","scenario"}, "动作未开放")
    item = command["scenario"]
    require(isinstance(item,dict) and set(item)<={
        "id","target","title","precondition","steps","expected","source","outcome","reason","observed","evidence","change"
    }, "场景字段不正确")
    required = ("title","precondition","steps","source")
    require(all(isinstance(item.get(k),str) and item[k].strip() for k in required),"请填写场景、前提、步骤和预期来源")
    import re
    key = item.get("id")
    require(type(key)==str and re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}",key),"场景编号无效")
    targets = snapshot["objective"].splitlines()
    index = item.get("target")
    require(type(index)==int and 0<=index<len(targets) and targets[index].strip(),"目标行号无效")
    saved = db.execute("SELECT content FROM goal_scenarios WHERE task_id=? AND id=?",(task,key)).fetchone()
    prev = json.loads(saved[0]) if saved else None
    if prev:
        require(prev["target"]==index and not prev.get("outcome"),"目标改变或已下结论，请另建场景")
    source = item["source"]
    expected = item.get("expected","")
    require(isinstance(expected,str),"场景预期格式错误")
    require(len(item.get("id",""))<=64 and ("change" not in item or isinstance(item["change"],str)), "计划变更格式错误")
    if source.startswith("standard:"):
        number = source[9:]
        require(number.isdigit() and len(number)<4 and int(number)<len(snapshot["standards"])
                and snapshot["standards"][int(number)]["expected"]==expected, "标准版本或预期不符")
    elif source == "user":
        require(expected.strip() and expected in (snapshot["objective"]+"\n"+snapshot["expected"]), "预期须引用用户原文")
    else:
        require(source in ("suggested","unknown","conflict"),"判断来源无效")
    if op=="plan":
        require(not {"outcome","evidence","observed"} & item.keys(),"计划不得提前断言")
        require(not prev or item.get("change"),"计划调整须说明原因")
    else:
        require(prev and all(item.get(k)==v for k,v in prev.items()),"先提交当前场景计划")
        outcome = item.get("outcome")
        require(type(outcome) is str and outcome in ("matched","mismatch","pending","blocked","uncovered") and item.get("reason"),
                "请给出分类和原因")
        refs = item.get("evidence",[])
        require(isinstance(refs,list) and all(type(n) is int and n>=0 for n in refs)
                and refs==sorted(set(refs)) and len(refs)<=80,"证据序号无效")
        actual = []
        for n in refs:
            step = db.execute("SELECT response FROM goal_events WHERE task_id=? AND seq=?",(task,n)).fetchone()
            require(step and step[0],"步骤未完成或不属于本次场景")
            obs = json.loads(step[0])["observation"]
            require("path" in obs and "blocked" not in obs,"步骤缺少真实观察")
            actual.append(obs)
        if outcome in ("matched","mismatch","pending"):
            observed = item.get("observed")
            require(actual and isinstance(observed,str) and observed.strip() and any(
                observed in (o.get("path"), o.get("text")) or observed in o.get("text","") for o in actual),
                "实际观察须逐字引用本次已确认的步骤")
        if outcome in ("matched","mismatch"):
            require(expected.strip() and (source=="user" or source.startswith("standard:")),"判断依据不明确")
            if expected.startswith("path="):
                require((actual[-1]["path"]==expected[5:])==(outcome=="matched"),"路由与判定矛盾")
    require(all(isinstance(v,str) and len(v)<=3000 for k,v in item.items() if k not in ("target","evidence")),
            "场景描述过长或类型错误")
    db.execute("""INSERT INTO goal_scenarios VALUES(?,?,?) ON CONFLICT(task_id,id)
                  DO UPDATE SET content=excluded.content""",(task,key,json.dumps(item,ensure_ascii=False)))
    require(db.execute("SELECT sum(length(content)) FROM goal_scenarios WHERE task_id=?",(task,)).fetchone()[0]<=40000,
            "计划过长，请缩小范围")
