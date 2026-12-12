"""Bounded tool calling. Model tools can only evaluate and select local candidates."""
import json
import os
import time
import urllib.request

from preview import analysis, synth, piano_roll
from song import Song, edit, render

def schema():
    fields = Song.model_json_schema()
    # Inline the region definition for providers that reject nested references.
    fields["properties"]["regions"]["items"] = fields.pop("$defs")["Region"]
    return {
        "audition": ("Render changes relative to the original settings and measure the mix. "
                     "Only include newly requested regions. Empty object auditions original.", fields),
        "select": ("Choose an auditioned candidate by integer id.", {
            "type":"object", "properties":{"id":{"type":"integer","minimum":1}},
            "required":["id"], "additionalProperties":False})
    }

def request_tool(provider, model, system, messages, allowed, timeout):
    specs = schema()
    body = {"model":model, "messages":messages}
    headers = {"Content-Type":"application/json"}
    if provider == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        headers["Authorization"] = "Bearer " + os.environ["OPENAI_API_KEY"]
        body.update(messages=[{"role":"system","content":system}]+messages,
                    parallel_tool_calls=False, tool_choice="required",
                    tools=[{"type":"function","function":{
                        "name":n,"description":specs[n][0],"parameters":specs[n][1]}}
                        for n in allowed])
    elif provider == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        headers.update({"x-api-key":os.environ["ANTHROPIC_API_KEY"],
                        "anthropic-version":"2023-06-01"})
        body.update(system=system,max_tokens=1800,
                    tool_choice={"type":"any","disable_parallel_tool_use":True},
                    tools=[{"name":n,"description":specs[n][0],"input_schema":specs[n][1]}
                           for n in allowed])
    else:
        raise ValueError("Agent mode requires OpenAI or Anthropic")
    secrets = {k:headers.pop(k) for k in ("Authorization","x-api-key") if k in headers}
    req = urllib.request.Request(url, json.dumps(body).encode(), headers)
    for key,value in secrets.items():
        req.add_unredirected_header(key,value)
    with urllib.request.urlopen(req,timeout=timeout) as response:
        data = json.load(response)
    if provider == "openai":
        message = data["choices"][0]["message"]
        call, = message["tool_calls"]
        messages.append({"role":"assistant","content":message.get("content"),"tool_calls":[call]})
        return call["id"],call["function"]["name"],json.loads(call["function"]["arguments"])
    blocks = data["content"]
    call, = [b for b in blocks if b["type"]=="tool_use"]
    messages.append({"role":"assistant","content":blocks})
    return call["id"],call["name"],call["input"]

def conduct(prior, prompt, provider, model, progress, project=None):
    system = ("Compose for one user. First audition a suitable patch. If useful, audition "
              "one revision after reading the measured preview metrics. Each patch starts "
              "from the original song, never the previous audition. Respect explicit edits. "
              "Then select the best candidate. Measurements are synthetic, not the live mix. "
              "Original: "+prior.model_dump_json()+" Project summary: "+json.dumps(project))
    messages = [{"role":"user","content":prompt}]
    candidates = {}
    trace = []
    deadline = time.monotonic()+100
    for step in range(3):
        allowed = ["audition"] if not candidates else (
            ["select"] if step == 2 else ["audition","select"])
        remaining = deadline-time.monotonic()
        if remaining <= 0:
            raise TimeoutError()
        progress(f"Agent {step+1}/3 | {', '.join(allowed)}")
        uid,name,args = request_tool(provider,model,system,messages,allowed,min(45,remaining))
        if name not in allowed or not isinstance(args,dict):
            raise ValueError("Unexpected model action")
        if name == "select":
            choice = args.get("id")
            if set(args) != {"id"} or type(choice) is not int or choice not in candidates:
                raise ValueError("Invalid selection")
            trace.append({"selected":choice})
            return candidates[choice], trace
        try:
            candidate = edit(prior,args.copy()) if args else prior.model_copy()
            if project:
                candidate.bpm = project["bpm"]
            midi = render(candidate)
            progress("Measuring candidate " + str(step+1))
            result = dict(id=step+1,notes=len(piano_roll(midi)),bpm=candidate.bpm,
                          preview=analysis(synth(midi)))
            candidates[step+1] = candidate
        except (ValueError,TypeError):
            result = {"error":"Invalid change. Check key, ranges, types and audible parts."}
        trace.append(result)
        content = json.dumps(result)
        if provider == "openai":
            messages.append(dict(role="tool",tool_call_id=uid,content=content))
        else:
            messages.append(dict(role="user",content=[
                dict(type="tool_result",tool_use_id=uid,content=content)]))
    raise ValueError("No valid selection within three model calls")
