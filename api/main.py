from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from google import genai
from google.cloud import firestore
import os, json
from dotenv import load_dotenv
from api.agents.email_agent import handle_email

load_dotenv()
app = FastAPI(title="Multi-Agent System")

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
db = firestore.Client(project=os.getenv("GCP_PROJECT"))

class TaskRequest(BaseModel):
    user_id: str
    message: str
    context: dict = {}

def run_primary_agent(message: str, context: dict) -> str:
    system_prompt = """You are a primary orchestrator agent.
    Route tasks to the correct sub-agent:
    - Tasks/todos → task_agent
    - Scheduling → calendar_agent
    - Notes/info → notes_agent
    - Research → search_agent
    - Emails/Notifications → email_agent

    Respond ONLY in JSON: {"agent": "<name>", "action": "<action>", "params": {}}"""

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=f"{system_prompt}\n\nUser: {message}"
    )
    return response.text

async def dispatch_to_agent(agent: str, action: str, params: dict, user_id: str):
    if agent == "task_agent":
        return handle_task(action, params, user_id)
    elif agent == "calendar_agent":
        return handle_calendar(action, params, user_id)
    elif agent == "notes_agent":
        return handle_notes(action, params, user_id)
    elif agent == "email_agent":
        return await handle_email(action, params, user_id)
    return {"status": "unknown_agent"}

def handle_task(action: str, params: dict, user_id: str):
    tasks_ref = db.collection("users").document(user_id).collection("tasks")
    if action in ("create", "add_task", "add"):
        doc = tasks_ref.add({"title": params.get("title") or params.get("description") or params.get("task"), "done": False})
        return {"status": "created", "id": doc[1].id}
    elif action == "list":
        tasks = [t.to_dict() | {"id": t.id} for t in tasks_ref.stream()]
        return {"tasks": tasks}
    elif action == "complete":
        tasks_ref.document(params["id"]).update({"done": True})
        return {"status": "completed"}
    return {"status": "unknown_action"}

def handle_notes(action: str, params: dict, user_id: str):
    notes_ref = db.collection("users").document(user_id).collection("notes")
    if action == "save":
        doc = notes_ref.add({"content": params.get("content"), "tag": params.get("tag", "general")})
        return {"status": "saved", "id": doc[1].id}
    elif action == "search":
        notes = [n.to_dict() for n in notes_ref.stream()]
        return {"notes": notes}
    return {"status": "unknown_action"}

def handle_calendar(action: str, params: dict, user_id: str):
    return {"status": "calendar_event_created", "event": params}

@app.post("/agent/run")
async def run_agent(req: TaskRequest):
    try:
        raw = run_primary_agent(req.message, req.context)
        clean = raw.strip().strip("```json").strip("```").strip()
        routing = json.loads(clean)
        result = await dispatch_to_agent(
            routing["agent"], routing["action"],
            routing.get("params", {}), req.user_id
        )
        db.collection("agent_logs").add({
            "user_id": req.user_id,
            "message": req.message,
            "routing": routing,
            "result": result
        })
        return {"routing": routing, "result": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/tasks/{user_id}")
async def list_tasks(user_id: str):
    return handle_task("list", {}, user_id)

@app.get("/health")
async def health():
    return {"status": "ok"}