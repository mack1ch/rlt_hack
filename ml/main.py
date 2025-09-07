from fastapi import FastAPI, WebSocket
import gdown
from transformers import AutoTokenizer, AutoModelForCausalLM, AutoModelForSequenceClassification
from transformers import AutoModelForCausalLM, AutoTokenizer, TrainingArguments, Trainer
from peft import PeftModel, PeftConfig
from bitsandbytes.nn import Linear4bit
from transformers import TextIteratorStreamer
import torch
import threading
from pydantic import BaseModel
import glob
import os

from main_concept_frida import get_prompt_for_answer_question


DEFAULT_OPERATOR_TEXT = " К сожалению, я не могу ответить на этот вопрос, т.к. он не входит в мои компетенции. Если я ошибаюсь, пожалуйста, свяжитесь с оператором. Для этого нажмите на плюс - и выберите пункт 'Передать оператору' "

app = FastAPI()

base_model_path = "IlyaGusev/saiga_llama3_8b"
lora_adapter_path = "./adapter_v1"
# lora_adapter_path = os.path.abspath("./adapter")

peft_config = PeftConfig.from_pretrained(lora_adapter_path)

model = AutoModelForCausalLM.from_pretrained(peft_config.base_model_name_or_path, load_in_4bit=True,
                                                      torch_dtype=torch.float16, device_map="cuda")
model = PeftModel.from_pretrained(model, lora_adapter_path, local_files_only=True)
model = model.eval()

tokenizer = AutoTokenizer.from_pretrained(base_model_path, use_fast=True)


SYSTEM_PROMPT = """Ты модель для ответов на вопросы и консультирования пользователей на платформе по проведению торгов и отвечаешь на вопросы, связанные с торгами, 223 статьей ФЗ, консультируешь о работе платформы, помогаешь клиентам.
Ты получаешь вопрос, а также контекст, которым нужно пользоваться для ответа на вопрос. Но иногда контекста может не быть и тебе нужно применить свои знания или не отвечать вовсе.
Не отвечай на вопросы не по теме, не обманывай и оперируй точными фактами.
Если клиент спрашивает о 178 статье ФЗ, переводи на менеджера, используя спец. строку [OPERATOR], также используй её при вопросах не по теме.
Ты можешь отвечать коротко или развернуто, в зависимости от того, как попросил пользователь, но всегда давай исчерпывающие и понятные, оперирующие фактами ответы.
"""


class ChatRequest(BaseModel):
    question: str
    is_short: bool = False


def generate_prompt(req: ChatRequest):
    res = get_prompt_for_answer_question(req.question, limit=3, is_short=req.is_short)
    qa, cluster, files, links, pages = res["prompt"], res["cluster"], res["files"], res["links"], res["pages"]
    prompt = tokenizer.apply_chat_template([{
        "role": "system",
        "content": SYSTEM_PROMPT
    }, {
        "role": "user",
        "content": req.question + (" Дай короткий и ёмкий ответ, содержащий ответ на главный вопрос " if req.is_short else " Дай подробный и развернутый ответ, раскрывающий все тонкости вопроса с дополнительными инструкциями и пояснениями при необходимости. ") + " " + qa
    }], tokenize=False, add_generation_prompt=True)
    return {"prompt": prompt, "cluster": cluster, "files": files, "links": links, "pages": pages}


@app.websocket("/chat_stream")
async def chat_stream(websocket: WebSocket):
    await websocket.accept()
    print("START SPEAKING")
    data = await websocket.receive_json()
    req = ChatRequest(**data)

    print("new connection")
    prompt = generate_prompt(req)
    prompt, cluster, files, links, pages = prompt["prompt"], prompt["cluster"], prompt["files"], prompt["links"], prompt["pages"]
    inputs = tokenizer(prompt, return_tensors="pt").to("cuda")

    print("pages", pages)
    print("links", links)
    print("files", files)
    files = ["https://s3.twcstorage.ru/f99e8e92-phonix-data/docs_tmp/" + i.replace("data/", "") for i in files]
    
    streamer = TextIteratorStreamer(
        tokenizer,
        skip_special_tokens=True,
        skip_prompt=True
    )

    generation_kwargs = dict(
        **inputs,
        max_new_tokens=2000,
        do_sample=True,
        temperature=0.001,
        eos_token_id=tokenizer.eos_token_id,
        streamer=streamer
    )
    thread = threading.Thread(target=model.generate, kwargs=generation_kwargs)
    thread.start()

    result = ""
    try:
        for token in streamer:
            result += token

            if "[OPERATOR]" in result: 
                await websocket.send_json({
                    "event": token + DEFAULT_OPERATOR_TEXT,
                    "metadata": {
                        "files": [],
                        "link": [],
                        "cluster": cluster
                    }
                })
                break
                
            if token != "":
                await websocket.send_json({
                    "event": token,
                    "metadata": {
                        "files": [
                            {"filename": filename, "page": page} for filename, page in zip(files, pages)
                        ],
                        "link": links,
                        "cluster": cluster
                    }
                })
    except Exception as e:
        await websocket.send_json({"error": str(e)})

    await websocket.send_json({"event":"[END]"})
    await websocket.close()


@app.post("/ping")
async def ping():
    return {"pong": 1}


